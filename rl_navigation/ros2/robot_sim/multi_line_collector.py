import rclpy
from rclpy.node import Node
from sensor_msgs.msg import PointCloud2
from geometry_msgs.msg import Twist
import sensor_msgs_py.point_cloud2 as pc2
import numpy as np
import os
import csv
import sys
import select
import termios
import tty

class MultiLineCollector(Node):
    def __init__(self):
        super().__init__('multi_line_collector')
        self.csv_path = os.path.expanduser("~/line_detection.csv")
        self.init_csv()

        self.target_id = 0
        self.current_steer = 0.0

        # Souscriptions
        self.sub_cloud = self.create_subscription(PointCloud2, '/unilidar/cloud_sim', self.lidar_callback, 10)
        self.sub_cmd = self.create_subscription(Twist, '/cmd_vel', self.cmd_callback, 10)
        
        self.create_timer(0.1, self.keyboard_loop)
        self.get_logger().info("🚀 Collecte en attente de données LiDAR...")

    def init_csv(self):
        with open(self.csv_path, mode='w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(["timestamp", "dist_red", "dist_blue", "dist_yellow", "target_id", "steer_angle"])

    def cmd_callback(self, msg):
        self.current_steer = msg.angular.z

    def keyboard_loop(self):
        if select.select([sys.stdin], [], [], 0)[0]:
            key = sys.stdin.read(1)
            if key in ['0', '1', '2']:
                self.target_id = int(key)
                self.get_logger().info(f"🎯 CIBLE CHANGÉE : {self.target_id}")

    def lidar_callback(self, msg):
        # 1. Lire TOUS les points (sans filtrage au début)
        pts = np.array([list(p)[:3] for p in pc2.read_points(msg, field_names=('x', 'y', 'z'), skip_nans=True)], dtype=np.float32)
        
        if len(pts) == 0:
            return

        # 2. Segmentation large (Y) pour trouver tes lignes
        # On ne filtre plus la hauteur (Z) pour le moment pour voir si ça capte
        mask_r = (pts[:, 1] > -0.5) & (pts[:, 1] < 1.0)
        mask_b = (pts[:, 1] > 1.2)  & (pts[:, 1] < 2.5)
        mask_y = (pts[:, 1] > 2.8)  & (pts[:, 1] < 4.5)

        dr = self.get_dist(pts[mask_r])
        db = self.get_dist(pts[mask_b])
        dy = self.get_dist(pts[mask_y])

        # 3. Forcer l'écriture si au moins une ligne est vue
        if dr > -1 or db > -1 or dy > -1:
            self.save_data(dr, db, dy)
            # Petit print pour confirmer que ça travaille
            print(f"Données reçues - R:{dr:.2f} B:{db:.2f} Y:{dy:.2f}")
        else:
            print("⚠️ LiDAR connecté mais aucune ligne détectée. Rapprochez le robot des lignes !")

    def get_dist(self, segment):
        if len(segment) < 5: return -1.0 # On baisse le seuil à 5 points
        return float(np.mean(np.abs(segment[:, 1]))) # Distance moyenne latérale

    def save_data(self, dr, db, dy):
        with open(self.csv_path, mode='a', newline='') as f:
            csv.writer(f).writerow([
                self.get_clock().now().to_msg().sec,
                round(dr,3), round(db,3), round(dy,3),
                self.target_id, round(self.current_steer,4)
            ])

def main():
    old_settings = termios.tcgetattr(sys.stdin)
    tty.setcbreak(sys.stdin.fileno())
    rclpy.init()
    node = MultiLineCollector()
    try:
        rclpy.spin(node)
    except Exception as e:
        print(e)
    finally:
        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old_settings)
        rclpy.shutdown()

if __name__ == '__main__':
    main()
