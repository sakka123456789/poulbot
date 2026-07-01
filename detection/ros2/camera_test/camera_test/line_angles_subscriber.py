import rclpy
from rclpy.node import Node
from std_msgs.msg import Float32
from sensor_msgs.msg import Image
from cv_bridge import CvBridge
import cv2

class LineAnglesSubscriber(Node):
    def __init__(self):
        super().__init__('line_angles_subscriber')
        
        # Subscriber pour la déviation
        self.deviation_subscription = self.create_subscription(
            Float32,
            'line/deviation',
            self.deviation_callback,
            10
        )
        
        # Subscriber pour les images
        self.image_subscription = self.create_subscription(
            Image,
            'camera/image_with_line',
            self.image_callback,
            10
        )
        
        self.bridge = CvBridge()
        
        self.get_logger().info('═' * 70)
        self.get_logger().info('🔄 SUBSCRIBER DE DEVIATION - SUIVI CONTINU')
        self.get_logger().info('═' * 70)
        self.get_logger().info('📡 Topics d\'écoute:')
        self.get_logger().info('   • /line/deviation (Float32)')
        self.get_logger().info('   • /camera/image_with_line (Image)')
        self.get_logger().info('═' * 70)
        self.get_logger().info('💡 Appuyez sur "q" dans la fenêtre pour quitter')
        self.get_logger().info('═' * 70)
        
        self.deviation_count = 0
        self.image_count = 0
        
        # Historique des déviations
        self.deviation_history = []
        self.max_history = 10
        
        # Statistiques
        self.min_deviation = None
        self.max_deviation = None
    
    def deviation_callback(self, msg):
        """Callback pour la réception de la déviation"""
        deviation = msg.data
        
        self.deviation_count += 1
        
        # Mise à jour de l'historique
        self.deviation_history.append(deviation)
        if len(self.deviation_history) > self.max_history:
            self.deviation_history.pop(0)
        
        # Calcul de la moyenne
        avg_deviation = sum(self.deviation_history) / len(self.deviation_history)
        
        # Mise à jour des stats
        if self.min_deviation is None or deviation < self.min_deviation:
            self.min_deviation = deviation
        if self.max_deviation is None or deviation > self.max_deviation:
            self.max_deviation = deviation
        
        # Affichage détaillé
        self.get_logger().info('')
        self.get_logger().info('┌' + '─' * 68 + '┐')
        self.get_logger().info(f'│ 🔄 SUIVI CONTINU - DEVIATION #{self.deviation_count:04d}' + ' ' * 34 + '│')
        self.get_logger().info('├' + '─' * 68 + '┤')
        
        # Déviation actuelle avec barre visuelle
        bar = self.create_deviation_bar(deviation)
        self.get_logger().info(f'│ 📐 Déviation actuelle:  {deviation:+7.2f}°  {bar}' + ' ' * (20 - len(bar)) + '│')
        self.get_logger().info(f'│ 📈 Moyenne (10 frames): {avg_deviation:+7.2f}°' + ' ' * 35 + '│')
        self.get_logger().info(f'│ 📉 Min: {self.min_deviation:+6.2f}°  Max: {self.max_deviation:+6.2f}°' + ' ' * 33 + '│')
        
        self.get_logger().info('├' + '─' * 68 + '┤')
        
        # Interprétation pour le contrôle du robot
        if abs(deviation) < 5:
            self.get_logger().info('│ ✅ Robot BIEN ALIGNE - Continuer tout droit' + ' ' * 24 + '│')
            correction = 'Aucune correction nécessaire'
            action = 'Maintenir la trajectoire'
        elif deviation > 5:
            self.get_logger().info(f'│ ⚠️  Ligne DEVIE à DROITE de {abs(deviation):.1f}°' + ' ' * 33 + '│')
            correction = f'Tourner à GAUCHE de {abs(deviation):.1f}°'
            action = 'Virer à gauche progressivement'
        else:  # deviation < -5
            self.get_logger().info(f'│ ⚠️  Ligne DEVIE à GAUCHE de {abs(deviation):.1f}°' + ' ' * 32 + '│')
            correction = f'Tourner à DROITE de {abs(deviation):.1f}°'
            action = 'Virer à droite progressivement'
        
        self.get_logger().info('├' + '─' * 68 + '┤')
        self.get_logger().info(f'│ 🎯 Correction: {correction}' + ' ' * (53 - len(correction)) + '│')
        self.get_logger().info(f'│ 🤖 Action robot: {action}' + ' ' * (50 - len(action)) + '│')
        
        # Urgence de la correction
        urgence = self.calculate_urgency(abs(deviation))
        self.get_logger().info(f'│ 🚨 Urgence: {urgence}' + ' ' * (52 - len(urgence)) + '│')
        
        self.get_logger().info('└' + '─' * 68 + '┘')
        self.get_logger().info('')
    
    def create_deviation_bar(self, deviation):
        """Crée une barre visuelle de la déviation - CORRIGÉE"""
        # Échelle: -30° à +30°
        max_angle = 30
        bar_width = 20
        
        # Position sur la barre
        if deviation > max_angle:
            position = bar_width - 1  # CORRECTION: index max = bar_width - 1
        elif deviation < -max_angle:
            position = 0
        else:
            position = int(((deviation + max_angle) / (2 * max_angle)) * bar_width)
            # Sécurité: s'assurer que position est dans les limites
            position = min(position, bar_width - 1)
            position = max(position, 0)
        
        # Création de la barre
        bar = ['─'] * bar_width
        bar[bar_width // 2] = '|'  # Centre
        bar[position] = '●'  # Position actuelle
        
        return ''.join(bar)
    
    def calculate_urgency(self, abs_deviation):
        """Calcule l'urgence de la correction"""
        if abs_deviation < 5:
            return '🟢 FAIBLE (Parfait)'
        elif abs_deviation < 10:
            return '🟡 BASSE (Légère correction)'
        elif abs_deviation < 15:
            return '🟠 MOYENNE (Corriger)'
        elif abs_deviation < 25:
            return '🔴 ELEVEE (Corriger rapidement)'
        else:
            return '🔴🔴 CRITIQUE (Action immédiate!)'
    
    def image_callback(self, msg):
        """Callback pour la réception des images"""
        try:
            cv_image = self.bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8')
            
            self.image_count += 1
            
            # Affichage de l'image
            cv2.imshow('Line Detection - Subscriber', cv_image)
            
            key = cv2.waitKey(1) & 0xFF
            if key == ord('q'):
                self.get_logger().info('')
                self.get_logger().info('═' * 70)
                self.get_logger().info('👋 Arrêt demandé par l\'utilisateur (touche q)')
                self.get_logger().info(f'📊 Statistiques de session:')
                self.get_logger().info(f'   • Déviations reçues: {self.deviation_count}')
                self.get_logger().info(f'   • Images reçues: {self.image_count}')
                if self.min_deviation is not None:
                    self.get_logger().info(f'   • Déviation min: {self.min_deviation:+.2f}°')
                    self.get_logger().info(f'   • Déviation max: {self.max_deviation:+.2f}°')
                self.get_logger().info('═' * 70)
                rclpy.shutdown()
        
        except Exception as e:
            self.get_logger().error(f'❌ Erreur de traitement d\'image: {str(e)}')

def main(args=None):
    rclpy.init(args=args)
    node = LineAnglesSubscriber()
    
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        node.get_logger().info('')
        node.get_logger().info('═' * 70)
        node.get_logger().info('👋 Arrêt demandé (Ctrl+C)')
        node.get_logger().info('═' * 70)
    finally:
        node.destroy_node()
        cv2.destroyAllWindows()
        rclpy.shutdown()

if __name__ == '__main__':
    main()
