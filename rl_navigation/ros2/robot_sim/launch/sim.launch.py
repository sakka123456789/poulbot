"""
Launch file — Simulation complète
===================================
Lance dans l'ordre :
  1. Gazebo Ignition + world
  2. Robot state publisher (URDF)
  3. Bridge ROS2 ↔ Gazebo
  4. line_detection node
  5. PPO inference node

Usage :
  ros2 launch robot_sim sim.launch.py
  ros2 launch robot_sim sim.launch.py ppo:=false  ← sans PPO
"""

import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    IncludeLaunchDescription,
    ExecuteProcess,
    TimerAction
)
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import (
    LaunchConfiguration,
    Command,
    PathJoinSubstitution
)
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():

    pkg_robot_sim    = get_package_share_directory('robot_sim')
    pkg_lidar_detect = get_package_share_directory('lidar_detection')

    # ══════════════════════════════════════════
    # ARGUMENTS
    # ══════════════════════════════════════════
    ppo_arg = DeclareLaunchArgument(
        'ppo',
        default_value='true',
        description='Lancer le nœud PPO inference'
    )

    # ══════════════════════════════════════════
    # PATHS
    # ══════════════════════════════════════════
    urdf_path  = os.path.join(pkg_robot_sim, 'urdf',   'robot.urdf.xacro')
    world_path = os.path.join(pkg_robot_sim, 'worlds', 'line_world.sdf')
    bridge_cfg = os.path.join(pkg_robot_sim, 'config', 'bridge.yaml')
    model_path = os.path.join(
        os.path.expanduser('~'), 'ros2_ws', 'ppo', 'model_ppo_final.zip'
    )

    robot_description = Command(['xacro ', urdf_path])

    # ══════════════════════════════════════════
    # 1. GAZEBO IGNITION
    # ══════════════════════════════════════════
    gazebo = ExecuteProcess(
        cmd=[
            'ign', 'gazebo', world_path,
            '-r',          # auto-run
            '--verbose', '1'
        ],
        output='screen'
    )

    # ══════════════════════════════════════════
    # 2. ROBOT STATE PUBLISHER
    # ══════════════════════════════════════════
    robot_state_pub = Node(
        package    = 'robot_state_publisher',
        executable = 'robot_state_publisher',
        name       = 'robot_state_publisher',
        parameters = [{'robot_description': robot_description,
                       'use_sim_time': True}],
        output     = 'screen'
    )

    # ══════════════════════════════════════════
    # 3. BRIDGE ROS2 ↔ GAZEBO
    # ══════════════════════════════════════════
    bridge = Node(
        package    = 'ros_ign_bridge',
        executable = 'parameter_bridge',
        name       = 'ros_ign_bridge',
        parameters = [{'config_file': bridge_cfg,
                       'use_sim_time': True}],
        output     = 'screen'
    )

    # ══════════════════════════════════════════
    # 4. LINE DETECTION (délai 5s — attendre Gazebo)
    # ══════════════════════════════════════════
    line_detection = TimerAction(
        period = 5.0,
        actions = [
            Node(
                package    = 'lidar_detection',
                executable = 'line_detection',
                name       = 'line_detector_node',
                parameters = [{'use_sim_time': True}],
                output     = 'screen'
            )
        ]
    )

    # ══════════════════════════════════════════
    # 5. PPO INFERENCE NODE (délai 8s)
    # ══════════════════════════════════════════
    ppo_node = TimerAction(
        period = 8.0,
        actions = [
            Node(
                package    = 'lidar_detection',
                executable = 'ppo_inference',
                name       = 'ppo_inference_node',
                parameters = [
                    {'model_path':  model_path,
                     'use_sim_time': True}
                ],
                output     = 'screen',
                condition  = IfCondition(LaunchConfiguration('ppo'))
            )
        ]
    )

    return LaunchDescription([
        ppo_arg,
        gazebo,
        robot_state_pub,
        bridge,
        line_detection,
        ppo_node,
    ])
