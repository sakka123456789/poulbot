#!/usr/bin/env python3
"""
Simulateur d'odométrie pour PoulBot
Publie sur /odom une position simulée :
  - Le robot fait un trajet en zigzag dans le poulailler
  - Position x: 0 → 8 mètres (longueur poulailler)
  - Position y: 0 → 5 mètres (largeur poulailler)
  - Orientation theta: tourne progressivement
  
Pour utiliser le vrai LIDAR plus tard, il suffit d'arrêter ce script
et de lancer le node d'odométrie réel (qui publie aussi sur /odom).
"""

import rclpy
from rclpy.node import Node
from nav_msgs.msg import Odometry
from geometry_msgs.msg import Quaternion
import math
import time

class OdomSimulator(Node):
    def __init__(self):
        super().__init__('odom_simulator')
        
        # Publisher sur /odom (10 Hz)
        self.publisher = self.create_publisher(Odometry, '/odom', 10)
        
        # Timer pour publier toutes les 100ms
        self.timer = self.create_timer(0.1, self.publish_odom)
        
        # État de la simulation
        self.start_time = time.time()
        self.x = 0.0
        self.y = 2.5  # Centre vertical
        self.theta = 0.0
        
        self.get_logger().info('🤖 Simulateur odométrie démarré')
        self.get_logger().info('   → Publie sur /odom à 10 Hz')
        self.get_logger().info('   → Trajectoire : zigzag dans poulailler 8x5m')

    def publish_odom(self):
        # Temps écoulé
        t = time.time() - self.start_time
        
        # Trajectoire en zigzag
        # X avance lentement (1 m / 5 sec)
        self.x = (t * 0.2) % 8.0  # Recommence à 0 quand atteint 8m
        
        # Y oscille entre 1 et 4
        self.y = 2.5 + 1.5 * math.sin(t * 0.5)
        
        # Theta tourne progressivement
        self.theta = math.sin(t * 0.3) * (math.pi / 4)  # Oscille ±45°
        
        # Construire le message Odometry
        msg = Odometry()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = 'odom'
        msg.child_frame_id = 'base_link'
        
        # Position
        msg.pose.pose.position.x = self.x
        msg.pose.pose.position.y = self.y
        msg.pose.pose.position.z = 0.0
        
        # Orientation (quaternion à partir de theta)
        # Pour rotation autour de l'axe Z uniquement :
        msg.pose.pose.orientation.x = 0.0
        msg.pose.pose.orientation.y = 0.0
        msg.pose.pose.orientation.z = math.sin(self.theta / 2)
        msg.pose.pose.orientation.w = math.cos(self.theta / 2)
        
        # Vitesse linéaire (juste pour info)
        msg.twist.twist.linear.x = 0.2  # 0.2 m/s
        msg.twist.twist.angular.z = 0.0
        
        # Publier
        self.publisher.publish(msg)
        
        # Log toutes les 2 sec
        if int(t * 10) % 20 == 0:
            self.get_logger().info(
                f'📍 x={self.x:.2f}m, y={self.y:.2f}m, θ={math.degrees(self.theta):.1f}°'
            )


def main(args=None):
    rclpy.init(args=args)
    simulator = OdomSimulator()
    
    try:
        rclpy.spin(simulator)
    except KeyboardInterrupt:
        simulator.get_logger().info('⏹️  Arrêt simulateur')
    finally:
        simulator.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
