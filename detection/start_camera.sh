#!/bin/bash
echo "=== Démarrage Caméra USB ==="

# Tuer tous les processus existants
sudo fuser -k /dev/video2 2>/dev/null
sudo fuser -k /dev/video0 2>/dev/null
pkill -f v4l2_camera 2>/dev/null
pkill -f rosbridge 2>/dev/null

sleep 1

# Permissions caméra
sudo chmod 666 /dev/video2

# Source ROS2
source /opt/ros/humble/setup.bash

echo "✅ Lancement caméra USB..."
ros2 run v4l2_camera v4l2_camera_node \
  --ros-args -p video_device:=/dev/video2 &

sleep 2

echo "✅ Lancement rosbridge..."
ros2 launch rosbridge_server \
  rosbridge_websocket_launch.xml &

echo "=== Système prêt ==="
echo "IP: $(hostname -I | awk '{print $1}')"
echo "Port: 9090"

wait
