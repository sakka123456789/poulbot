#!/usr/bin/env python3
"""
line_detection_node.py
======================
Nœud ROS2 de détection de ligne pour le robot réel.

Pipeline complet (identique à celui utilisé pendant l'entraînement) :
  1. Réception scan LiDAR brut  (/scan)
  2. Filtrage par distance  (0.1m → 5.0m)
  3. Filtrage angulaire     (fenêtre frontale ±90°)
  4. Détection de ligne par RANSAC
  5. Lissage Kalman sur distance + angle
  6. Publication résultat   (/unilidar/line_distance_info)

Format publié : String  "distance:angle"  ex: "0.452:1.8"

Dépendances :
  pip install numpy scikit-learn --break-system-packages
"""

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import LaserScan
from std_msgs.msg import String

import numpy as np
from sklearn.linear_model import RANSACRegressor


# ══════════════════════════════════════════════════════════════════════════════
#  Filtre de Kalman 1D
# ══════════════════════════════════════════════════════════════════════════════
class KalmanFilter1D:
    """
    Filtre de Kalman simple pour lisser une valeur scalaire.
      Q = confiance dans le modèle de mouvement (petit = plus lisse)
      R = confiance dans la mesure capteur     (grand = plus lisse)
    """
    def __init__(self, process_noise=0.01, measurement_noise=0.1, initial_value=0.0):
        self.Q = process_noise
        self.R = measurement_noise
        self.x = initial_value
        self.P = 1.0

    def update(self, measurement: float) -> float:
        P_pred = self.P + self.Q
        K      = P_pred / (P_pred + self.R)
        self.x = self.x + K * (measurement - self.x)
        self.P = (1.0 - K) * P_pred
        return self.x


# ══════════════════════════════════════════════════════════════════════════════
#  Nœud principal
# ══════════════════════════════════════════════════════════════════════════════
class LineDetectionNode(Node):

    def __init__(self):
        super().__init__('line_detection_node')

        # ── Paramètres filtrage ───────────────────────────────────────────
        self.DIST_MIN      = 0.10    # m
        self.DIST_MAX      = 5.00    # m
        self.ANGLE_WIN_DEG = 90.0    # ° fenêtre frontale ±90°
        self.TARGET_DIST   = 0.45    # m  (identique à robot_env.py)

        # ── Filtres de Kalman ─────────────────────────────────────────────
        self.kf_distance = KalmanFilter1D(
            process_noise=0.005, measurement_noise=0.05,
            initial_value=self.TARGET_DIST)
        self.kf_angle = KalmanFilter1D(
            process_noise=0.1, measurement_noise=1.0,
            initial_value=0.0)

        # ── RANSAC ────────────────────────────────────────────────────────
        self.ransac = RANSACRegressor(
            min_samples=5,
            residual_threshold=0.05,
            max_trials=100,
            random_state=42)

        self.lost_count = 0

        # ── Topics ────────────────────────────────────────────────────────
        self.pub = self.create_publisher(String, '/unilidar/line_distance_info', 10)
        self.sub = self.create_subscription(LaserScan, '/scan', self.scan_callback, 10)

        self.get_logger().info(
            "[LineDetection] Nœud démarré — "
            f"dist=[{self.DIST_MIN},{self.DIST_MAX}]m  "
            f"angle=±{self.ANGLE_WIN_DEG}°  cible={self.TARGET_DIST}m")

    # ── Callback principal ─────────────────────────────────────────────────
    def scan_callback(self, msg: LaserScan):

        # 1 — Tableaux numpy
        ranges = np.array(msg.ranges, dtype=np.float32)
        angles = np.linspace(msg.angle_min, msg.angle_max, len(ranges), dtype=np.float32)

        # 2 — Filtre distance
        dist_mask  = np.isfinite(ranges) & (ranges >= self.DIST_MIN) & (ranges <= self.DIST_MAX)

        # 3 — Filtre angulaire
        win_rad    = np.radians(self.ANGLE_WIN_DEG)
        angle_mask = np.abs(angles) <= win_rad

        mask = dist_mask & angle_mask

        if np.sum(mask) < 5:
            self._publish_lost()
            return

        r_f = ranges[mask]
        a_f = angles[mask]

        # 4 — Cartésien
        x_pts = (r_f * np.sin(a_f)).reshape(-1, 1)
        y_pts =  r_f * np.cos(a_f)

        # 5 — RANSAC
        try:
            self.ransac.fit(x_pts, y_pts)
        except Exception as e:
            self.get_logger().warn(f"[LineDetection] RANSAC échoué : {e}")
            self._publish_lost()
            return

        if self.ransac.inlier_mask_ is None or np.sum(self.ransac.inlier_mask_) < 5:
            self._publish_lost()
            return

        # 6 — Distance et angle depuis la droite RANSAC
        a_coef = float(self.ransac.estimator_.coef_[0])
        b_coef = float(self.ransac.estimator_.intercept_)

        # Distance perpendiculaire du robot à la ligne
        distance_raw = abs(b_coef) / np.sqrt(1.0 + a_coef ** 2)

        # Angle entre le robot et la ligne
        angle_raw = float(np.degrees(np.arctan(a_coef)))

        # 7 — Kalman
        distance_k = self.kf_distance.update(distance_raw)
        angle_k    = self.kf_angle.update(angle_raw)

        # 8 — Clamp dans l'observation space (identique à robot_env.py)
        distance_k = float(np.clip(distance_k, 0.20, 1.00))
        angle_k    = float(np.clip(angle_k,   -89.0, 89.0))

        # 9 — Publication
        self.lost_count = 0
        self._publish(distance_k, angle_k)

        self.get_logger().debug(
            f"[LineDetection] "
            f"d_raw={distance_raw:.3f}→d_k={distance_k:.3f}m  "
            f"a_raw={angle_raw:.1f}°→a_k={angle_k:.1f}°")

    # ── Helpers ───────────────────────────────────────────────────────────
    def _publish(self, distance: float, angle: float):
        msg = String()
        msg.data = f"{distance:.4f}:{angle:.2f}"
        self.pub.publish(msg)

    def _publish_lost(self):
        self.lost_count += 1
        msg = String()
        msg.data = "-1.0:0.0"
        self.pub.publish(msg)
        if self.lost_count == 1:
            self.get_logger().warn("[LineDetection] Ligne perdue")


# ══════════════════════════════════════════════════════════════════════════════
def main(args=None):
    rclpy.init(args=args)
    node = LineDetectionNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        node.get_logger().info("[LineDetection] Arrêt")
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
