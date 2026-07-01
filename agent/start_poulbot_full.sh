#!/bin/bash

GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo -e "${BLUE}════════════════════════════════════════════════${NC}"
echo -e "${BLUE}  🐔 PoulBot - Démarrage COMPLET (ROS2 + API + Flutter)${NC}"
echo -e "${BLUE}════════════════════════════════════════════════${NC}"

mkdir -p ~/poulbot_logs

# 1. rosbridge
echo -e "${YELLOW}─── 1. Démarrage rosbridge_websocket ───${NC}"
if ! pgrep -f "rosbridge_websocket" > /dev/null; then
    nohup ros2 launch rosbridge_server rosbridge_websocket_launch.xml \
        > ~/poulbot_logs/rosbridge.log 2>&1 &
    echo -e "${GREEN}✅ rosbridge lancé${NC}"
    sleep 3
else
    echo -e "${GREEN}✅ rosbridge déjà actif${NC}"
fi

# 2. caméra ROS2
echo -e "${YELLOW}─── 2. Démarrage caméra v4l2 ───${NC}"
if ! pgrep -f "v4l2_camera_node" > /dev/null; then
    nohup ros2 run v4l2_camera v4l2_camera_node --ros-args \
        -p video_device:=/dev/video2 \
        -p image_size:='[640,480]' \
        > ~/poulbot_logs/camera.log 2>&1 &
    echo -e "${GREEN}✅ Caméra ROS2 lancée${NC}"
    sleep 3
else
    echo -e "${GREEN}✅ Caméra déjà active${NC}"
fi

# 3. API Python
echo -e "${YELLOW}─── 3. Démarrage API Python ───${NC}"
if ! curl -s http://localhost:5000/health > /dev/null 2>&1; then
    nohup python3 ~/api_complete.py > ~/poulbot_logs/api.log 2>&1 &
    echo -e "${BLUE}Attente démarrage API...${NC}"
    for i in {1..30}; do
        if curl -s http://localhost:5000/health > /dev/null 2>&1; then
            echo -e "${GREEN}✅ API démarrée${NC}"
            break
        fi
        sleep 1
        echo -n "."
    done
    echo ""
else
    echo -e "${GREEN}✅ API déjà active${NC}"
fi

# 4. Vérifications
echo ""
echo -e "${YELLOW}─── 4. Vérifications ───${NC}"
ros2 topic list 2>/dev/null | grep -q image_raw && \
    echo -e "${GREEN}✅ Topic /image_raw publié${NC}" || \
    echo -e "${YELLOW}⚠️  Topic /image_raw absent${NC}"

curl -s http://localhost:9090 > /dev/null && \
    echo -e "${GREEN}✅ rosbridge port 9090 OK${NC}" || \
    echo -e "${YELLOW}⚠️  rosbridge port 9090 KO${NC}"

curl -s http://localhost:5000/health > /dev/null && \
    echo -e "${GREEN}✅ API port 5000 OK${NC}" || \
    echo -e "${YELLOW}⚠️  API port 5000 KO${NC}"

# 5. Lancer Flutter
echo ""
echo -e "${GREEN}═══════════════════════════════════════════════${NC}"
echo -e "${GREEN}  ✅ Backend prêt !${NC}"
echo -e "${GREEN}═══════════════════════════════════════════════${NC}"
echo ""
echo -e "${BLUE}📋 Logs :${NC}"
echo -e "  • API       : tail -f ~/poulbot_logs/api.log"
echo -e "  • rosbridge : tail -f ~/poulbot_logs/rosbridge.log"
echo -e "  • Caméra    : tail -f ~/poulbot_logs/camera.log"
echo ""
echo -e "${YELLOW}🚀 Lancement Flutter sur Chrome...${NC}"
cd ~/poulerie_app && flutter run -d chrome
