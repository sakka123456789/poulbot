#!/bin/bash
source /opt/ros/humble/setup.bash
export PYTHONPATH=/home/msi/.local/lib/python3.10/site-packages:$PYTHONPATH
cd ~/ros2_ws/ppo

echo "═══════════════════════════════════"
echo "  NAVIGATION COMPLETE PPO"
echo "  Rouge -> Transition -> Bleue/Violet"
echo "═══════════════════════════════════"

rotate_to_yaw() {
    local target_yaw=$1
    echo "Rotation vers yaw=$target_yaw..."
    python3 - <<EOF
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
import math
import time

class RotateNode(Node):
    def __init__(self, target_yaw):
        super().__init__('rotate_node')
        self.target_yaw = target_yaw
        self.current_yaw = None
        self.done = False
        self.pub = self.create_publisher(Twist, '/cmd_vel', 10)
        self.sub = self.create_subscription(Odometry, '/odom', self.odom_cb, 10)

    def odom_cb(self, msg):
        z = msg.pose.pose.orientation.z
        w = msg.pose.pose.orientation.w
        self.current_yaw = math.degrees(2 * math.atan2(z, w))

    def rotate(self):
        while self.current_yaw is None:
            rclpy.spin_once(self, timeout_sec=0.1)
        while not self.done:
            rclpy.spin_once(self, timeout_sec=0.05)
            diff = self.target_yaw - self.current_yaw
            if diff > 180: diff -= 360
            if diff < -180: diff += 360
            if abs(diff) < 1.5:
                for _ in range(10):
                    self.pub.publish(Twist())
                    time.sleep(0.05)
                self.done = True
                print(f'Rotation terminee ! Yaw={self.current_yaw:.2f}')
            else:
                cmd = Twist()
                cmd.angular.z = 0.3 if diff > 0 else -0.3
                self.pub.publish(cmd)
                time.sleep(0.05)

rclpy.init()
node = RotateNode($target_yaw)
node.rotate()
node.destroy_node()
rclpy.shutdown()
EOF
}

move_forward() {
    local distance=$1
    local duration=$(python3 -c "print($distance / 0.15)")
    echo "Avancer de ${distance}m..."
    python3 - <<EOF
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
import time

rclpy.init()
node = Node('move_forward')
pub = node.create_publisher(Twist, '/cmd_vel', 10)
cmd = Twist()
cmd.linear.x = 0.15
t_start = time.time()
while time.time() - t_start < $duration:
    pub.publish(cmd)
    time.sleep(0.05)
for _ in range(10):
    pub.publish(Twist())
    time.sleep(0.05)
node.destroy_node()
rclpy.shutdown()
EOF
    echo "Avance de ${distance}m"
}

# ETAPE 1 - Ligne ROUGE
echo ""
echo "ETAPE 1 : Suivi ligne ROUGE (PPO)"
sed -i "s/self\.line_y = .*/self.line_y = 0.43/" sim_line_detection.py
#sed -i "s/self.end_x    = .*/self.end_x    = 9.65/" ppo_node.py
python3 sim_line_detection.py &
SIM_PID=$!
sleep 1
python3 ppo_node.py
kill $SIM_PID 2>/dev/null
wait $SIM_PID 2>/dev/null
echo "Ligne Rouge terminee"
sleep 1

# ETAPE 2 - Avancer 1m
echo ""
move_forward 1.0
sleep 2

# ETAPE 3 - Rotation 90
echo ""
rotate_to_yaw 90
sleep 2

# ETAPE 4 - Avancer 1.0m
echo ""
move_forward 1.0
sleep 2

# ETAPE 5 - Rotation 180
echo ""
rotate_to_yaw 180
sleep 2

# ETAPE 6 - Ligne BLEUE
echo ""
echo "ETAPE 6 : Suivi ligne BLEUE/VIOLET (PPO)"
sed -i "s/self\.line_y = .*/self.line_y = 1.93/" sim_line_detection.py
#sed -i "s/self.end_x    = .*/self.end_x    = 0.3/" ppo_node.py
python3 sim_line_detection.py &
SIM_PID=$!
sleep 1
python3 ppo_node.py
kill $SIM_PID 2>/dev/null
wait $SIM_PID 2>/dev/null
echo "Ligne Bleue terminee !"

echo ""
echo "═══════════════════════════════════"
echo "NAVIGATION COMPLETE"
echo "═══════════════════════════════════"
