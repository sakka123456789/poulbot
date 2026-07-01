import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from std_msgs.msg import Float32
from cv_bridge import CvBridge
import cv2
import numpy as np

class LineDetectionPublisher(Node):
    def __init__(self):
        super().__init__('line_detection_publisher')
       
        # --- PARAMÈTRES ---
        self.declare_parameter('camera_index', 0)
        self.declare_parameter('publish_rate', 30.0)
       
        # Paramètres OpenCV
        self.declare_parameter('canny_low', 50)
        self.declare_parameter('canny_high', 150)
        self.declare_parameter('hough_threshold', 50)
        self.declare_parameter('min_line_length', 80)
        self.declare_parameter('max_line_gap', 50)
       
        # Initialisation Caméra et Bridge
        self.bridge = CvBridge()
        self.cap = cv2.VideoCapture(self.get_parameter('camera_index').value)
       
        # Publishers
        self.image_publisher = self.create_publisher(Image, 'camera/image_with_line', 10)
        self.deviation_publisher = self.create_publisher(Float32, 'line/deviation', 10)
       
        # Position de référence du Robot (Bas de l'image, au milieu)
        self.robot_x = 320
        self.robot_y = 480
       
        # Timer pour la boucle principale
        timer_period = 1.0 / self.get_parameter('publish_rate').value
        self.timer = self.create_timer(timer_period, self.timer_callback)
        self.get_logger().info("Détection de ligne ROSE active (Mise à jour continue)")

    def preprocess_image(self, frame):
        """Nettoyage de l'image pour la détection"""
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        blur = cv2.GaussianBlur(gray, (5, 5), 0)
        edges = cv2.Canny(blur,
                          self.get_parameter('canny_low').value,
                          self.get_parameter('canny_high').value)
       
        # Création d'un masque ROI (Région d'intérêt) pour ne regarder que devant le robot
        mask = np.zeros_like(edges)
        height, width = edges.shape
        # On définit un trapèze devant le robot
        polygon = np.array([[
            (0, height), (width, height),
            (int(width*0.8), int(height*0.4)), (int(width*0.2), int(height*0.4))
        ]], np.int32)
        cv2.fillPoly(mask, polygon, 255)
        return cv2.bitwise_and(edges, mask)

    def find_current_best_line(self, edges):
        """Trouve la ligne la plus pertinente dans l'image actuelle"""
        lines = cv2.HoughLinesP(edges, 1, np.pi/180,
                                self.get_parameter('hough_threshold').value,
                                minLineLength=self.get_parameter('min_line_length').value,
                                maxLineGap=self.get_parameter('max_line_gap').value)
        if lines is None:
            return None
       
        # On prend la ligne la plus longue détectée dans cette frame
        best_line = max(lines, key=lambda l: np.sqrt((l[0][2]-l[0][0])**2 + (l[0][3]-l[0][1])**2))
        return best_line[0]

    def calculate_rose_deviation(self, line):
        """Calcule l'angle entre l'axe vertical blanc et la visée rose"""
        x1, y1, x2, y2 = line
        # Calcul du milieu de la ligne (Point Jaune)
        mid_x = (x1 + x2) // 2
        mid_y = (y1 + y2) // 2
       
        # Vecteur de la Ligne Rose (du robot vers la cible)
        dx = mid_x - self.robot_x
        dy = mid_y - self.robot_y # Négatif car vers le haut de l'image
       
        # Angle Trigonométrique
        angle_rad = np.arctan2(dy, dx)
        angle_deg = np.degrees(angle_rad)
       
        # Déviation par rapport à la verticale (-90°)
        # Si le point est à droite de l'axe blanc, déviation > 0
        # Si le point est à gauche de l'axe blanc, déviation < 0
        deviation = angle_deg - (-90)
        return deviation, (mid_x, mid_y)

    def timer_callback(self):
        ret, frame = self.cap.read()
        if not ret: return

        # 1. Prétraitement et détection (A chaque frame)
        edges = self.preprocess_image(frame)
        current_line = self.find_current_best_line(edges)
       
        deviation = 0.0
       
        if current_line is not None:
            # 2. Calcul de la déviation sur la Ligne Rose
            deviation, (mx, my) = self.calculate_rose_deviation(current_line)
           
            # 3. Publication de la donnée
            msg = Float32()
            msg.data = float(deviation)
            self.deviation_publisher.publish(msg)

            # 4. DESSIN (Comme sur votre image de référence)
            # Axe Robot (Blanc)
            cv2.arrowedLine(frame, (self.robot_x, self.robot_y), (self.robot_x, self.robot_y - 120), (255, 255, 255), 3)
            # Ligne détectée au sol (Vert)
            cv2.line(frame, (current_line[0], current_line[1]), (current_line[2], current_line[3]), (0, 255, 0), 5)
            # Vecteur de visée (Rose)
            cv2.line(frame, (self.robot_x, self.robot_y), (mx, my), (255, 0, 255), 2)
            # Point cible (Jaune)
            cv2.circle(frame, (mx, my), 8, (0, 255, 255), -1)
           
            cv2.putText(frame, f"ANGLE ROSE: {deviation:+.2f} deg", (15, 50),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 0, 255), 2)
        else:
            cv2.putText(frame, "LIGNE PERDUE", (15, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)

        # Envoi de l'image vers le subscriber
        self.image_publisher.publish(self.bridge.cv2_to_imgmsg(frame, 'bgr8'))
       
        # Fenêtre locale pour test
        cv2.imshow("Detection Continue", frame)
        cv2.waitKey(1)

def main(args=None):
    rclpy.init(args=args)
    node = LineDetectionPublisher()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.cap.release()
        cv2.destroyAllWindows()
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()
