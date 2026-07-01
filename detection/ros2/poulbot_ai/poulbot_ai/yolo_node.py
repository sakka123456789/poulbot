#!/usr/bin/env python3
"""
PoulBot AI Node v6 — Corrections de fiabilité.

NOUVEAUTÉS v6 (vs v5) :
  - Seuil maladie relevé à 0.85 (réduction des faux positifs)
  - Tracker : oubli après 60 frames (~20s) au lieu de 30 (~10s)
  - DISTANCE_NORMALIZATION calculée dynamiquement (diagonale image / 3)
  - Vérification qualité frame : skip si trop sombre ou trop flou
  - Taille minimale du crop portée à 40×40 px (classifieur peu fiable en dessous)
"""

import math
import time
from collections import deque
from pathlib import Path

import cv2
import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, QoSReliabilityPolicy, QoSHistoryPolicy
from sensor_msgs.msg import Image
from std_msgs.msg import String
from ultralytics import YOLO


# ─── Chemins des modèles ────────────────────────────────────────────────────
CHICKEN_DETECTOR_PATH = Path.home() / "runs/detect/chicken_detection/weights/best.pt"
DISEASE_IDENTIFIER_PATH = Path.home() / "runs/classify/disease_identifier/weights/best.pt"

# ─── Paramètres de détection ─────────────────────────────────────────────────
CHICKEN_CONF_THRESHOLD = 0.4
DISEASE_CONF_THRESHOLD = 0.85      # relevé 0.75→0.85 : réduit les faux positifs
INFERENCE_INTERVAL_SEC = 0.3

# ─── Paramètres anti-spam ────────────────────────────────────────────────────
REMINDER_INTERVAL_SEC = 300
FORGET_AFTER_SEC = 60              # relevé 30→60s : poule réapparaît dans la fenêtre
CONFIRMATION_DURATION = 3.0
MIN_REPUBLISH_INTERVAL = 30.0
HISTORY_SIZE = 10

# ─── Paramètres tracker hybride ─────────────────────────────────────────────
MATCH_SCORE_THRESHOLD = 0.25
TRACKER_MAX_DISAPPEARED_FRAMES = 60   # relevé 30→60 frames (~20s au lieu de 10s)
# DISTANCE_NORMALIZATION calculée dynamiquement dans image_callback (diagonale/3)

# ─── Qualité frame ────────────────────────────────────────────────────────────
MIN_BRIGHTNESS = 30        # moyenne pixel < 30 → frame trop sombre, skip
MIN_LAPLACIAN_VAR = 50.0   # variance Laplacien < 50 → frame trop floue, skip
MIN_CROP_SIZE = 40         # crop < 40×40 px → classifieur peu fiable, skip


# ─── Conversion ROS ↔ OpenCV ────────────────────────────────────────────────

def ros_image_to_cv2(msg: Image) -> np.ndarray:
    encoding = msg.encoding
    h, w = msg.height, msg.width
    data = np.frombuffer(msg.data, dtype=np.uint8)

    if encoding == "bgr8":
        return data.reshape((h, w, 3))
    if encoding == "rgb8":
        img = data.reshape((h, w, 3))
        return cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
    if encoding == "mono8":
        img = data.reshape((h, w))
        return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    if encoding in ("yuv422_yuy2", "yuv422", "yuyv"):
        img = data.reshape((h, w, 2))
        return cv2.cvtColor(img, cv2.COLOR_YUV2BGR_YUYV)
    if encoding == "bgra8":
        img = data.reshape((h, w, 4))
        return cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
    if encoding == "rgba8":
        img = data.reshape((h, w, 4))
        return cv2.cvtColor(img, cv2.COLOR_RGBA2BGR)

    try:
        return data.reshape((h, w, 3))
    except ValueError as e:
        raise ValueError(f"Unsupported encoding '{encoding}': {e}")


def cv2_to_ros_image(cv_image: np.ndarray, header) -> Image:
    msg = Image()
    msg.header = header
    msg.height = cv_image.shape[0]
    msg.width = cv_image.shape[1]
    msg.encoding = "bgr8"
    msg.is_bigendian = 0
    msg.step = cv_image.shape[1] * 3
    msg.data = cv_image.tobytes()
    return msg


def parse_disease_class(class_name: str) -> tuple[str, str]:
    if class_name.lower().startswith("heal") or class_name.lower().startswith("heat"):
        return ("Healthy", "Saine")

    if "_" in class_name:
        parts = class_name.rsplit("_", 1)
        disease, stage_raw = parts[0], parts[1]
    else:
        disease, stage_raw = class_name, "Unknown"

    stage_map = {"Early": "Léger", "Moderate": "Modéré", "Severe": "Severe"}
    stage = stage_map.get(stage_raw, stage_raw)
    return (disease, stage)


# ─── TRACKER HYBRIDE (IOU + distance) ───────────────────────────────────────

def box_center(box: tuple) -> tuple[float, float]:
    """Retourne (cx, cy) = centre de la boîte."""
    x1, y1, x2, y2 = box
    return ((x1 + x2) / 2, (y1 + y2) / 2)


def compute_iou(box1: tuple, box2: tuple) -> float:
    """IOU classique entre 2 boîtes."""
    x1_1, y1_1, x2_1, y2_1 = box1
    x1_2, y1_2, x2_2, y2_2 = box2

    xi1 = max(x1_1, x1_2)
    yi1 = max(y1_1, y1_2)
    xi2 = min(x2_1, x2_2)
    yi2 = min(y2_1, y2_2)

    inter_w = max(0, xi2 - xi1)
    inter_h = max(0, yi2 - yi1)
    inter_area = inter_w * inter_h

    area1 = (x2_1 - x1_1) * (y2_1 - y1_1)
    area2 = (x2_2 - x1_2) * (y2_2 - y1_2)
    union_area = area1 + area2 - inter_area

    if union_area <= 0:
        return 0.0
    return inter_area / union_area


def compute_match_score(box1: tuple, box2: tuple, distance_norm: float) -> float:
    """
    Score combiné IOU + distance.
    distance_norm = diagonale_image / 3, passé dynamiquement depuis image_callback.
    """
    iou = compute_iou(box1, box2)

    cx1, cy1 = box_center(box1)
    cx2, cy2 = box_center(box2)
    distance = math.sqrt((cx1 - cx2) ** 2 + (cy1 - cy2) ** 2)
    distance_score = max(0.0, 1.0 - distance / max(distance_norm, 1.0))

    return 0.5 * iou + 0.5 * distance_score


def is_frame_usable(gray: np.ndarray) -> tuple[bool, str]:
    """Retourne (True, '') si le frame est utilisable, sinon (False, raison)."""
    brightness = float(gray.mean())
    if brightness < MIN_BRIGHTNESS:
        return False, f"too dark (brightness={brightness:.1f})"
    laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    if laplacian_var < MIN_LAPLACIAN_VAR:
        return False, f"too blurry (laplacian={laplacian_var:.1f})"
    return True, ""


class HybridTracker:
    """
    Tracker hybride basé sur IOU + distance entre centres.
    Beaucoup plus robuste que l'IOU seul aux changements de taille de boîte.
    """

    def __init__(self, score_threshold: float = 0.25, max_disappeared: int = 60):
        self.score_threshold = score_threshold
        self.max_disappeared = max_disappeared
        self.distance_norm = 200.0   # mis à jour dynamiquement depuis image_callback
        self.next_id = 1
        self.tracks: dict[int, dict] = {}  # {id: {'box': ..., 'disappeared': int}}

    def update(self, boxes: list) -> list[int]:
        if not boxes:
            for tid in list(self.tracks.keys()):
                self.tracks[tid]['disappeared'] += 1
                if self.tracks[tid]['disappeared'] > self.max_disappeared:
                    del self.tracks[tid]
            return []

        if not self.tracks:
            ids = []
            for box in boxes:
                tid = self.next_id
                self.next_id += 1
                self.tracks[tid] = {'box': box, 'disappeared': 0}
                ids.append(tid)
            return ids

        track_ids = list(self.tracks.keys())
        track_boxes = [self.tracks[tid]['box'] for tid in track_ids]

        # Matrice de scores (boxes x tracks)
        score_matrix = np.zeros((len(boxes), len(track_ids)), dtype=np.float32)
        for i, box in enumerate(boxes):
            for j, tbox in enumerate(track_boxes):
                score_matrix[i, j] = compute_match_score(box, tbox, self.distance_norm)

        assigned_ids = [None] * len(boxes)
        used_track_idx = set()

        # Assigner par ordre décroissant de score (meilleur match d'abord)
        flat_indices = np.argsort(score_matrix.ravel())[::-1]
        for flat_idx in flat_indices:
            i = flat_idx // len(track_ids)
            j = flat_idx % len(track_ids)

            if score_matrix[i, j] < self.score_threshold:
                break
            if assigned_ids[i] is not None:
                continue
            if j in used_track_idx:
                continue

            tid = track_ids[j]
            assigned_ids[i] = tid
            used_track_idx.add(j)
            self.tracks[tid]['box'] = boxes[i]
            self.tracks[tid]['disappeared'] = 0

        # Nouvelles détections sans match
        for i, tid in enumerate(assigned_ids):
            if tid is None:
                new_id = self.next_id
                self.next_id += 1
                self.tracks[new_id] = {'box': boxes[i], 'disappeared': 0}
                assigned_ids[i] = new_id

        # Tracks non matchés → incrémenter compteur
        for j, tid in enumerate(track_ids):
            if j not in used_track_idx:
                self.tracks[tid]['disappeared'] += 1
                if self.tracks[tid]['disappeared'] > self.max_disappeared:
                    del self.tracks[tid]

        return assigned_ids


# ─── STABILISATEUR DE DIAGNOSTIC ────────────────────────────────────────────

def get_stable_diagnosis(history: deque, min_count: int = 3) -> tuple[str, str, float] | None:
    if len(history) < min_count:
        return None

    votes: dict[tuple, list] = {}
    for disease, stage, conf, _ in history:
        key = (disease, stage)
        votes.setdefault(key, []).append(conf)

    best_key = max(votes.keys(), key=lambda k: len(votes[k]))
    best_count = len(votes[best_key])

    if best_count < min_count:
        return None

    avg_conf = sum(votes[best_key]) / best_count
    return (best_key[0], best_key[1], avg_conf)


# ─── Node ROS2 principal ────────────────────────────────────────────────────

class PoulbotAiNode(Node):
    def __init__(self) -> None:
        super().__init__("poulbot_ai_node")

        self.get_logger().info("Loading chicken detector...")
        if not CHICKEN_DETECTOR_PATH.exists():
            raise FileNotFoundError(CHICKEN_DETECTOR_PATH)
        self.chicken_model = YOLO(str(CHICKEN_DETECTOR_PATH))

        self.get_logger().info("Loading disease identifier...")
        if not DISEASE_IDENTIFIER_PATH.exists():
            raise FileNotFoundError(DISEASE_IDENTIFIER_PATH)
        self.disease_model = YOLO(str(DISEASE_IDENTIFIER_PATH))

        self.get_logger().info("Models loaded ✓")

        # Tracker hybride tolérant
        self.tracker = HybridTracker(
            score_threshold=MATCH_SCORE_THRESHOLD,
            max_disappeared=TRACKER_MAX_DISAPPEARED_FRAMES,
        )

        image_qos = QoSProfile(
            reliability=QoSReliabilityPolicy.BEST_EFFORT,
            history=QoSHistoryPolicy.KEEP_LAST,
            depth=1,
        )

        self.sub_image = self.create_subscription(
            Image, "/image_raw", self.image_callback, image_qos
        )
        self.pub_anomalies = self.create_publisher(String, "/anomalies", 10)
        self.pub_sante = self.create_publisher(String, "/sante", 10)
        self.pub_annotated = self.create_publisher(Image, "/image_annotated", image_qos)

        self.last_inference_time = 0.0
        self.frame_counter = 0
        self.tracked_chickens: dict = {}
        self.total_unique_alerts = 0

        self.get_logger().info("PoulBot AI Node v5 (hybrid tracker, very tolerant) ready ✓")
        self.get_logger().info(f"  Match score threshold: {MATCH_SCORE_THRESHOLD}")
        self.get_logger().info(f"  Max disappeared frames: {TRACKER_MAX_DISAPPEARED_FRAMES} (~{TRACKER_MAX_DISAPPEARED_FRAMES * INFERENCE_INTERVAL_SEC:.1f}s)")
        self.get_logger().info(f"  Disease confidence threshold: {DISEASE_CONF_THRESHOLD}")
        self.get_logger().info(f"  Confirmation duration: {CONFIRMATION_DURATION}s")
        self.get_logger().info(f"  Min republish interval: {MIN_REPUBLISH_INTERVAL}s")
        self.get_logger().info(f"  Forget after: {FORGET_AFTER_SEC}s")

    def image_callback(self, msg: Image) -> None:
        now = time.time()

        if now - self.last_inference_time < INFERENCE_INTERVAL_SEC:
            return
        self.last_inference_time = now

        try:
            cv_image = ros_image_to_cv2(msg)
        except Exception as e:
            self.get_logger().warn(f"Image conversion error: {e}")
            return

        self.frame_counter += 1

        # Vérification qualité frame
        gray = cv2.cvtColor(cv_image, cv2.COLOR_BGR2GRAY)
        usable, reason = is_frame_usable(gray)
        if not usable:
            if self.frame_counter % 30 == 0:
                self.get_logger().warn(f"Frame skipped: {reason}")
            return

        # Normalisation distance dynamique = diagonale / 3
        h_img, w_img = cv_image.shape[:2]
        self.tracker.distance_norm = math.sqrt(w_img ** 2 + h_img ** 2) / 3.0

        results = self.chicken_model.predict(
            cv_image, conf=CHICKEN_CONF_THRESHOLD, iou=0.4, agnostic_nms=True, verbose=False
        )[0]

        annotated = cv_image.copy()
        boxes_yolo = results.boxes

        if boxes_yolo is None or len(boxes_yolo) == 0:
            self._publish_sante("saine", 1.0)
            self._publish_annotated(annotated, msg.header)
            self.tracker.update([])
            self._cleanup_old_chickens(now)
            return

        valid_boxes = []
        for box in boxes_yolo:
            x1, y1, x2, y2 = map(int, box.xyxy[0].cpu().numpy())
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(cv_image.shape[1], x2), min(cv_image.shape[0], y2)

            if x2 - x1 < MIN_CROP_SIZE or y2 - y1 < MIN_CROP_SIZE:
                continue

            valid_boxes.append((x1, y1, x2, y2))

        chicken_ids = self.tracker.update(valid_boxes)

        has_any_sick = False
        max_sick_conf = 0.0

        for box_coords, chicken_id in zip(valid_boxes, chicken_ids):
            x1, y1, x2, y2 = box_coords

            chicken_crop = cv_image[y1:y2, x1:x2]

            disease_results = self.disease_model.predict(chicken_crop, verbose=False)[0]
            probs = disease_results.probs
            if probs is None:
                continue

            top_idx = int(probs.top1)
            top_conf = float(probs.top1conf.cpu().numpy())
            class_name = self.disease_model.names[top_idx]
            disease, stage = parse_disease_class(class_name)

            if chicken_id not in self.tracked_chickens:
                self.tracked_chickens[chicken_id] = {
                    'history': deque(maxlen=HISTORY_SIZE),
                    'published_disease': None,
                    'published_stage': None,
                    'last_published': 0.0,
                    'first_seen': now,
                    'last_seen': now,
                }

            tracked = self.tracked_chickens[chicken_id]
            tracked['last_seen'] = now
            tracked['history'].append((disease, stage, top_conf, now))

            if top_conf < DISEASE_CONF_THRESHOLD:
                self._draw_box(annotated, box_coords, chicken_id, disease, stage, 
                               top_conf, is_published=False)
                continue

            stable = get_stable_diagnosis(tracked['history'], min_count=3)
            if stable is None:
                self._draw_box(annotated, box_coords, chicken_id, disease, stage, 
                               top_conf, is_published=False)
                continue

            stable_disease, stable_stage, stable_conf = stable

            first_occurrence_time = None
            for d, s, _, t in tracked['history']:
                if d == stable_disease and s == stable_stage:
                    first_occurrence_time = t
                    break

            if first_occurrence_time is None:
                continue

            if now - first_occurrence_time < CONFIRMATION_DURATION:
                self._draw_box(annotated, box_coords, chicken_id, disease, stage, 
                               top_conf, is_published=False)
                continue

            is_sick = stable_disease.lower() != "healthy"

            should_publish = False
            reason = ""

            if is_sick:
                time_since_last = now - tracked['last_published']
                if time_since_last < MIN_REPUBLISH_INTERVAL and tracked['published_disease'] is not None:
                    pass
                elif tracked['published_disease'] is None:
                    should_publish = True
                    reason = "first detection (confirmed)"
                elif tracked['published_disease'] != stable_disease:
                    should_publish = True
                    reason = f"disease changed: {tracked['published_disease']} -> {stable_disease}"
                elif tracked['published_stage'] != stable_stage:
                    should_publish = True
                    reason = f"stage changed: {tracked['published_stage']} -> {stable_stage}"
                elif now - tracked['last_published'] >= REMINDER_INTERVAL_SEC:
                    should_publish = True
                    reason = "5min reminder"

                if should_publish:
                    self._publish_anomaly(stable_disease, stable_stage, stable_conf, chicken_id)
                    tracked['published_disease'] = stable_disease
                    tracked['published_stage'] = stable_stage
                    tracked['last_published'] = now
                    self.total_unique_alerts += 1
                    self.get_logger().info(
                        f"  -> Chicken #{chicken_id}: {stable_disease} {stable_stage} "
                        f"({stable_conf:.0%}) - {reason}"
                    )

                has_any_sick = True
                max_sick_conf = max(max_sick_conf, stable_conf)
            else:
                if tracked['published_disease'] is not None:
                    tracked['published_disease'] = None
                    tracked['published_stage'] = None
                    self.get_logger().info(
                        f"  -> Chicken #{chicken_id}: now confirmed HEALTHY"
                    )

            self._draw_box(annotated, box_coords, chicken_id, stable_disease, 
                           stable_stage, stable_conf, is_published=should_publish)

        if has_any_sick:
            self._publish_sante("malade", max_sick_conf)
        else:
            self._publish_sante("saine", 0.95)

        self._publish_annotated(annotated, msg.header)
        self._cleanup_old_chickens(now)

        if self.frame_counter % 30 == 0:
            self.get_logger().info(
                f"Frame #{self.frame_counter}: {len(valid_boxes)} chickens visible | "
                f"tracked={len(self.tracked_chickens)} | "
                f"unique alerts so far={self.total_unique_alerts}"
            )

    def _draw_box(self, image, box_coords, chicken_id, disease, stage, conf, is_published):
        x1, y1, x2, y2 = box_coords
        is_sick = disease.lower() != "healthy"

        if is_published:
            color = (0, 0, 255) if is_sick else (0, 255, 0)
            thickness = 3
        else:
            color = (0, 165, 255)
            thickness = 1

        cv2.rectangle(image, (x1, y1), (x2, y2), color, thickness)
        label = f"#{chicken_id} {disease} {stage} {conf:.2f}"
        cv2.putText(
            image, label, (x1, max(y1 - 10, 20)),
            cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2
        )

    def _cleanup_old_chickens(self, now: float) -> None:
        to_remove = [
            cid for cid, info in self.tracked_chickens.items()
            if now - info['last_seen'] > FORGET_AFTER_SEC
        ]
        for cid in to_remove:
            self.get_logger().info(
                f"  -> Chicken #{cid} removed (not seen for {FORGET_AFTER_SEC}s)"
            )
            del self.tracked_chickens[cid]

    def _publish_anomaly(self, disease: str, stage: str, conf: float, chicken_id: int) -> None:
        msg = String()
        msg.data = f"maladie:{disease}, stade:{stage}, conf:{conf:.2f}, id:{chicken_id}"
        self.pub_anomalies.publish(msg)

    def _publish_sante(self, status: str, conf: float) -> None:
        msg = String()
        msg.data = f"status:{status}, conf:{conf:.2f}"
        self.pub_sante.publish(msg)

    def _publish_annotated(self, cv_image: np.ndarray, header) -> None:
        try:
            msg = cv2_to_ros_image(cv_image, header)
            self.pub_annotated.publish(msg)
        except Exception as e:
            self.get_logger().warn(f"annotated publish error: {e}")


def main(args=None):
    rclpy.init(args=args)
    node = PoulbotAiNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
