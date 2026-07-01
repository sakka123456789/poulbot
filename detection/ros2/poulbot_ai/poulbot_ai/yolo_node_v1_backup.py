#!/usr/bin/env python3
"""
PoulBot AI Node — Pipeline 2 étages pour détection de maladies aviaires.

⚠ Version sans cv_bridge : la conversion ROS Image ↔ OpenCV est faite
manuellement avec numpy, pour éviter les conflits NumPy 1.x / 2.x.

Abonnements :
  - /image_raw                (sensor_msgs/Image)

Publications :
  - /anomalies                (std_msgs/String)  → "maladie:Newcastle, stade:Severe, conf:0.87"
  - /sante                    (std_msgs/String)  → "status:saine, conf:0.95" ou "status:malade, conf:0.87"
  - /image_annotated          (sensor_msgs/Image) → flux vidéo avec boîtes dessinées (optionnel, pour debug)

Pipeline :
  1. chicken_detection.pt   : détecte les poulets dans l'image
  2. disease_identifier.pt  : pour chaque poulet détecté, identifie la maladie et le stade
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


# ─── Chemins des modèles (adapte si besoin) ──────────────────────────────────
CHICKEN_DETECTOR_PATH = Path.home() / "runs/detect/chicken_detection/weights/best.pt"
DISEASE_IDENTIFIER_PATH = Path.home() / "runs/classify/disease_identifier/weights/best.pt"

# ─── Paramètres de détection ─────────────────────────────────────────────────
CHICKEN_CONF_THRESHOLD = 0.4   # seuil pour considérer qu'un poulet est détecté
DISEASE_CONF_THRESHOLD = 0.5   # seuil pour publier une maladie
PUBLISH_INTERVAL_SEC = 1.0     # ne publier /anomalies qu'une fois par seconde max
INFERENCE_INTERVAL_SEC = 0.3   # faire l'inférence ~3 fois par seconde


# ─── Conversion manuelle ROS ↔ OpenCV (remplace cv_bridge) ──────────────────

def ros_image_to_cv2(msg: Image) -> np.ndarray:
    """
    Convertit sensor_msgs/Image → numpy BGR (format OpenCV natif).
    Supporte les encodages les plus courants émis par v4l2_camera : yuv422_yuy2, bgr8, rgb8.
    """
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
        # YUYV : 2 octets par pixel
        img = data.reshape((h, w, 2))
        return cv2.cvtColor(img, cv2.COLOR_YUV2BGR_YUYV)

    if encoding == "bgra8":
        img = data.reshape((h, w, 4))
        return cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)

    if encoding == "rgba8":
        img = data.reshape((h, w, 4))
        return cv2.cvtColor(img, cv2.COLOR_RGBA2BGR)

    # Fallback : tente 3 canaux
    try:
        return data.reshape((h, w, 3))
    except ValueError as e:
        raise ValueError(f"Unsupported image encoding '{encoding}': {e}")


def cv2_to_ros_image(cv_image: np.ndarray, header) -> Image:
    """Convertit numpy BGR → sensor_msgs/Image (bgr8)."""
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
    """
    Convertit 'Newcastle_Severe' → ('Newcastle', 'Severe')
    Convertit 'Heatlhy' → ('Healthy', 'Saine')
    """
    if class_name.lower().startswith("heal") or class_name.lower().startswith("heat"):
        return ("Healthy", "Saine")

    if "_" in class_name:
        parts = class_name.rsplit("_", 1)
        disease = parts[0]
        stage_raw = parts[1]
    else:
        disease = class_name
        stage_raw = "Unknown"

    # Normaliser les stades (format attendu par l'app : Severe / Modéré / Léger)
    stage_map = {
        "Early":    "Léger",
        "Moderate": "Modéré",
        "Severe":   "Severe",
    }
    stage = stage_map.get(stage_raw, stage_raw)

    return (disease, stage)


# ─── Node ROS2 principal ────────────────────────────────────────────────────

class PoulbotAiNode(Node):
    def __init__(self) -> None:
        super().__init__("poulbot_ai_node")

        # ── Chargement des modèles ──────────────────────────────────────────
        self.get_logger().info("Loading chicken detector...")
        if not CHICKEN_DETECTOR_PATH.exists():
            self.get_logger().error(f"Model not found: {CHICKEN_DETECTOR_PATH}")
            raise FileNotFoundError(CHICKEN_DETECTOR_PATH)
        self.chicken_model = YOLO(str(CHICKEN_DETECTOR_PATH))

        self.get_logger().info("Loading disease identifier...")
        if not DISEASE_IDENTIFIER_PATH.exists():
            self.get_logger().error(f"Model not found: {DISEASE_IDENTIFIER_PATH}")
            raise FileNotFoundError(DISEASE_IDENTIFIER_PATH)
        self.disease_model = YOLO(str(DISEASE_IDENTIFIER_PATH))

        self.get_logger().info("Models loaded successfully ✓")

        # ── QoS adaptée pour le flux image ──────────────────────────────────
        image_qos = QoSProfile(
            reliability=QoSReliabilityPolicy.BEST_EFFORT,
            history=QoSHistoryPolicy.KEEP_LAST,
            depth=1,
        )

        # ── Abonnement à la caméra ──────────────────────────────────────────
        self.sub_image = self.create_subscription(
            Image, "/image_raw", self.image_callback, image_qos
        )

        # ── Publications ────────────────────────────────────────────────────
        self.pub_anomalies = self.create_publisher(String, "/anomalies", 10)
        self.pub_sante = self.create_publisher(String, "/sante", 10)
        self.pub_annotated = self.create_publisher(Image, "/image_annotated", image_qos)

        # ── État interne ────────────────────────────────────────────────────
        self.last_inference_time = 0.0
        self.last_publish_time = 0.0
        self.frame_counter = 0

        self.get_logger().info("PoulBot AI Node ready, waiting for images on /image_raw")

    def image_callback(self, msg: Image) -> None:
        """Callback appelé à chaque image reçue de la caméra."""
        now = time.time()

        # Throttle : on ne fait pas l'inférence à chaque frame
        if now - self.last_inference_time < INFERENCE_INTERVAL_SEC:
            return
        self.last_inference_time = now

        # Conversion ROS Image → OpenCV BGR (sans cv_bridge)
        try:
            cv_image = ros_image_to_cv2(msg)
        except Exception as e:
            self.get_logger().warn(f"Image conversion error: {e}")
            return

        self.frame_counter += 1

        # ── Étape 1 : détecter les poulets ─────────────────────────────────
        chicken_results = self.chicken_model.predict(
            cv_image, conf=CHICKEN_CONF_THRESHOLD, verbose=False
        )[0]

        annotated = cv_image.copy()
        boxes = chicken_results.boxes

        if boxes is None or len(boxes) == 0:
            self._publish_sante("saine", 1.0)
            self._publish_annotated(annotated, msg.header)
            return

        # ── Étape 2 : pour chaque poulet, classifier la maladie ────────────
        worst_anomaly = None
        has_any_sick = False

        for i, box in enumerate(boxes):
            x1, y1, x2, y2 = map(int, box.xyxy[0].cpu().numpy())
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(cv_image.shape[1], x2), min(cv_image.shape[0], y2)

            if x2 - x1 < 20 or y2 - y1 < 20:
                continue

            chicken_crop = cv_image[y1:y2, x1:x2]

            # Classification de la maladie
            disease_results = self.disease_model.predict(
                chicken_crop, verbose=False
            )[0]

            probs = disease_results.probs
            if probs is None:
                continue

            top_idx = int(probs.top1)
            top_conf = float(probs.top1conf.cpu().numpy())
            class_name = self.disease_model.names[top_idx]

            disease, stage = parse_disease_class(class_name)
            is_sick = disease.lower() != "healthy"

            # Dessiner la boîte sur l'image annotée
            color = (0, 0, 255) if is_sick else (0, 255, 0)
            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
            label = f"{disease} {stage} {top_conf:.2f}"
            cv2.putText(
                annotated, label, (x1, max(y1 - 10, 20)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2
            )

            if is_sick and top_conf >= DISEASE_CONF_THRESHOLD:
                has_any_sick = True
                if worst_anomaly is None or top_conf > worst_anomaly[2]:
                    worst_anomaly = (disease, stage, top_conf)

        # ── Publier les résultats ──────────────────────────────────────────
        if worst_anomaly is not None:
            disease, stage, conf = worst_anomaly
            self._publish_anomaly(disease, stage, conf)
            self._publish_sante("malade", conf)
        else:
            self._publish_sante("saine", 0.95)

        self._publish_annotated(annotated, msg.header)

        # Log toutes les 30 frames
        if self.frame_counter % 30 == 0:
            n_chickens = len(boxes)
            status = "SICK" if has_any_sick else "healthy"
            self.get_logger().info(
                f"Frame #{self.frame_counter}: {n_chickens} chickens detected, status: {status}"
            )

    def _publish_anomaly(self, disease: str, stage: str, conf: float) -> None:
        """Publie sur /anomalies au format attendu par l'app."""
        now = time.time()
        if now - self.last_publish_time < PUBLISH_INTERVAL_SEC:
            return
        self.last_publish_time = now

        msg = String()
        msg.data = f"maladie:{disease}, stade:{stage}, conf:{conf:.2f}"
        self.pub_anomalies.publish(msg)
        self.get_logger().info(f"→ /anomalies: {msg.data}")

    def _publish_sante(self, status: str, conf: float) -> None:
        """Publie sur /sante."""
        msg = String()
        msg.data = f"status:{status}, conf:{conf:.2f}"
        self.pub_sante.publish(msg)

    def _publish_annotated(self, cv_image: np.ndarray, header) -> None:
        """Publie l'image annotée pour debug visuel."""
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
