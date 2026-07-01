#!/bin/bash
echo "=== Lancement mission poulerie ==="

source /opt/ros/humble/setup.bash

# Terminal 1 — Gazebo
gnome-terminal --title="Gazebo" -- bash -c "
  source /opt/ros/humble/setup.bash
  cd ~/ros2_ws
  ros2 launch robot_sim sim.launch.py
  exec bash"

sleep 5

# Terminal 2 — Nav2
gnome-terminal --title="Nav2" -- bash -c "
  source /opt/ros/humble/setup.bash
  ros2 launch nav2_bringup navigation_launch.py \
    map:=/home/msi/ros2_ws/config/poulerie_map.yaml \
    use_sim_time:=true
  exec bash"

sleep 5

# Terminal 3 — PPO node
gnome-terminal --title="PPO" -- bash -c "
  source /opt/ros/humble/setup.bash
  python3 /home/msi/ros2_ws/ppo/ppo_node.py
  exec bash"

sleep 3

# Terminal 4 — Détection maladies
gnome-terminal --title="Detection" -- bash -c "
  source /opt/ros/humble/setup.bash
  python3 /home/msi/ros2_ws/ppo/disease_detection_node.py
  exec bash"

sleep 3

# Terminal 5 — Mission Manager
gnome-terminal --title="Mission" -- bash -c "
  source /opt/ros/humble/setup.bash
  python3 /home/msi/ros2_ws/ppo/mission_manager.py
  exec bash"

echo "=== Tous les composants lancés ==="
