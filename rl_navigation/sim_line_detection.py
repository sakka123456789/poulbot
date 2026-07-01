import rclpy
from rclpy.node import Node
from nav_msgs.msg import Odometry
from std_msgs.msg import String, Float64
import numpy as np

class SimLineDetection(Node):
    def __init__(self):
        super().__init__('sim_line_detection')
        self.line_y = 0.43

        self.sub_odom = self.create_subscription(
            Odometry, '/odom',
            self.odom_callback, 10)
        self.sub_target = self.create_subscription(
            Float64, '/sim/target_line_y',
            self.target_callback, 10)
        self.pub = self.create_publisher(
            String, '/unilidar/line_distance_info', 10)

        self.get_logger().info('✅ Sim line_detection démarré')
        self.get_logger().info(f'   Ligne cible : Y={self.line_y}m')

    def target_callback(self, msg):
        self.line_y = 0.43
        self.get_logger().info(
            f'🔄 Nouvelle ligne : Y={self.line_y}m')

    def odom_callback(self, msg):
        robot_x = msg.pose.pose.position.x
        robot_y = msg.pose.pose.position.y

        q    = msg.pose.pose.orientation
        siny = 2.0*(q.w*q.z + q.x*q.y)
        cosy = 1.0 - 2.0*(q.y*q.y + q.z*q.z)
        yaw  = np.degrees(np.arctan2(siny, cosy))

        robot_y_abs = robot_y + 0.86
        distance = abs(self.line_y - robot_y_abs)

        if abs(yaw) <= 90:
            angle = -yaw
        else:
            angle = -(yaw-180) if yaw > 0 else -(yaw+180)

        distance += np.random.normal(0, 0.003)
        angle    += np.random.normal(0, 0.2)
        distance  = max(0.10, min(1.50, distance))
        angle     = max(-89.0, min(89.0, angle))

        out = String()
        out.data = (
            f"direction: right, "
            f"distance: {distance:.3f}, "
            f"angle: {angle:.2f}"
        )
        self.pub.publish(out)

        if not hasattr(self, '_count'):
            self._count = 0
        self._count += 1
        if self._count % 30 == 0:
            self.get_logger().info(
                f'robot=({robot_x:.2f},{robot_y:.2f}) '
                f'yaw={yaw:.1f}° | '
                f'dist={distance:.3f}m | '
                f'angle={angle:.2f}°'
            )

def main():
    rclpy.init()
    node = SimLineDetection()
    rclpy.spin(node)

if __name__ == '__main__':
    main()
