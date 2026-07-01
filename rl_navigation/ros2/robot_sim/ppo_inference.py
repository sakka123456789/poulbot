"""
PPO Inference Node
===================
Reçoit distance/angle depuis line_detection
Prédit l'action PPO
Publie cmd_vel vers Gazebo

Topic in  : /unilidar/line_distance_info (String)
Topic out : /cmd_vel (Twist)
"""

import rclpy
from rclpy.node import Node
from std_msgs.msg import String
from geometry_msgs.msg import Twist
import numpy as np
import sys
import os


class PPOInferenceNode(Node):

    def __init__(self):
        super().__init__('ppo_inference_node')

        # ══════════════════════════════════════
        # PARAMÈTRES
        # ══════════════════════════════════════
        self.declare_parameter('model_path',
            os.path.expanduser('~/ros2_ws/ppo/model_ppo_final.zip'))

        model_path = self.get_parameter('model_path').value

        # ══════════════════════════════════════
        # VITESSES ROBOT
        # ══════════════════════════════════════
        self.v_lin      = 0.3   # m/s — vitesse linéaire
        self.v_ang_corr = 0.4   # rad/s — correction angulaire

        # ══════════════════════════════════════
        # CHARGER MODÈLE PPO
        # ══════════════════════════════════════
        try:
            from stable_baselines3 import PPO
            self.model = PPO.load(model_path)
            self.get_logger().info(f'✅ Modèle PPO chargé : {model_path}')
            self.model_loaded = True
        except Exception as e:
            self.get_logger().error(f'❌ Erreur chargement modèle : {e}')
            self.model_loaded = False

        # ══════════════════════════════════════
        # SUBSCRIBERS / PUBLISHERS
        # ══════════════════════════════════════
        self.sub = self.create_subscription(
            String,
            '/unilidar/line_distance_info',
            self.lidar_callback,
            10
        )

        self.pub = self.create_publisher(
            Twist,
            '/cmd_vel',
            10
        )

        # ══════════════════════════════════════
        # ÉTAT
        # ══════════════════════════════════════
        self.last_distance = -1.0
        self.last_angle    = 0.0
        self.step_count    = 0

        self.get_logger().info('══════════════════════════════════')
        self.get_logger().info('  PPO INFERENCE NODE — DÉMARRÉ')
        self.get_logger().info(f'  v_lin={self.v_lin} | v_ang={self.v_ang_corr}')
        self.get_logger().info('══════════════════════════════════')

    # ──────────────────────────────────────────
    def parse_lidar_msg(self, msg):
        """Parse : 'direction: right, distance: 0.435, angle: 3.20'"""
        try:
            parts    = msg.data.split(',')
            distance = float(parts[1].split(':')[1].strip())
            angle    = float(parts[2].split(':')[1].strip())
            return distance, angle
        except Exception as e:
            self.get_logger().warn(f'Parse error : {e}')
            return -1.0, 0.0

    # ──────────────────────────────────────────
    def lidar_callback(self, msg):
        distance, angle = self.parse_lidar_msg(msg)

        self.last_distance = distance
        self.last_angle    = angle

        # Ligne perdue → arrêt
        if distance == -1.0:
            self.publish_cmd(0.0, 0.0)
            return

        # Prédire action PPO
        if self.model_loaded:
            obs    = np.array([distance, angle], dtype=np.float32)
            action, _ = self.model.predict(obs, deterministic=True)
            action = int(action)
        else:
            # Fallback règles simples si modèle absent
            action = self.rule_based_action(distance, angle)

        # Exécuter action
        v_lin, v_ang = self.action_to_cmd(action)
        self.publish_cmd(v_lin, v_ang)

        self.step_count += 1
        if self.step_count % 20 == 0:
            self.get_logger().info(
                f'Step={self.step_count:4d} | '
                f'dist={distance:.3f}m | '
                f'angle={angle:.2f}° | '
                f'action={action} | '
                f'v_lin={v_lin:.2f} v_ang={v_ang:.2f}'
            )

    # ──────────────────────────────────────────
    def action_to_cmd(self, action):
        """Convertit action discrète → (v_lin, v_ang)"""
        if action == 0:    # Avant
            return -self.v_lin, 0.0

        elif action == 1:  # Avant-Gauche (trop proche / angle+)
            return -self.v_lin, -self.v_ang_corr

        else:              # Avant-Droite (trop loin / angle-)
            return -self.v_lin, +self.v_ang_corr

    # ──────────────────────────────────────────
    def rule_based_action(self, distance, angle):
        """Fallback si modèle PPO absent"""
        if distance < 0.32:
            return 1
        if distance > 0.52:
            return 2
        if angle > 10.0:
            return 1
        if angle < -10.0:
            return 2
        return 0

    # ──────────────────────────────────────────
    def publish_cmd(self, v_lin, v_ang):
        msg         = Twist()
        msg.linear.x  = float(v_lin)
        msg.angular.z = float(v_ang)
        self.pub.publish(msg)


# ══════════════════════════════════════════════
def main(args=None):
    rclpy.init(args=args)
    node = PPOInferenceNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        node.get_logger().info('⛔ Arrêt PPO inference node')
        node.publish_cmd(0.0, 0.0)
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
