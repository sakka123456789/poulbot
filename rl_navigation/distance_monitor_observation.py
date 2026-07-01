cat > ~/ros2_ws/ppo/distance_monitor_node.py << 'EOF'
#!/usr/bin/env python3
"""
distance_monitor_node.py — INFORMATION ONLY
No control, no /cmd_vel, just terminal logs.
"""

import rclpy
from rclpy.node import Node
from std_msgs.msg import String
import time

LOWER_BOUND  = 0.45
UPPER_BOUND  = 0.55
LOG_THROTTLE = 0.5

class DistanceMonitorNode(Node):

    def __init__(self):
        super().__init__('distance_monitor_node')
        self.sub = self.create_subscription(
            String,
            '/unilidar/line_distance_info',
            self.distance_callback,
            10
        )
        self._last_status   = None
        self._last_log_time = 0.0

        self.get_logger().info('='*55)
        self.get_logger().info('  Distance Monitor — INFORMATION ONLY')
        self.get_logger().info(f'  Corridor : [{LOWER_BOUND} m — {UPPER_BOUND} m]')
        self.get_logger().info('  No control on /cmd_vel')
        self.get_logger().info('='*55)

    def distance_callback(self, msg: String):
        distance, angle = self._parse_message(msg.data)
        now = time.time()

        if distance is None:
            return

        if distance == -1.0:
            self._log_once('NO_LINE',
                '[MONITOR] WARNING — line not detected', now)
            return

        if LOWER_BOUND <= distance <= UPPER_BOUND:
            self._log_once(
                'ON_TRACK',
                f'[MONITOR] ✓ ON TRACK     | '
                f'distance = {distance:.3f} m | '
                f'angle = {angle:.2f} deg',
                now
            )

        elif distance < LOWER_BOUND:
            self._log_once(
                'TOO_CLOSE',
                f'[MONITOR] ✗ TOO CLOSE    | '
                f'distance = {distance:.3f} m | '
                f'recover the path (move away from line)',
                now
            )

        else:
            self._log_once(
                'TOO_FAR',
                f'[MONITOR] ✗ TOO FAR      | '
                f'distance = {distance:.3f} m | '
                f'recover the path (move toward line)',
                now
            )

    def _parse_message(self, data: str):
        try:
            parts    = data.replace(' ', '').split(',')
            distance = float(parts[1].split(':')[1])
            angle    = float(parts[2].split(':')[1])
            return distance, angle
        except (IndexError, ValueError):
            return None, None

    def _log_once(self, status_key: str, message: str, now: float):
        if (status_key != self._last_status or
                now - self._last_log_time >= LOG_THROTTLE):
            self.get_logger().info(message)
            self._last_status   = status_key
            self._last_log_time = now

def main(args=None):
    rclpy.init(args=args)
    node = DistanceMonitorNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        node.get_logger().info('[MONITOR] Shutting down')
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()
EOF
