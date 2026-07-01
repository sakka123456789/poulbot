#!/usr/bin/env python3
"""
PoulBot AI Node v3 — Pipeline 2 étages avec TRACKER MAISON (IOU-based).

Améliorations vs v1 :
  - Tracker IOU custom (pas besoin de ByteTrack, compatible NumPy 2.x)
  - Une seule alerte par poule au début
  - Rappel toutes les 5 minutes si la poule est toujours malade
  - Nouvelle alerte si la maladie change (Coryza → Newcastle) ou si stade change
  - Oublie les poules qui ont disparu depuis plus de 30 secondes

Le tracker IOU :
  - À chaque frame, on calcule l'IOU (chevauchement) entre chaque boîte 
    de la frame courante et celles de la frame précédente.
  - Si IOU > 0.3 → c'est la même poule, on garde son ID.
  - Sinon → nouvelle poule, on lui donne un nouvel ID.
  - Marche bien si les poules ne bougent pas trop vite entre 2 frames.

⚠ Version sans cv_bridge : conversion ROS Image ↔ OpenCV via numpy.

Abonnements :
  - /image_raw                (sensor_msgs/Image)

Publications :
  - /anomalies                (std_msgs/String)  → "maladie:Newcastle, stade:Severe, conf:0.87, id:3"
  - /sante                    (std_msgs/String)  → "status:saine, conf:0.95"
  - /image_annotated          (sensor_msgs/Image) → flux vidéo avec boîtes + IDs
"""

import time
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
DISEASE_CONF_THRESHOLD = 0.5
INFERENCE_INTERVAL_SEC = 0.3

# ─── Paramètres anti-spam ────────────────────────────────────────────────────
REMINDER_INTERVAL_SEC = 300    # 5 min : rappel si poule toujours malade
FORGET_AFTER_SEC = 30          # oublie une poule si pas vue depuis 30s

# ─── Paramètres tracker IOU ──────────────────────────────────────────────────
IOU_MATCH_THRESHOLD = 0.3      # IOU minimum pour considérer "même poule"
TRACKER_MAX_DISAPPEARED_FRAMES = 5  # nb frames sans détection avant oubli


# ─── Conversion manuelle ROS ↔ OpenCV ────────────────────────────────────────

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


# ─── Parsing des classes du modèle ──────────────────────────────────────────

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


# ─── TRACKER IOU MAISON (sans dépendance) ───────────────────────────────────

def compute_iou(box1: tuple, box2: tuple) -> float:
    """
    Calcule l'IOU (Intersection over Union) entre 2 boîtes.
    Chaque boîte = (x1, y1, x2, y2).
    Retourne une valeur entre 0 (pas de chevauchement) et 1 (identiques).
    """
    x1_1, y1_1, x2_1, y2_1 = box1
    x1_2, y1_2, x2_2, y2_2 = box2

    # Coordonnées de l'intersection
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
    """
    Tracker simple basé sur l'IOU entre boîtes de frames consécutives.
    Donne un ID stable à chaque détection.
    """

    def __init__(self, iou_threshold: float = 0.3, max_disappeared: int = 5):
        self.iou_threshold = iou_threshold
        self.max_disappeared = max_disappeared
        self.next_id = 1
        # tracks[id] = {'box': (x1,y1,x2,y2), 'disappeared': int}
        self.tracks: dict[int, dict] = {}

    def update(self, boxes: list) -> list[int]:
        """
        Reçoit la liste des boîtes de la frame courante.
        Retourne la liste des IDs assignés (même longueur que boxes).
        """
        if not boxes:
            # Aucune détection : tout le monde "disparaît" d'une frame
            for tid in list(self.tracks.keys()):
                self.tracks[tid]['disappeared'] += 1
                if self.tracks[tid]['disappeared'] > self.max_disappeared:
                    del self.tracks[tid]
            return []

        # Si aucun track existant, tout le monde est nouveau
        if not self.tracks:
            ids = []
            for box in boxes:
                tid = self.next_id
                self.next_id += 1
                self.tracks[tid] = {'box': box, 'disappeared': 0}
                ids.append(tid)
            return ids

        # Calcul de la matrice IOU (boxes x tracks)
        track_ids = list(self.tracks.keys())
        track_boxes = [self.tracks[tid]['box'] for tid in track_ids]

        iou_matrix = np.zeros((len(boxes), len(track_ids)), dtype=np.float32)
        for i, box in enumerate(boxes):
            for j, tbox in enumerate(track_boxes):
                iou_matrix[i, j] = compute_iou(box, tbox)

        assigned_ids = [None] * len(boxes)
        used_track_idx = set()

        # Pour chaque détection, trouver le meilleur track disponible
        # On itère par ordre décroissant d'IOU (meilleur match d'abord)
        flat_indices = np.argsort(iou_matrix.ravel())[::-1]
        for flat_idx in flat_indices:
            i = flat_idx // len(track_ids)
            j = flat_idx % len(track_ids)

            if iou_matrix[i, j] < self.iou_threshold:
                break  # plus aucun match possible
            if assigned_ids[i] is not None:
                continue
            if j in used_track_idx:
                continue

            tid = track_ids[j]
            assigned_ids[i] = tid
            used_track_idx.add(j)
            self.tracks[tid]['box'] = boxes[i]
            self.tracks[tid]['disappeared'] = 0

        # Détections sans match → nouveaux IDs
        for i, tid in enumerate(assigned_ids):
            if tid is None:
                new_id = self.next_id
                self.next_id += 1
                self.tracks[new_id] = {'box': boxes[i], 'disappeared': 0}
                assigned_ids[i] = new_id

        # Tracks non matchés → incrémenter leur compteur de disparition
        for j, tid in enumerate(track_ids):
            if j not in used_track_idx:
                self.tracks[tid]['disappeared'] += 1
                if self.tracks[tid]['disappeared'] > self.max_disappeared:
                    del self.tracks[tid]

        return assigned_ids


# ─── Node ROS2 principal ────────────────────────────────────────────────────

class PoulbotAiNode(Node):
    def __init__(self) -> None:
        super().__init__("poulbot_ai_node")

        # Chargement des modèles
        self.get_logger().info("Loading chicken detector...")
        if not CHICKEN_DETECTOR_PATH.exists():
            raise FileNotFoundError(CHICKEN_DETECTOR_PATH)
        self.chicken_model = YOLO(str(CHICKEN_DETECTOR_PATH))

        self.get_logger().info("Loading disease identifier...")
        if not DISEASE_IDENTIFIER_PATH.exists():
            raise FileNotFoundError(DISEASE_IDENTIFIER_PATH)
        self.disease_model = YOLO(str(DISEASE_IDENTIFIER_PATH))

        self.get_logger().info("Models loaded ✓")

        # Tracker IOU maison
        self.tracker = IOUTracker(
            iou_threshold=IOU_MATCH_THRESHOLD,
            max_disappeared=TRACKER_MAX_DISAPPEARED_FRAMES,
        )

        # QoS image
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

        # État interne
        self.last_inference_time = 0.0
        self.frame_counter = 0
        self.tracked_chickens: dict = {}
        self.total_unique_alerts = 0

        self.get_logger().info("PoulBot AI Node v3 (custom IOU tracker) ready ✓")
        self.get_logger().info(f"  Reminder interval: {REMINDER_INTERVAL_SEC}s")
        self.get_logger().info(f"  Forget after: {FORGET_AFTER_SEC}s")
        self.get_logger().info(f"  IOU match threshold: {IOU_MATCH_THRESHOLD}")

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

        # ── Étape 1 : DÉTECTION simple (sans tracker YOLO) ─────────────────
        results = self.chicken_model.predict(
            cv_image, conf=CHICKEN_CONF_THRESHOLD, verbose=False
        )[0]

        annotated = cv_image.copy()
        boxes_yolo = results.boxes

        # Aucune poule détectée
        if boxes_yolo is None or len(boxes_yolo) == 0:
            self._publish_sante("saine", 1.0)
            self._publish_annotated(annotated, msg.header)
            self.tracker.update([])  # signale "rien détecté" au tracker
            self._cleanup_old_chickens(now)
            return

        # ── Étape 2 : extraire les boîtes valides ──────────────────────────
        valid_boxes = []
        valid_indices = []
        for i, box in enumerate(boxes_yolo):
            x1, y1, x2, y2 = map(int, box.xyxy[0].cpu().numpy())
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(cv_image.shape[1], x2), min(cv_image.shape[0], y2)

            if x2 - x1 < 20 or y2 - y1 < 20:
                continue

            valid_boxes.append((x1, y1, x2, y2))
            valid_indices.append(i)

        # ── Étape 3 : assigner des IDs avec le tracker IOU ─────────────────
        chicken_ids = self.tracker.update(valid_boxes)

        # ── Étape 4 : pour chaque poule, classifier la maladie ─────────────
        has_any_sick = False
        max_sick_conf = 0.0

        for idx, (box_coords, chicken_id) in enumerate(zip(valid_boxes, chicken_ids)):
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
            is_sick = disease.lower() != "healthy"

            # Met à jour la mémoire
            if chicken_id not in self.tracked_chickens:
                self.tracked_chickens[chicken_id] = {
                    'disease': None,
                    'stage': None,
                    'last_published': 0.0,
                    'first_seen': now,
                    'last_seen': now,
                }
            self.tracked_chickens[chicken_id]['last_seen'] = now

            # ─── LOGIQUE ANTI-SPAM ────────────────────────────────────────
            should_publish = False
            reason = ""

            if is_sick and top_conf >= DISEASE_CONF_THRESHOLD:
                tracked = self.tracked_chickens[chicken_id]

                if tracked['disease'] is None:
                    should_publish = True
                    reason = "first detection"
                elif tracked['disease'] != disease:
                    should_publish = True
                    reason = f"disease changed: {tracked['disease']} -> {disease}"
                elif tracked['stage'] != stage:
                    should_publish = True
                    reason = f"stage changed: {tracked['stage']} -> {stage}"
                elif now - tracked['last_published'] >= REMINDER_INTERVAL_SEC:
                    should_publish = True
                    reason = "5min reminder"

                if should_publish:
                    self._publish_anomaly(disease, stage, top_conf, chicken_id)
                    tracked['disease'] = disease
                    tracked['stage'] = stage
                    tracked['last_published'] = now
                    self.total_unique_alerts += 1
                    self.get_logger().info(
                        f"  -> Chicken #{chicken_id}: {disease} {stage} "
                        f"({top_conf:.0%}) - {reason}"
                    )

                has_any_sick = True
                max_sick_conf = max(max_sick_conf, top_conf)

            else:
                if chicken_id in self.tracked_chickens:
                    if self.tracked_chickens[chicken_id]['disease'] is not None:
                        self.tracked_chickens[chicken_id]['disease'] = None
                        self.tracked_chickens[chicken_id]['stage'] = None
                        self.get_logger().info(
                            f"  -> Chicken #{chicken_id}: now appears HEALTHY"
                        )

            # Annotation visuelle
            color = (0, 0, 255) if is_sick else (0, 255, 0)
            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
            label = f"#{chicken_id} {disease} {stage} {top_conf:.2f}"
            cv2.putText(
                annotated, label, (x1, max(y1 - 10, 20)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2
            )

        # ── Publier statut santé global ────────────────────────────────────
        if has_any_sick:
            self._publish_sante("malade", max_sick_conf)
        else:
            self._publish_sante("saine", 0.95)

        self._publish_annotated(annotated, msg.header)
        self._cleanup_old_chickens(now)

        # Log toutes les 30 frames
        if self.frame_counter % 30 == 0:
            self.get_logger().info(
                f"Frame #{self.frame_counter}: {len(valid_boxes)} chickens visible | "
                f"tracked={len(self.tracked_chickens)} | "
                f"unique alerts so far={self.total_unique_alerts}"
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
