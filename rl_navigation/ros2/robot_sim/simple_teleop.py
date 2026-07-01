import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
import sys, select, termios, tty

msg = """
Mouvements avec les flèches du clavier :
---------------------------
   ↑ : Avancer doucement
   ↓ : Reculer doucement
   ← : Tourner à gauche
   → : Tourner à droite

Espace ou 's' : Arrêt total
CTRL-C pour quitter
"""

class SimpleTeleop(Node):
    def __init__(self):
        super().__init__('simple_teleop')
        self.pub = self.create_publisher(Twist, '/cmd_vel', 10)
        
        # VITESSES RÉDUITES POUR LA PRÉCISION
        self.linear_speed = 0.6  # m/s (très lent)
        self.angular_speed = 0.7 # rad/s
        
        self.create_timer(0.1, self.main_loop)
        print(msg)

    def get_key(self, settings):
        tty.setraw(sys.stdin.fileno())
        # Lit 3 octets pour capter les codes des flèches (\x1b[A, etc.)
        rlist, _, _ = select.select([sys.stdin], [], [], 0.1)
        if rlist:
            key = sys.stdin.read(3)
        else:
            key = ''
        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, settings)
        return key

    def main_loop(self):
        settings = termios.tcgetattr(sys.stdin)
        key = self.get_key(settings)
        
        twist = Twist()
        
        if key == '\x1b[A': # Flèche HAUT
            twist.linear.x = self.linear_speed
        elif key == '\x1b[B': # Flèche BAS
            twist.linear.x = -self.linear_speed
        elif key == '\x1b[D': # Flèche GAUCHE
            twist.angular.z = self.angular_speed
        elif key == '\x1b[C': # Flèche DROITE
            twist.angular.z = -self.angular_speed
        elif key == ' ' or key == 's':
            twist.linear.x = 0.0
            twist.angular.z = 0.0
            
        self.pub.publish(twist)

def main():
    rclpy.init()
    node = SimpleTeleop()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        rclpy.shutdown()

if __name__ == '__main__':
    main()
