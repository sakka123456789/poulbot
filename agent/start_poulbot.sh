#!/bin/bash

echo "🚀 Démarrage PoulBot Monitor..."
echo "========================================"

# Variables Gmail
export POULBOT_EMAIL="mohamedaminesakka28@gmail.com"
export POULBOT_EMAIL_PASSWORD="jusb axvo uleo wtea"
export VET_EMAIL="veterinaire@example.com"
export MANAGER_EMAIL="responsable@example.com"

# Source ROS2
source /opt/ros/humble/setup.bash
source ~/ros2_ws/install/setup.bash

# Terminal 1 — Rosbridge WebSocket
echo "📡 Lancement Rosbridge..."
ros2 launch rosbridge_server rosbridge_websocket_launch.xml &>/tmp/rosbridge.log &
sleep 3

# Terminal 2 — Caméra v4l2
echo "📷 Lancement Caméra..."
pkill -f v4l2_camera_node 2>/dev/null
fuser -k /dev/video0 /dev/video2 2>/dev/null
sleep 1
ros2 run v4l2_camera v4l2_camera_node --ros-args \
  -p video_device:=/dev/v4l/by-id/usb-SN0002_1080P_Web_Camera_SN0002-video-index0 \
  -p image_size:='[640,480]' &>/tmp/camera.log &
sleep 2

# Terminal 3 — YOLO Node
echo "🤖 Lancement YOLO Node..."
ros2 run poulbot_ai yolo_node &>/tmp/yolo.log &
sleep 2

# Terminal 4 — Simulation PPO réelle
echo "📍 Lancement Simulation PPO..."
pkill -f odom_simulator.py 2>/dev/null
pkill -f odom_ppo_simulator.py 2>/dev/null
sleep 1
cd ~/ros2_ws/ppo
python3 sim_line_detection.py &>/tmp/sim_line.log &
sleep 2
python3 multi_line_ppo.py &>/tmp/ppo.log &
sleep 2
cd ~

# Terminal 5 — API Flask
echo "🌐 Lancement API Flask..."
POULBOT_EMAIL="mohamedaminesakka28@gmail.com" \
POULBOT_EMAIL_PASSWORD="jusb axvo uleo wtea" \
VET_EMAIL="veterinaire@example.com" \
MANAGER_EMAIL="responsable@example.com" \
python3 ~/api_complete.py &>/tmp/api.log &
sleep 5

# Vérifier que l'API est bien lancée
echo ""
echo "🔍 Vérification API..."
curl -s http://localhost:5000/health | python3 -m json.tool
echo ""

# Terminal 6 — Flutter App
echo "📱 Lancement Flutter App..."
cd ~/poulerie_app
flutter run -d linux

