import rclpy
from rclpy.node import Node
from std_msgs.msg import Float64MultiArray
import csv
import os


class CsvRecorder(Node):

    def __init__(self):
        super().__init__('csv_recorder_node')

        # ================= CHEMIN CSV SUR TON PC =================
        # Modifie ce chemin selon où tu veux sauvegarder le fichier
        self.csv_filename = os.path.expanduser("~/ros2_ws/line_distance.csv")

        # Crée le dossier si nécessaire
        os.makedirs(os.path.dirname(self.csv_filename), exist_ok=True)

        self.csv_file = open(self.csv_filename, mode='w', newline='')
        self.csv_writer = csv.writer(self.csv_file)

        # En-tête CSV
        self.csv_writer.writerow([
            "time_sec",
            "distance_robot_m",
            "distance_lidar_m"
        ])

        self.get_logger().info(f"CSV enregistré dans : {self.csv_filename}")

        # ================= SUBSCRIBER =================
        self.sub = self.create_subscription(
            Float64MultiArray,
            '/line_distance',
            self.listener_callback,
            10
        )
        self.get_logger().info("En attente de données sur /line_distance ...")


    # ==============================================================
    def listener_callback(self, msg):
        if len(msg.data) != 3:
            self.get_logger().warn("Message reçu malformé, ignoré.")
            return

        timestamp, distance_robot, distance_lidar = msg.data

        self.csv_writer.writerow([
            round(timestamp, 3),
            round(distance_robot, 4),
            round(distance_lidar, 4)
        ])
        self.csv_file.flush()

        self.get_logger().info(
            f"[RECU] Robot={distance_robot:.3f}m | Lidar={distance_lidar:.3f}m"
        )


    # ==============================================================
    def destroy_node(self):
        self.csv_file.close()
        self.get_logger().info(f"CSV sauvegardé : {self.csv_filename}")
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = CsvRecorder()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
