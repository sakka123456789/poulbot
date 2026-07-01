#!/usr/bin/env python3
"""
PPO Odometry Simulator — reproduces exact PPO navigation trajectory.
Replaces random zigzag odom_simulator.py with realistic line-following.

Trajectory: Rouge (Y=0.00) → Bleue (Y=1.50) → Jaune (Y=3.00), repeat.
Publishes /odom  (nav_msgs/Odometry)  at 10 Hz
         /ppo_state (std_msgs/String)  at 10 Hz
"""
import math
import rclpy
from rclpy.node import Node
from nav_msgs.msg import Odometry
from std_msgs.msg import String

# ── Line definitions (robot_y = actual odom Y the robot drives on) ────────────
LINES = [
    {'name': 'Rouge', 'robot_y': 0.00, 'dir': +1},
    {'name': 'Bleue', 'robot_y': 1.50, 'dir': -1},
    {'name': 'Jaune', 'robot_y': 3.00, 'dir': +1},
]

# ── Speed constants (mirror multi_line_ppo.py) ────────────────────────────────
V_LIN      = 0.2    # m/s — forward on a line
V_TURN     = 0.25   # rad/s — turning in place
V_GOTO     = 0.2    # m/s — lateral move to next line
END_X_POS  = 9.5    # m — end of line when going right
END_X_NEG  = 0.3    # m — end of line when going left
TURN_ANGLE = 85.0   # degrees to rotate before going to next line
GOTO_TOL   = 0.04   # m — close-enough for Y target
ALIGN_TOL  = 8.0    # degrees — close-enough heading
DT         = 0.1    # s — 10 Hz

# ── State names ───────────────────────────────────────────────────────────────
STATE_FOLLOW = 'FOLLOW'
STATE_TURN   = 'TURN'
STATE_GOTO   = 'GOTO'
STATE_ALIGN  = 'ALIGN'
STATE_STOP   = 'STOP'


class OdomPPOSimulator(Node):
    def __init__(self):
        super().__init__('odom_ppo_simulator')

        self.pub_odom  = self.create_publisher(Odometry, '/odom',      10)
        self.pub_state = self.create_publisher(String,   '/ppo_state', 10)
        self.timer     = self.create_timer(DT, self.update)

        # Robot pose
        self.x     = 0.0
        self.y     = LINES[0]['robot_y']
        self.theta = 0.0          # radians, 0 = east (+X)

        # State machine
        self.state    = STATE_FOLLOW
        self.line_idx = 0
        self.step     = 0
        self.yaw_ref  = 0.0      # heading when state transition began
        self.dist     = 0.0      # total distance traveled
        self._px      = self.x
        self._py      = self.y

        # Reset lock — prevent double reset when timer fires
        self._resetting = False

        self.get_logger().info('🤖 PPO Odom Simulator started')
        self.get_logger().info('   Route: Rouge → Bleue → Jaune → repeat')

    # ── Main update tick ──────────────────────────────────────────────────────
    def update(self):
        if self._resetting:
            return

        line = LINES[self.line_idx]
        direction = line['dir']
        vx = vy = vtheta = 0.0

        # ── FOLLOW ────────────────────────────────────────────────────────────
        if self.state == STATE_FOLLOW:
            end_x = END_X_POS if direction == +1 else END_X_NEG
            reached = (direction == +1 and self.x >= end_x) or \
                      (direction == -1 and self.x <= end_x)

            if reached:
                if self.line_idx >= len(LINES) - 1:
                    # Last line done → stop, then restart
                    self.state = STATE_STOP
                    self.get_logger().info('🏁 Mission complete — restarting in 2 s')
                    self._resetting = True
                    self.create_timer(2.0, self._reset_mission)
                    return
                self.yaw_ref = self.theta
                self.state = STATE_TURN
                self.get_logger().info(
                    f'↪️  Turning towards {LINES[self.line_idx + 1]["name"]}')
            else:
                vx = V_LIN * math.cos(self.theta)
                vy = V_LIN * math.sin(self.theta)
                self.step += 1

        # ── TURN ──────────────────────────────────────────────────────────────
        elif self.state == STATE_TURN:
            turned = self.theta - self.yaw_ref
            # Normalise to (−π, π]
            while turned > math.pi:  turned -= 2 * math.pi
            while turned < -math.pi: turned += 2 * math.pi

            if abs(math.degrees(turned)) >= TURN_ANGLE:
                self.state = STATE_GOTO
                self.get_logger().info(
                    f'➡️  Going to Y={LINES[self.line_idx + 1]["robot_y"]:.2f} m')
            else:
                # Always turn in the +θ (counter-clockwise) direction
                vtheta = V_TURN

        # ── GOTO ──────────────────────────────────────────────────────────────
        elif self.state == STATE_GOTO:
            target_y = LINES[self.line_idx + 1]['robot_y']
            if abs(self.y - target_y) <= GOTO_TOL:
                self.y = target_y          # snap to avoid float drift
                self.yaw_ref = self.theta
                self.state = STATE_ALIGN
            else:
                sign = 1.0 if target_y > self.y else -1.0
                # Move sideways: small X drift is acceptable during transition
                vy = sign * V_GOTO

        # ── ALIGN ─────────────────────────────────────────────────────────────
        elif self.state == STATE_ALIGN:
            next_dir = LINES[self.line_idx + 1]['dir']
            target_theta = 0.0 if next_dir == +1 else math.pi

            diff = target_theta - self.theta
            while diff > math.pi:  diff -= 2 * math.pi
            while diff < -math.pi: diff += 2 * math.pi

            if abs(math.degrees(diff)) <= ALIGN_TOL:
                self.theta = target_theta   # snap heading
                self.line_idx += 1
                self.step = 0
                self.state = STATE_FOLLOW
                self.get_logger().info(
                    f'🚀 Following {LINES[self.line_idx]["name"]}')
            else:
                sign = 1.0 if diff > 0 else -1.0
                vtheta = sign * V_TURN

        # ── STOP ──────────────────────────────────────────────────────────────
        elif self.state == STATE_STOP:
            pass   # waiting for reset timer

        # ── Integrate ─────────────────────────────────────────────────────────
        self.x     += vx     * DT
        self.y     += vy     * DT
        self.theta += vtheta * DT

        # Normalise theta
        while self.theta > math.pi:  self.theta -= 2 * math.pi
        while self.theta < -math.pi: self.theta += 2 * math.pi

        # Accumulate distance
        dx = self.x - self._px
        dy = self.y - self._py
        self.dist += math.sqrt(dx * dx + dy * dy)
        self._px, self._py = self.x, self.y

        self._publish_odom()
        self._publish_state()

    # ── Publish /odom ─────────────────────────────────────────────────────────
    def _publish_odom(self):
        msg = Odometry()
        msg.header.stamp    = self.get_clock().now().to_msg()
        msg.header.frame_id = 'odom'
        msg.child_frame_id  = 'base_link'

        msg.pose.pose.position.x = self.x
        msg.pose.pose.position.y = self.y
        msg.pose.pose.position.z = 0.0

        msg.pose.pose.orientation.x = 0.0
        msg.pose.pose.orientation.y = 0.0
        msg.pose.pose.orientation.z = math.sin(self.theta / 2.0)
        msg.pose.pose.orientation.w = math.cos(self.theta / 2.0)

        msg.twist.twist.linear.x  = V_LIN if self.state == STATE_FOLLOW else 0.0
        msg.twist.twist.angular.z = 0.0

        self.pub_odom.publish(msg)

    # ── Publish /ppo_state ────────────────────────────────────────────────────
    def _publish_state(self):
        line_name = LINES[self.line_idx]['name'] \
            if self.line_idx < len(LINES) else 'Done'
        msg = String()
        msg.data = (
            f"{self.state}|{line_name}|"
            f"x={self.x:.2f}|y={self.y:.3f}|"
            f"theta={math.degrees(self.theta):.1f}|"
            f"step={self.step}|"
            f"dist={self.dist:.2f}"
        )
        self.pub_state.publish(msg)

    # ── Mission reset ─────────────────────────────────────────────────────────
    def _reset_mission(self):
        self.x     = 0.0
        self.y     = LINES[0]['robot_y']
        self.theta = 0.0
        self.state    = STATE_FOLLOW
        self.line_idx = 0
        self.step     = 0
        self.dist     = 0.0
        self._px      = self.x
        self._py      = self.y
        self._resetting = False
        self.get_logger().info('🔄 Mission reset — Rouge → Bleue → Jaune')


def main(args=None):
    rclpy.init(args=args)
    node = OdomPPOSimulator()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        node.get_logger().info('⏹️  Stopped')
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
