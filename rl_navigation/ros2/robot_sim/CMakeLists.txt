cmake_minimum_required(VERSION 3.8)
project(robot_sim)

find_package(ament_cmake REQUIRED)
find_package(ament_cmake_python REQUIRED)
find_package(rclpy REQUIRED)

# Installer les dossiers de ressources
install(DIRECTORY
  urdf
  worlds
  launch
  config
  DESTINATION share/${PROJECT_NAME}
)

# Installer les scripts Python
install(PROGRAMS
  ppo_inference.py
  DESTINATION lib/${PROJECT_NAME}
  RENAME ppo_inference
)

ament_package()
