import numpy as np
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from std_msgs.msg import String, Float64
from stable_baselines3 import PPO
import math

LINES = [
    {'name': 'Rouge', 'y': 0.43,  'robot_y': 0.00, 'dir': +1},
    {'name': 'Bleue', 'y': 1.93,  'robot_y': 1.50, 'dir': -1},
    {'name': 'Jaune', 'y': 3.43,  'robot_y': 3.00, 'dir': +1},
]

V_LIN      = 0.2
V_ANG      = 0.15
V_TURN     = 0.25
V_GOTO     = 0.2
DIST_MIN   = 0.35
DIST_MAX   = 0.55
END_X_POS  = 9.5
END_X_NEG  = 0.3
TURN_ANGLE = 85.0
GOTO_TOL   = 0.05

STATE_FOLLOW = 'FOLLOW'
STATE_TURN   = 'TURN'
STATE_GOTO   = 'GOTO'
STATE_ALIGN  = 'ALIGN'
STATE_REPOSE = 'REPOSE'
STATE_STOP   = 'STOP'


class MultiLinePPO(Node):

    def __init__(self):
        super().__init__('multi_line_ppo')
        self.model = PPO.load('model_ppo_final.zip')

        # Publishers
        self.pub_cmd = self.create_publisher(
            Twist, '/cmd_vel', 10)
        self.pub_target = self.create_publisher(
            Float64, '/sim/target_line_y', 10)

        # Subscribers
        self.sub_lidar = self.create_subscription(
            String, '/unilidar/line_distance_info',
            self.lidar_callback, 10)
        self.sub_odom = self.create_subscription(
            Odometry, '/odom',
            self.odom_callback, 10)

        self.timer = self.create_timer(0.1, self.main_loop)

        self.robot_x   = 0.0
        self.robot_y   = 0.0
        self.robot_yaw = 0.0
        self.distance  = 0.43
        self.angle     = 0.0

        self.state    = STATE_FOLLOW
        self.line_idx = 0
        self.step     = 0
        self.yaw_ref  = None

        self.get_logger().info('✅ PPO Multi-Ligne')
        self.get_logger().info(
            f'🚀 Départ — {LINES[0]["name"]}')

    def lidar_callback(self, msg):
        try:
            parts         = msg.data.split(',')
            self.distance = float(parts[1].split(':')[1].strip())
            self.angle    = float(parts[2].split(':')[1].strip())
        except:
            pass

    def odom_callback(self, msg):
        self.robot_x = msg.pose.pose.position.x
        self.robot_y = msg.pose.pose.position.y
        q = msg.pose.pose.orientation
        siny = 2.0*(q.w*q.z + q.x*q.y)
        cosy = 1.0 - 2.0*(q.y*q.y + q.z*q.z)
        self.robot_yaw = math.degrees(
            math.atan2(siny, cosy))

    def stop(self):
        self.pub_cmd.publish(Twist())

    def send_cmd(self, v_lin, v_ang):
        msg = Twist()
        msg.linear.x  = float(v_lin)
        msg.angular.z = float(v_ang)
        self.pub_cmd.publish(msg)

    def set_target_line(self, line_y):
        msg = Float64()
        msg.data = float(line_y)
        self.pub_target.publish(msg)
        self.get_logger().info(
            f'🎯 Sim cible → Y={line_y}m')

    def main_loop(self):
        line      = LINES[self.line_idx]
        direction = line['dir']

        # ══════════════════
        # FOLLOW
        # ══════════════════
        if self.state == STATE_FOLLOW:

            end_x   = END_X_POS if direction == +1 \
                      else END_X_NEG
            reached = (direction == +1 and
                       self.robot_x >= end_x) or \
                      (direction == -1 and
                       self.robot_x <= end_x)

            if reached:
                self.stop()
                self.get_logger().info(
                    f'✅ {line["name"]} OK | '
                    f'x={self.robot_x:.2f}m')

                if self.line_idx >= len(LINES)-1:
                    self.state = STATE_STOP
                    self.get_logger().info('🏁 FIN!')
                    return

                self.yaw_ref = self.robot_yaw
                self.state   = STATE_TURN
                self.get_logger().info(
                    f'↪️  Tourne → '
                    f'{LINES[self.line_idx+1]["name"]}')
                return

            # PPO depuis sim_line_detection
            distance = self.distance
            angle    = self.angle

            obs = np.array([distance, angle],
                           dtype=np.float32)
            action, _ = self.model.predict(
                obs, deterministic=True)

            if distance < DIST_MIN:
                action = 1
            elif distance > DIST_MAX:
                action = 2

            # Exactement comme ppo_node.py qui marchait
            v = V_LIN
            if action == 0:
                self.send_cmd(v,  0.0)
            elif action == 1:
                self.send_cmd(v, -V_ANG)
            else:
                self.send_cmd(v, +V_ANG)

            self.step += 1
            if self.step % 50 == 0:
                z = '✅' if DIST_MIN <= distance \
                    <= DIST_MAX else '⚠️'
                self.get_logger().info(
                    f'[{line["name"]}] '
                    f'Step={self.step:4d} | '
                    f'x={self.robot_x:.2f}m | '
                    f'y={self.robot_y:.3f}m | dist={distance:.3f}m {z} | '
                    f'angle={angle:.2f}°')

        # ══════════════════
        # TURN
        # ══════════════════
        elif self.state == STATE_TURN:
            diff = self.robot_yaw - self.yaw_ref
            while diff >  180: diff -= 360
            while diff < -180: diff += 360

            if abs(diff) >= TURN_ANGLE:
                self.stop()
                self.state = STATE_GOTO
                ny = LINES[self.line_idx+1]['robot_y']
                self.get_logger().info(
                    f'➡️  Avance vers robot_Y={ny}m')
            else:
                self.send_cmd(0.0, V_TURN)

        # ══════════════════
        # GOTO
        # ══════════════════
        elif self.state == STATE_GOTO:
            target_y = LINES[self.line_idx+1]['robot_y']
            dist_to  = abs(self.robot_y - target_y)

            if dist_to <= GOTO_TOL:
                self.stop()
                self.yaw_ref = self.robot_yaw
                self.state   = STATE_ALIGN
                self.get_logger().info(
                    f'🎯 robot_y={self.robot_y:.3f}m')
            else:
                self.send_cmd(V_GOTO, 0.0)

        # ══════════════════
        # ALIGN
        # ══════════════════
        elif self.state == STATE_ALIGN:
            next_dir   = LINES[self.line_idx+1]['dir']
            target_yaw = 0.0 if next_dir == +1 else 180.0

            diff = target_yaw - self.robot_yaw
            while diff >  180: diff -= 360
            while diff < -180: diff += 360

            if abs(diff) <= 8.0:
                self.stop()
                self.line_idx += 1
                self.step      = 0

                # Changer ligne cible dans sim_line_detection
                self.set_target_line(
                    LINES[self.line_idx]['y'])

                next_dir = LINES[self.line_idx]['dir']
                if next_dir == -1:
                    self.state = STATE_REPOSE
                    self.get_logger().info(
                        f'⬅️  Reposition x→{END_X_POS}m')
                else:
                    self.state = STATE_FOLLOW
                    self.get_logger().info(
                        f'🚀 Départ — '
                        f'{LINES[self.line_idx]["name"]}')
            else:
                sign = 1.0 if diff > 0 else -1.0
                self.send_cmd(0.0, sign * V_TURN)

        # ══════════════════
        # REPOSE
        # ══════════════════
        elif self.state == STATE_REPOSE:
            if self.robot_x >= END_X_POS:
                self.stop()
                self.state = STATE_FOLLOW
                self.get_logger().info(
                    f'🚀 Départ — '
                    f'{LINES[self.line_idx]["name"]} '
                    f'x={self.robot_x:.2f}m')
            else:
                self.send_cmd(-V_GOTO, 0.0)

        # ══════════════════
        # STOP
        # ══════════════════
        elif self.state == STATE_STOP:
            self.stop()


def main():
    rclpy.init()
    node = MultiLinePPO()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        node.stop()
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
