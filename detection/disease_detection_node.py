import rclpy
from rclpy.node import Node
from std_msgs.msg import String
from ultralytics import YOLO
import subprocess
import os
import threading

class DiseaseDetectionNode(Node):
    def __init__(self):
        super().__init__('disease_detection_node')

        self.model_cls = YOLO('/home/msi/runs/classify/classifier_v2/weights/best.pt')
        self.model_id  = YOLO('/home/msi/runs/classify/disease_identifier/weights/best.pt')
        self.frame_idx = 0

        self.pub_alert = self.create_publisher(String, '/anomalies', 10)
        self.pub_sante = self.create_publisher(String, '/sante', 10)

        self.timer = self.create_timer(1.0, self.capture_and_detect)

        self.flux_thread = threading.Thread(target=self.afficher_flux, daemon=True)
        self.flux_thread.start()

        self.get_logger().info('Disease Detection Node démarré')
        self.get_logger().info('Caméra live ouverte — /dev/video2')

    def afficher_flux(self):
        subprocess.run([
            'ffplay', '-f', 'v4l2',
            '-video_size', '640x480',
            '-framerate', '30',
            '-window_title', 'Camera USB Live — Detection Active',
            '-loglevel', 'quiet',
            '/dev/video2'
        ])

    def capture_and_detect(self):
        img_path = f'/tmp/ros_frame_{self.frame_idx}.jpg'
        self.frame_idx += 1

        subprocess.run([
            'ffmpeg', '-y', '-f', 'v4l2',
            '-video_size', '640x480',
            '-i', '/dev/video2',
            '-frames:v', '1',
            '-loglevel', 'quiet',
            img_path
        ])

        if not os.path.exists(img_path):
            self.get_logger().warn('Capture échouée')
            return

        r1     = self.model_cls(img_path, verbose=False)
        top1_c = r1[0].names[r1[0].probs.top1]
        conf1  = float(r1[0].probs.top1conf)

        if conf1 < 0.80:
            self.get_logger().info(
                f'Incertain {conf1*100:.1f}%',
                throttle_duration_sec=3.0)
            return

        if top1_c == 'healthy':
            msg      = String()
            msg.data = f'status:saine,conf:{conf1:.2f}'
            self.pub_sante.publish(msg)
            self.get_logger().info(
                f'SAINE {conf1*100:.1f}%',
                throttle_duration_sec=5.0)
            return

        r2      = self.model_id(img_path, verbose=False)
        top1_d  = r2[0].names[r2[0].probs.top1]
        conf2   = float(r2[0].probs.top1conf)

        if top1_d == 'Heatlhy' or conf2 < 0.35:
            msg      = String()
            msg.data = f'status:saine,conf:{conf2:.2f}'
            self.pub_sante.publish(msg)
            self.get_logger().info(
                f'SAINE {conf2*100:.1f}%',
                throttle_duration_sec=5.0)
            return

        maladie = top1_d.split('_')[0]
        stade   = top1_d.split('_')[1] if '_' in top1_d else ''

        alert      = String()
        alert.data = f'maladie:{maladie},stade:{stade},conf:{conf2:.2f}'
        self.pub_alert.publish(alert)
        self.get_logger().warn(
            f'ALERTE: {maladie} stade {stade} — {conf2*100:.1f}%')

def main():
    rclpy.init()
    node = DiseaseDetectionNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()
