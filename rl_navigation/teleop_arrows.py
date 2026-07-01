"""
Téléop avec flèches du clavier
↑ = avancer
↓ = reculer  
← = tourner gauche
→ = tourner droite
ESPACE = stop
"""
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
from pynput import keyboard

class TeleopArrows(Node):
    def __init__(self):
        super().__init__('teleop_arrows')
        self.pub = self.create_publisher(
            Twist, '/cmd_vel', 10)
        self.v_lin = 0.3
        self.v_ang = 0.5
        self.get_logger().info('✅ Téléop flèches démarré')
        self.get_logger().info('↑=avancer ↓=reculer ←=gauche →=droite ESPACE=stop')

    def send(self, v_lin, v_ang):
        msg = Twist()
        msg.linear.x  = float(v_lin)
        msg.angular.z = float(v_ang)
        self.pub.publish(msg)

    def stop(self):
        self.pub.publish(Twist())

def main():
    rclpy.init()
    node = TeleopArrows()

    def on_press(key):
        try:
            if key == keyboard.Key.up:
                node.send( node.v_lin, 0.0)
            elif key == keyboard.Key.down:
                node.send(-node.v_lin, 0.0)
            elif key == keyboard.Key.left:
                node.send(0.0,  node.v_ang)
            elif key == keyboard.Key.right:
                node.send(0.0, -node.v_ang)
            elif key == keyboard.Key.space:
                node.stop()
                node.get_logger().info('⏹️  Stop')
        except:
            pass

    def on_release(key):
        if key == keyboard.Key.esc:
            node.stop()
            return False
        node.stop()

    listener = keyboard.Listener(
        on_press=on_press,
        on_release=on_release)
    listener.start()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        node.stop()
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()
