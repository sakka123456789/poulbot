import sys
import numpy as np
import rclpy
from rclpy.node import Node
from std_msgs.msg import String
from nav_msgs.msg import Odometry
from geometry_msgs.msg import Twist
from stable_baselines3 import PPO
import os
import csv
import time
from datetime import datetime

os.environ['PYTHONWARNINGS'] = 'ignore'

def get_zone(distance, angle):
    dist_error = abs(distance - 0.45)
    angle_abs  = abs(angle)
    if dist_error <= 0.03 and angle_abs <= 2.0:
        return "🟢 VERTE   (Favorable)"
    elif dist_error <= 0.08 and angle_abs <= 10.0:
        return "🟠 ORANGÉE (Normale)"
    else:
        return "🔴 ROUGE   (Critique)"


class PPONode(Node):
    def __init__(self):
        super().__init__('ppo_node')

        try:
            self.model = PPO.load(sys.argv[1] if len(sys.argv) > 1 else 'model_ppo_final.zip')
            self.get_logger().info('✅ Modèle PPO chargé — DÉMARRAGE AUTOMATIQUE')
        except Exception as e:
            self.get_logger().error(f'❌ Erreur chargement modèle: {e}')
            return

        self.pub = self.create_publisher(Twist, '/cmd_vel', 10)
        self.sub_odom = self.create_subscription(
            Odometry, '/odom', self.odom_callback, 10)
        self.sub = self.create_subscription(
            String, '/unilidar/line_distance_info', self.callback, 10)

        # Paramètres
        self.v_lin       = 0.15
        self.v_ang       = 0.25
        self.dist_target = 0.45
        self.step        = 0
        self.stopped     = False
        self.robot_x     = 0.0
        self.lost_count  = 0

        # --- Fin de ligne : basée sur la distance PARCOURUE depuis le départ ---
        # La ligne fait 28 m (SDF size 28.0). On enregistre la position au 1er
        # odom, puis on s'arrête après ~28 m. Marche dans les deux sens
        # (ligne rouge en avant ET ligne bleue au retour).
        self.start_x      = None
        self.line_length  = 28.0   # longueur réelle de la ligne (SDF)
        self.end_margin   = 0.5    # on s'arrête 0.5 m avant le bout
        self.lost_max     = 40     # ~40 cycles perdus = vraie perte de ligne

        # Compteurs zones
        self.zone_counts = {"verte": 0, "orangee": 0, "rouge": 0}

        # CSV
        self.filename = f"ppo_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        with open(self.filename, mode='w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['step', 'distance', 'angle', 'action', 'zone'])

        self.get_logger().info(f'📊 Log : {self.filename}')
        self.get_logger().info(f'📏 Ligne {self.line_length} m | arrêt à {self.line_length - self.end_margin} m parcourus')

    def odom_callback(self, msg):
        self.robot_x = msg.pose.pose.position.x
        if self.start_x is None:
            self.start_x = self.robot_x
            self.get_logger().info(f'📍 Départ enregistré : x={self.start_x:.2f}')

    def normalize_obs(self, distance, angle):
        norm_dist  = (distance - self.dist_target) * 5.0
        norm_angle = angle / 45.0
        return np.array([norm_dist, norm_angle], dtype=np.float32)

    def save_to_csv(self, dist, ang, act, zone):
        with open(self.filename, mode='a', newline='') as f:
            writer = csv.writer(f)
            writer.writerow([self.step, dist, ang, act, zone])

    def stop_robot(self, reason="", shutdown=False):
        for _ in range(10):
            self.pub.publish(Twist())
        self.stopped = True
        self.get_logger().warn(f'🛑 STOP: {reason}')

        total = sum(self.zone_counts.values())
        if total > 0:
            self.get_logger().info('━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━')
            self.get_logger().info('  📊 RÉSUMÉ ZONES :')
            self.get_logger().info(f'  🟢 Verte   : {self.zone_counts["verte"]:5d} steps ({100*self.zone_counts["verte"]/total:.1f}%)')
            self.get_logger().info(f'  🟠 Orangée : {self.zone_counts["orangee"]:5d} steps ({100*self.zone_counts["orangee"]/total:.1f}%)')
            self.get_logger().info(f'  🔴 Rouge   : {self.zone_counts["rouge"]:5d} steps ({100*self.zone_counts["rouge"]/total:.1f}%)')
            self.get_logger().info('━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━')

        t = time.time()
        while time.time() - t < 2.0:
            self.pub.publish(Twist())
            time.sleep(0.05)

        # Fin de ligne normale → on rend la main au script (transition / ligne suivante)
        if shutdown and rclpy.ok():
            rclpy.shutdown()

    def parse_lidar(self, msg_data):
        """Format: 'direction: right, distance: 0.429, angle: 0.08'"""
        parts = {}
        for part in msg_data.split(','):
            part = part.strip()
            if ':' in part:
                key, val = part.split(':', 1)
                parts[key.strip()] = val.strip()
        distance = float(parts['distance'])
        angle    = float(parts['angle'])
        return distance, angle

    def callback(self, msg):
        if self.stopped:
            return

        try:
            distance, angle = self.parse_lidar(msg.data)
        except Exception as e:
            self.get_logger().warn(f'Parse error: {e} | data: {msg.data}')
            return

        # --- Fin de ligne : distance parcourue depuis le départ ---
        if self.start_x is not None:
            traveled = abs(self.robot_x - self.start_x)
            if traveled >= (self.line_length - self.end_margin):
                self.stop_robot(f'Fin de ligne (parcouru {traveled:.2f} m)', shutdown=True)
                return

        # --- Ligne perdue : on tolère les trous courts en allant tout droit ---
        if distance == -1.0:
            self.lost_count += 1
            if self.lost_count <= self.lost_max:
                cmd = Twist()
                cmd.linear.x  = self.v_lin
                cmd.angular.z = 0.0
                self.pub.publish(cmd)
                return
            self.stop_robot("Ligne perdue", shutdown=True)
            return

        self.lost_count = 0
        obs    = self.normalize_obs(distance, angle)
        action, _ = self.model.predict(obs, deterministic=True)

        zone = get_zone(distance, angle)
        if "VERTE"   in zone: self.zone_counts["verte"]   += 1
        elif "ORANGÉE" in zone: self.zone_counts["orangee"] += 1
        else:                   self.zone_counts["rouge"]   += 1

        cmd = Twist()
        cmd.linear.x = self.v_lin
        if action == 0:   cmd.angular.z =  0.0
        elif action == 1: cmd.angular.z =  self.v_ang
        else:             cmd.angular.z = -self.v_ang

        self.pub.publish(cmd)
        self.save_to_csv(distance, angle, action, zone)
        self.step += 1

        if self.step % 30 == 0:
            traveled = abs(self.robot_x - self.start_x) if self.start_x is not None else 0.0
            self.get_logger().info(
                f"S:{self.step:4d} | D:{distance:.3f}m | A:{angle:.1f}° | "
                f"X:{traveled:.2f}m | Zone: {zone}"
            )


def main():
    rclpy.init()
    node = PPONode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    except rclpy.executors.ExternalShutdownException:
        pass
    finally:
        try:
            if not node.stopped:
                node.stop_robot("Fin de session")
        except Exception:
            pass
        try:
            node.destroy_node()
        except Exception:
            pass
        try:
            if rclpy.ok():
                rclpy.shutdown()
        except Exception:
            pass


if __name__ == '__main__':
    main()
