#!/usr/bin/env python3
"""
PoulBot AI Node v4 — Pipeline 2 étages avec TRACKER MAISON + STABILISATION.

NOUVEAUTÉS v4 (vs v3) :
  - Stabilisation : un changement de maladie/stade doit être confirmé pendant 
    CONFIRMATION_DURATION secondes avant d'être publié
  - Cooldown : minimum MIN_REPUBLISH_INTERVAL secondes entre 2 publications 
    pour la même poule (évite le spam même si le modèle oscille)
  - Seuil de confiance plus élevé (75% au lieu de 50%) pour ignorer les 
    détections incertaines

Ces 3 mesures ensemble éliminent le spam dû aux oscillations du modèle YOLO 
(quand il hésite entre 2 maladies sur la même poule).

Pipeline :
  1. Détection (YOLO chicken_detection)
  2. Tracker IOU maison → assignation d'ID stable
  3. Classification maladie (YOLO disease_identifier)
  4. Stabilisation (vote sur les N dernières détections)
  5. Publication anti-spam (cooldown + filtrage des changements transitoires)
"""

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
DISEASE_CONF_THRESHOLD = 0.75   # ⬆ Plus strict : on ignore les détections incertaines
INFERENCE_INTERVAL_SEC = 0.3

# ─── Paramètres anti-spam (NOUVEAUX) ─────────────────────────────────────────
REMINDER_INTERVAL_SEC = 300         # 5 min : rappel si poule toujours malade
FORGET_AFTER_SEC = 30               # oublie une poule si pas vue depuis 30s
CONFIRMATION_DURATION = 3.0         # une maladie doit être détectée pendant 3s
                                    # avant d'être considérée comme valide
MIN_REPUBLISH_INTERVAL = 30.0       # min 30s entre 2 publications pour la même poule
HISTORY_SIZE = 10                   # garder les 10 dernières détections par poule

# ─── Paramètres tracker IOU ──────────────────────────────────────────────────
IOU_MATCH_THRESHOLD = 0.3
TRACKER_MAX_DISAPPEARED_FRAMES = 5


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


# ─── TRACKER IOU MAISON ─────────────────────────────────────────────────────

def compute_iou(box1: tuple, box2: tuple) -> float:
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


class IOUTracker:
    def __init__(self, iou_threshold: float = 0.3, max_disappeared: int = 5):
        self.iou_threshold = iou_threshold
        self.max_disappeared = max_disappeared
        self.next_id = 1
        self.tracks: dict[int, dict] = {}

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

        iou_matrix = np.zeros((len(boxes), len(track_ids)), dtype=np.float32)
        for i, box in enumerate(boxes):
            for j, tbox in enumerate(track_boxes):
                iou_matrix[i, j] = compute_iou(box, tbox)

        assigned_ids = [None] * len(boxes)
        used_track_idx = set()

        flat_indices = np.argsort(iou_matrix.ravel())[::-1]
        for flat_idx in flat_indices:
            i = flat_idx // len(track_ids)
            j = flat_idx % len(track_ids)

            if iou_matrix[i, j] < self.iou_threshold:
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

        for i, tid in enumerate(assigned_ids):
            if tid is None:
                new_id = self.next_id
                self.next_id += 1
                self.tracks[new_id] = {'box': boxes[i], 'disappeared': 0}
                assigned_ids[i] = new_id

        for j, tid in enumerate(track_ids):
            if j not in used_track_idx:
                self.tracks[tid]['disappeared'] += 1
                if self.tracks[tid]['disappeared'] > self.max_disappeared:
                    del self.tracks[tid]

        return assigned_ids


# ─── STABILISATEUR DE DIAGNOSTIC ────────────────────────────────────────────

def get_stable_diagnosis(history: deque, min_count: int = 3) -> tuple[str, str, float] | None:
    """
    Analyse l'historique des détections pour une poule et retourne 
    le diagnostic le plus probable.

    history = deque de tuples (disease, stage, conf, timestamp)
    
    Retourne (disease, stage, avg_conf) si une maladie est détectée 
    de façon stable (au moins min_count fois sur les dernières détections),
    ou None si pas de consensus.
    """
    if len(history) < min_count:
        return None

    # Compter les votes pour chaque (disease, stage)
    votes: dict[tuple, list] = {}
    for disease, stage, conf, _ in history:
        key = (disease, stage)
        votes.setdefault(key, []).append(conf)

    # Trouver le diagnostic majoritaire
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

        self.tracker = IOUTracker(
            iou_threshold=IOU_MATCH_THRESHOLD,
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

        self.get_logger().info("PoulBot AI Node v4 (stable detection) ready ✓")
        self.get_logger().info(f"  Disease confidence threshold: {DISEASE_CONF_THRESHOLD}")
        self.get_logger().info(f"  Confirmation duration: {CONFIRMATION_DURATION}s")
        self.get_logger().info(f"  Min republish interval: {MIN_REPUBLISH_INTERVAL}s")
        self.get_logger().info(f"  Reminder interval: {REMINDER_INTERVAL_SEC}s")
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

        # Détection
        results = self.chicken_model.predict(
            cv_image, conf=CHICKEN_CONF_THRESHOLD, verbose=False
        )[0]

        annotated = cv_image.copy()
        boxes_yolo = results.boxes

        if boxes_yolo is None or len(boxes_yolo) == 0:
            self._publish_sante("saine", 1.0)
            self._publish_annotated(annotated, msg.header)
            self.tracker.update([])
            self._cleanup_old_chickens(now)
            return

        # Extraire boîtes valides
        valid_boxes = []
        for box in boxes_yolo:
            x1, y1, x2, y2 = map(int, box.xyxy[0].cpu().numpy())
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(cv_image.shape[1], x2), min(cv_image.shape[0], y2)

            if x2 - x1 < 20 or y2 - y1 < 20:
                continue

            valid_boxes.append((x1, y1, x2, y2))

        # Tracker → IDs
        chicken_ids = self.tracker.update(valid_boxes)

        # Pour chaque poule, classifier ET stabiliser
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

            # Initialiser la mémoire de cette poule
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

            # Ajouter à l'historique
            tracked['history'].append((disease, stage, top_conf, now))

            # Filtrer les détections de faible confiance
            if top_conf < DISEASE_CONF_THRESHOLD:
                # Annotation visuelle (sans publier)
                self._draw_box(annotated, box_coords, chicken_id, disease, stage, 
                               top_conf, is_published=False)
                continue

            # Vérifier que la détection est stable depuis CONFIRMATION_DURATION
            stable = get_stable_diagnosis(tracked['history'], min_count=3)
            if stable is None:
                self._draw_box(annotated, box_coords, chicken_id, disease, stage, 
                               top_conf, is_published=False)
                continue

            stable_disease, stable_stage, stable_conf = stable

            # Vérifier que cette détection stable dure depuis CONFIRMATION_DURATION
            # = la première occurrence de ce diagnostic est >= CONFIRMATION_DURATION dans le passé
            first_occurrence_time = None
            for d, s, _, t in tracked['history']:
                if d == stable_disease and s == stable_stage:
                    first_occurrence_time = t
                    break

            if first_occurrence_time is None:
                continue

            if now - first_occurrence_time < CONFIRMATION_DURATION:
                # Pas encore assez stable
                self._draw_box(annotated, box_coords, chicken_id, disease, stage, 
                               top_conf, is_published=False)
                continue

            is_sick = stable_disease.lower() != "healthy"

            # ─── LOGIQUE DE PUBLICATION ──────────────────────────────────
            should_publish = False
            reason = ""

            if is_sick:
                # Vérifier le cooldown
                time_since_last = now - tracked['last_published']
                if time_since_last < MIN_REPUBLISH_INTERVAL and tracked['published_disease'] is not None:
                    # Cooldown actif, on ne publie pas
                    pass
                # Cas 1 : nouvelle poule malade
                elif tracked['published_disease'] is None:
                    should_publish = True
                    reason = "first detection (confirmed)"
                # Cas 2 : maladie a changé (avec cooldown OK)
                elif tracked['published_disease'] != stable_disease:
                    should_publish = True
                    reason = f"disease changed: {tracked['published_disease']} -> {stable_disease}"
                # Cas 3 : stade a changé (avec cooldown OK)
                elif tracked['published_stage'] != stable_stage:
                    should_publish = True
                    reason = f"stage changed: {tracked['published_stage']} -> {stable_stage}"
                # Cas 4 : rappel après 5 min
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
                # Stable diagnosis = saine
                if tracked['published_disease'] is not None:
                    tracked['published_disease'] = None
                    tracked['published_stage'] = None
                    self.get_logger().info(
                        f"  -> Chicken #{chicken_id}: now confirmed HEALTHY"
                    )

            # Annotation visuelle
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
            # Détection en cours (pas encore confirmée)
            color = (0, 165, 255)  # orange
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
