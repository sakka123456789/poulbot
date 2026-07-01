import rclpy
from rclpy.node import Node
from std_msgs.msg import String
from nav2_msgs.action import NavigateToPose
from rclpy.action import ActionClient
import math

class MissionManager(Node):
    def __init__(self):
        super().__init__('mission_manager')

        self.nav2_client = ActionClient(
            self, NavigateToPose, 'navigate_to_pose')

        self.sub_ppo = self.create_subscription(
            String, '/ppo_status', self.ppo_callback, 10)

        self.pub_mode = self.create_publisher(
            String, '/robot_mode', 10)

        self.pub_mission = self.create_publisher(
            String, '/mission_status', 10)

        # Waypoints avec offset 0.5m
        self.lignes = [
            {'nom': 'L1 rouge', 
             'start': (-14.0, -1.0, 0.0),
             'end':   ( 14.0, -1.0, 0.0)},
            {'nom': 'L2 bleue',
             'start': ( 14.0,  0.5, 3.14),
             'end':   (-14.0,  0.5, 3.14)},
            {'nom': 'L3 jaune',
             'start': (-14.0,  2.0, 0.0),
             'end':   ( 14.0,  2.0, 0.0)},
        ]

        self.ligne_actuelle = 0
        self.mode = 'idle'
        self.mission_demarree = False

        self.get_logger().info('Mission Manager démarré')
        self.create_timer(2.0, self.demarrer_mission)

    def demarrer_mission(self):
        if self.mission_demarree:
            return
        if not self.nav2_client.wait_for_server(timeout_sec=1.0):
            self.get_logger().warn('Nav2 pas prêt...')
            return
        self.mission_demarree = True
        self.get_logger().info('Mission démarrée !')
        self.aller_debut_ligne()

    def aller_debut_ligne(self):
        if self.ligne_actuelle >= len(self.lignes):
            self.get_logger().info('✅ Mission terminée !')
            msg = String()
            msg.data = 'mission_complete'
            self.pub_mission.publish(msg)
            return

        ligne = self.lignes[self.ligne_actuelle]
        x, y, theta = ligne['start']

        self.get_logger().info(
            f'Nav2 → début {ligne["nom"]} ({x}, {y})')

        msg = String()
        msg.data = 'nav2'
        self.pub_mode.publish(msg)
        self.mode = 'nav2'

        self.send_nav2_goal(x, y, theta)

    def send_nav2_goal(self, x, y, theta):
        goal = NavigateToPose.Goal()
        goal.pose.header.frame_id = 'map'
        goal.pose.header.stamp = self.get_clock().now().to_msg()
        goal.pose.pose.position.x = float(x)
        goal.pose.pose.position.y = float(y)
        goal.pose.pose.orientation.z = math.sin(theta / 2)
        goal.pose.pose.orientation.w = math.cos(theta / 2)

        future = self.nav2_client.send_goal_async(goal)
        future.add_done_callback(self.goal_callback)

    def goal_callback(self, future):
        handle = future.result()
        if not handle.accepted:
            self.get_logger().warn('Goal refusé')
            return
        result = handle.get_result_async()
        result.add_done_callback(self.result_callback)

    def result_callback(self, future):
        ligne = self.lignes[self.ligne_actuelle]
        self.get_logger().info(
            f'✅ Arrivé {ligne["nom"]} → PPO actif')
        msg = String()
        msg.data = 'ppo'
        self.pub_mode.publish(msg)
        self.mode = 'ppo'

    def ppo_callback(self, msg):
        if msg.data == 'line_complete' and self.mode == 'ppo':
            ligne = self.lignes[self.ligne_actuelle]
            self.get_logger().info(
                f'✅ {ligne["nom"]} terminée')
            self.ligne_actuelle += 1
            self.aller_debut_ligne()

def main():
    rclpy.init()
    node = MissionManager()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()
