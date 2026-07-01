#!/usr/bin/env python3
"""
ppo_real_node.py
================
Nœud ROS2 qui charge le modèle PPO entraîné et commande le vrai robot
via /cmd_vel (reçu ensuite par serial_twist_node.py → ESP32).

Architecture :
  line_detection_node  →  /unilidar/line_distance_info
                                     ↓
                          ppo_real_node  (ce fichier)
                                     ↓
                              /cmd_vel (Twist)
                                     ↓
                         serial_twist_node → ESP32 → Moteurs

Actions PPO :
  0 → Avancer tout droit       (v=0.15 m/s, w=0.0)
  1 → Corriger vers la gauche  (v=0.10 m/s, w=+0.3)
  2 → Corriger vers la droite  (v=0.10 m/s, w=-0.3)

Usage :
  python3 ppo_real_node.py --model ~/ros2_ws/ppo/model_ppo_final.zip
"""

import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
from std_msgs.msg import String

import numpy as np
import argparse
import os
import sys
import time

# ── Stable-Baselines3 ──────────────────────────────────────────────────────
try:
    from stable_baselines3 import PPO
except ImportError:
    print("[ERREUR] stable-baselines3 non installé.")
    print("         pip install stable-baselines3")
    sys.exit(1)

# ── Topic custom (même structure que dans ton projet) ──────────────────────
# Si tu as un message custom, importe-le ici.
# Sinon on lit depuis /unilidar/line_distance_info via std_msgs/String
# Format attendu : "distance:angle"  ex: "0.45:2.3"
# Adapte ci-dessous si tu utilises un message custom.
USE_CUSTOM_MSG = False   # ← Passe à True si tu as un message custom

if USE_CUSTOM_MSG:
    # from unilidar_msgs.msg import LineDistanceInfo   # adapte le package
    pass


# ══════════════════════════════════════════════════════════════════════════════
class PPORealNode(Node):
    """
    Lit /unilidar/line_distance_info, prédit une action PPO,
    publie la commande sur /cmd_vel.
    """

    def __init__(self, model_path: str):
        super().__init__('ppo_real_node')

        # ── Chargement du modèle ──────────────────────────────────────────
        if not os.path.exists(model_path):
            self.get_logger().error(f"Modèle introuvable : {model_path}")
            sys.exit(1)

        self.model = PPO.load(model_path)
        self.get_logger().info(f"[PPO] Modèle chargé : {model_path}")

        # ── Paramètres de normalisation (identiques à robot_env.py) ───────
        self.target_dist = 0.45   # m  — distance cible
        self.dist_min    = 0.20   # m
        self.dist_max    = 1.00   # m
        self.angle_max   = 89.0   # °

        # ── Mapping action → (v_linear, v_angular) ────────────────────────
        # Adapte ces valeurs si ton entraînement utilisait d'autres vitesses
        self.action_map = {
            0: (0.15,  0.0),   # Avancer tout droit
            1: (0.10,  0.3),   # Corriger gauche
            2: (0.10, -0.3),   # Corriger droite
        }

        # ── État interne ──────────────────────────────────────────────────
        self.last_obs_time = 0.0
        self.obs_timeout   = 1.0   # sec — stop si pas d'observation
        self.running       = True

        # ── Publishers ────────────────────────────────────────────────────
        self.cmd_pub    = self.create_publisher(Twist, '/cmd_vel', 10)
        self.status_pub = self.create_publisher(String, '/ppo/status', 10)

        # ── Subscriber ────────────────────────────────────────────────────
        # Format String : "distance:angle"  (ex: "0.452:1.8")
        self.create_subscription(
            String,
            '/unilidar/line_distance_info',
            self.line_callback,
            10
        )

        # Timer de sécurité : stop si plus d'observation
        self.create_timer(0.1, self.safety_check)

        self.get_logger().info("[PPO] Nœud démarré — en attente de /unilidar/line_distance_info")

    # ── Callback principal ─────────────────────────────────────────────────
    def line_callback(self, msg: String):
        """
        Reçoit 'distance:angle', prédit l'action PPO, publie /cmd_vel.
        """
        try:
            parts = msg.data.split(':')
            if len(parts) != 2:
                self.get_logger().warn(f"[PPO] Format invalide: '{msg.data}'")
                return

            distance = float(parts[0])
            angle    = float(parts[1])

        except ValueError:
            self.get_logger().warn(f"[PPO] Impossible de parser: '{msg.data}'")
            return

        self.last_obs_time = time.time()

        # ── Ligne perdue ───────────────────────────────────────────────────
        if distance == -1.0:
            self.get_logger().warn("[PPO] Ligne perdue — arrêt moteurs")
            self._publish_stop()
            self._publish_status("LIGNE PERDUE")
            return

        # ── Normalisation (identique à ppo_node.py de la simulation) ──────
        norm_dist  = float(np.clip(
            (distance - self.target_dist) * 5.0, -2.0, 2.0
        ))
        norm_angle = float(np.clip(
            angle / 45.0, -2.0, 2.0
        ))
        obs = np.array([norm_dist, norm_angle], dtype=np.float32)

        # ── Prédiction PPO ─────────────────────────────────────────────────
        action, _ = self.model.predict(obs, deterministic=True)
        action = int(action)

        # ── Commande moteur ────────────────────────────────────────────────
        v, w = self.action_map.get(action, (0.0, 0.0))
        self._publish_cmd(v, w)

        # ── Status ────────────────────────────────────────────────────────
        status = f"OK | d={distance:.3f}m | a={angle:.1f}° | act={action} | v={v} w={w}"
        self._publish_status(status)
        self.get_logger().debug(f"[PPO] {status}")

    # ── Sécurité timeout ───────────────────────────────────────────────────
    def safety_check(self):
        if self.last_obs_time == 0.0:
            return  # Pas encore reçu de donnée — normal au démarrage
        if time.time() - self.last_obs_time > self.obs_timeout:
            self._publish_stop()
            self._publish_status("TIMEOUT — aucune observation")

    # ── Helpers ───────────────────────────────────────────────────────────
    def _publish_cmd(self, linear: float, angular: float):
        twist = Twist()
        twist.linear.x  = linear
        twist.angular.z = angular
        self.cmd_pub.publish(twist)

    def _publish_stop(self):
        self._publish_cmd(0.0, 0.0)

    def _publish_status(self, text: str):
        msg = String()
        msg.data = text
        self.status_pub.publish(msg)


# ══════════════════════════════════════════════════════════════════════════════
def parse_args():
    parser = argparse.ArgumentParser(description='PPO Real Robot Node')
    parser.add_argument(
        '--model',
        type=str,
        default=os.path.expanduser('~/ros2_ws/ppo/model_ppo_final.zip'),
        help='Chemin vers le fichier model_ppo_final.zip'
    )
    # rclpy consomme ses propres args — on sépare
    args, _ = parser.parse_known_args()
    return args


def main():
    args = parse_args()
    rclpy.init()
    node = PPORealNode(model_path=args.model)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        node.get_logger().info("[PPO] Arrêt demandé (Ctrl+C)")
    finally:
        node._publish_stop()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
