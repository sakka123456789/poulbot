import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
import math
import sys

class GotoLine(Node):

    def __init__(self, moves):
        super().__init__('goto_line')
        self.moves = moves
        self.current_move = 0
        self.robot_x   = 0.0
        self.robot_y   = 0.0
        self.robot_yaw = 0.0
        self.start_x   = None
        self.start_y   = None
        self.start_yaw = None
        self.pub = self.create_publisher(Twist, '/cmd_vel', 10)
        self.sub = self.create_subscription(
            Odometry, '/odom', self.odom_callback, 10)
        self.timer = self.create_timer(0.1, self.run)
        self.done = False
        self.get_logger().info('🚀 Repositionnement démarré')

    def odom_callback(self, msg):
        self.robot_x = msg.pose.pose.position.x
        self.robot_y = msg.pose.pose.position.y
        q = msg.pose.pose.orientation
        siny = 2.0*(q.w*q.z + q.x*q.y)
        cosy = 1.0 - 2.0*(q.y*q.y + q.z*q.z)
        self.robot_yaw = math.degrees(math.atan2(siny, cosy))

    def stop(self):
        self.pub.publish(Twist())

    def send(self, v, w):
        msg = Twist()
        msg.linear.x  = float(v)
        msg.angular.z = float(w)
        self.pub.publish(msg)

    def angle_diff(self, target, current):
        d = target - current
        while d >  180: d -= 360
        while d < -180: d += 360
        return d

    def run(self):
        if self.done:
            self.stop()
            return

        if self.current_move >= len(self.moves):
            self.stop()
            self.done = True
            self.get_logger().info('✅ Repositionnement terminé')
            return

        move = self.moves[self.current_move]
        action = move['action']

        # Initialiser position de départ
        if self.start_x is None:
            self.start_x   = self.robot_x
            self.start_y   = self.robot_y
            self.start_yaw = self.robot_yaw
            self.get_logger().info(
                f'→ Move {self.current_move+1}: {action} '
                f'dist={move.get("dist",0)}m '
                f'angle={move.get("angle",0)}°')

        if action == 'forward':
            dist = move['dist']
            traveled = math.sqrt(
                (self.robot_x - self.start_x)**2 +
                (self.robot_y - self.start_y)**2)
            if traveled >= dist:
                self.stop()
                self.start_x = None
                self.current_move += 1
            else:
                self.send(0.3, 0.0)

        elif action == 'backward':
            dist = move['dist']
            traveled = math.sqrt(
                (self.robot_x - self.start_x)**2 +
                (self.robot_y - self.start_y)**2)
            if traveled >= dist:
                self.stop()
                self.start_x = None
                self.current_move += 1
            else:
                self.send(-0.3, 0.0)

        elif action == 'turn':
            target_angle = self.start_yaw + move['angle']
            diff = self.angle_diff(target_angle, self.robot_yaw)
            if abs(diff) <= 3.0:
                self.stop()
                self.start_x = None
                self.current_move += 1
            else:
                sign = 1.0 if diff > 0 else -1.0
                self.send(0.0, sign * 0.4)

def main():
    rclpy.init()

    # Mouvements selon argument
    mode = sys.argv[1] if len(sys.argv) > 1 else 'rouge_to_bleue'

    if mode == 'rouge_to_bleue':
        moves = [
            {'action': 'forward', 'dist': 1.0},   # avance 1m
            {'action': 'turn',    'angle': 90.0},  # tourne 90° vers +Y
            {'action': 'forward', 'dist': 1.5},    # avance 1.5m vers Bleue
            {'action': 'turn',    'angle': -90.0}, # tourne face -X
        ]
    elif mode == 'bleue_to_jaune':
        moves = [
            {'action': 'backward', 'dist': 1.0},  # recule 1m
            {'action': 'turn',     'angle': 90.0}, # tourne 90° vers +Y
            {'action': 'forward',  'dist': 1.5},   # avance 1.5m vers Jaune
            {'action': 'turn',     'angle': 90.0}, # tourne face +X
        ]

    node = GotoLine(moves)
    try:
        while rclpy.ok() and not node.done:
            rclpy.spin_once(node, timeout_sec=0.1)
    except KeyboardInterrupt:
        node.stop()
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()
