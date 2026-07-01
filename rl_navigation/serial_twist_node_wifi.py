#!/usr/bin/env python3
"""
serial_twist_node_wifi.py
=========================
Version WiFi de serial_twist_node.py.

Remplace la connexion USB série par une connexion TCP vers
le bridge ESP32 WiFi (wifi_serial_bridge.ino).

Seul changement par rapport à l'original :
  - self.ser (serial.Serial) → self.sock (socket TCP)
  - open_serial()            → open_tcp()
  - Écriture/lecture via socket au lieu de port série

Tout le reste est IDENTIQUE : conversion Twist→PWM, topics ROS2,
heartbeat, battery, température, humidité.

Configuration :
  BRIDGE_IP   = IP statique configurée dans wifi_serial_bridge.ino
  BRIDGE_PORT = 8888 (identique dans le .ino)
"""

import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
from custom_messages.msg import WheelCommand
from std_msgs.msg import String
import socket
import time
import threading
from sensor_msgs.msg import BatteryState
from sensor_msgs.msg import Temperature
from sensor_msgs.msg import RelativeHumidity


# ── À MODIFIER ──────────────────────────────────────────────────────────────
BRIDGE_IP   = "192.168.4.1"  # IP par défaut du point d'accès ESP32 (softAP)
BRIDGE_PORT = 12345          # Port TCP défini dans serial_twist.ino
# ────────────────────────────────────────────────────────────────────────────


class CmdVelToSerial(Node):
    def __init__(self):
        super().__init__('serial_twist_node')

        self.bridge_ip   = BRIDGE_IP
        self.bridge_port = BRIDGE_PORT
        self.sock        = None
        self.sock_lock   = threading.Lock()  # Protection accès concurrent
        self.last_reconnect = time.time()
        self.last_alive     = 0.0

        # Constantes batterie
        self.V_MIN = 20.0
        self.V_MAX = 26.6

        self.open_tcp()

        # ── Subscribers ────────────────────────────────────────────────────
        self.subscription = self.create_subscription(
            Twist, '/cmd_vel_nav', self.cmd_vel_callback, 10)
        self.sub_cmd_manual = self.create_subscription(
            Twist, '/cmd_vel', self.cmd_vel_callback, 10)

        # ── Publishers ─────────────────────────────────────────────────────
        self.wheel_pub        = self.create_publisher(WheelCommand, '/wheel_cmd', 10)
        self.serial_status_pub = self.create_publisher(String, '/serial/status', 10)
        self.battery_pub      = self.create_publisher(BatteryState, '/battery_level', 10)
        self.temp_pub         = self.create_publisher(Temperature, '/temperature', 10)
        self.humidity_pub     = self.create_publisher(RelativeHumidity, '/humidity', 10)

        # ── Paramètres PWM ─────────────────────────────────────────────────
        self.minPWM      = 50
        self.maxPWM      = 250
        self.track_width = 0.345   # m
        self.wheel_radius = 0.1125 # m

        self.last_cmd_time = time.time()
        self.timeout_cmd   = 0.5   # sec

        self.create_timer(0.05, self.check_timeout)
        self.create_timer(0.5,  self.publish_serial_status)

        # Thread lecture TCP (heartbeat de l'ESP32 original)
        self.read_thread = threading.Thread(target=self.read_tcp_loop, daemon=True)
        self.read_thread.start()

    # ── Connexion TCP ───────────────────────────────────────────────────────
    def open_tcp(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(3.0)
            s.connect((self.bridge_ip, self.bridge_port))
            s.settimeout(0.1)  # Timeout lecture non-bloquant
            with self.sock_lock:
                self.sock = s
            self.get_logger().info(
                f"[WiFi] Connecté au bridge {self.bridge_ip}:{self.bridge_port}")
        except Exception as e:
            with self.sock_lock:
                self.sock = None
            self.get_logger().warn(
                f"[WiFi] Connexion impossible ({self.bridge_ip}:{self.bridge_port}): {e}")

    def close_tcp(self):
        with self.sock_lock:
            if self.sock:
                try:
                    self.sock.close()
                except Exception:
                    pass
                self.sock = None

    def _send(self, data: bytes) -> bool:
        """Envoie des données sur le socket TCP. Retourne True si succès."""
        with self.sock_lock:
            if self.sock is None:
                return False
            try:
                self.sock.sendall(data)
                return True
            except Exception as e:
                self.get_logger().error(f"[WiFi] Erreur envoi: {e}")
                try:
                    self.sock.close()
                except Exception:
                    pass
                self.sock = None
                return False

    # ── Callback cmd_vel (identique à l'original) ──────────────────────────
    def cmd_vel_callback(self, msg: Twist):
        v = msg.linear.x
        w = msg.angular.z

        omega_r = (v + (self.track_width / 2.0) * w) / self.wheel_radius
        omega_l = (v - (self.track_width / 2.0) * w) / self.wheel_radius

        vLeft  = self.wheel_radius * omega_l
        vRight = self.wheel_radius * omega_r

        pwmLeft  = self.speed_to_pwm(vLeft,  'left')
        pwmRight = self.speed_to_pwm(vRight, 'right')

        frame = f"{pwmLeft}:{pwmRight}\n"

        # ── Envoi TCP ───────────────────────────────────────────────────────
        if self._send(frame.encode()):
            self.get_logger().info(
                f"Envoyé: {frame.strip()} (L={pwmLeft}, R={pwmRight})")
        else:
            if time.time() - self.last_reconnect > 5:
                self.open_tcp()
                self.last_reconnect = time.time()
            self.get_logger().warn(
                f"[WiFi] Non connecté, trame ignorée: {frame.strip()}")

        # ── Publication ROS ─────────────────────────────────────────────────
        msg_out = WheelCommand()
        msg_out.pwm_left  = pwmLeft
        msg_out.pwm_right = pwmRight
        msg_out.v_left    = float(vLeft)
        msg_out.v_right   = float(vRight)
        self.wheel_pub.publish(msg_out)

        self.last_cmd_time = time.time()

    # ── speed_to_pwm (identique à l'original) ──────────────────────────────
    def speed_to_pwm(self, speed, direction):
        if abs(speed) < 0.09:
            return 0
        if direction == 'left':
            a, b = 0.00333, -0.08349
        else:
            a, b = 0.00305, -0.05934
        pwm_val = (abs(speed) - b) / a
        pwm_val = max(self.minPWM, min(self.maxPWM, pwm_val))
        if speed < 0:
            pwm_val = -pwm_val
        return int(pwm_val)

    # ── Timeout moteurs (identique à l'original) ───────────────────────────
    def check_timeout(self):
        if time.time() - self.last_cmd_time > self.timeout_cmd:
            if not self._send(b"0:0\n"):
                if time.time() - self.last_reconnect > 5:
                    self.open_tcp()
                    self.last_reconnect = time.time()

    # ── Lecture TCP en boucle (heartbeat ESP32 → PC) ────────────────────────
    def read_tcp_loop(self):
        rx_buffer = ""
        while True:
            with self.sock_lock:
                sock = self.sock
            if sock:
                try:
                    data = sock.recv(256)
                    if not data:
                        self.get_logger().warn("[WiFi] Connexion fermée par le bridge")
                        self.close_tcp()
                        continue
                    rx_buffer += data.decode('utf-8', errors='ignore')
                    while '\n' in rx_buffer:
                        line, rx_buffer = rx_buffer.split('\n', 1)
                        line = line.strip()
                        if not line:
                            continue
                        self._parse_heartbeat(line)
                except socket.timeout:
                    pass  # Normal — socket non-bloquant
                except Exception as e:
                    self.get_logger().error(f"[WiFi] Erreur lecture: {e}")
                    self.close_tcp()
            else:
                time.sleep(0.5)
                if time.time() - self.last_reconnect > 5:
                    self.open_tcp()
                    self.last_reconnect = time.time()

    # ── Parse heartbeat (identique à l'original) ───────────────────────────
    def _parse_heartbeat(self, line: str):
        parts = line.split(';')
        if parts[0].lower() == "alive" and len(parts) == 4:
            self.last_alive = time.time()
            try:
                battery_v     = float(parts[1])
                temperature_c = float(parts[2])
                humidity      = float(parts[3])

                # SOC batterie
                if battery_v <= self.V_MIN:
                    soc = 0.0
                elif battery_v >= self.V_MAX:
                    soc = 1.0
                else:
                    soc = (battery_v - self.V_MIN) / (self.V_MAX - self.V_MIN)

                bat_msg = BatteryState()
                bat_msg.voltage              = battery_v
                bat_msg.percentage           = soc
                bat_msg.present              = True
                bat_msg.power_supply_status  = BatteryState.POWER_SUPPLY_STATUS_DISCHARGING
                self.battery_pub.publish(bat_msg)

                temp_msg = Temperature()
                temp_msg.temperature = temperature_c
                self.temp_pub.publish(temp_msg)

                hum_msg = RelativeHumidity()
                hum_msg.relative_humidity = humidity / 100.0
                self.humidity_pub.publish(hum_msg)

                self.get_logger().debug(
                    f"[RX] Vbat={battery_v:.2f}V T={temperature_c:.1f}C H={humidity:.1f}%")
            except ValueError:
                self.get_logger().warn(f"[WiFi] Trame invalide: {line}")
        else:
            self.get_logger().warn(f"[WiFi] Trame inconnue: {line}")

    # ── Status (identique à l'original) ────────────────────────────────────
    def publish_serial_status(self):
        msg = String()
        with self.sock_lock:
            connected = self.sock is not None
        if not connected:
            msg.data = "WiFi: non connecté au bridge"
        elif self.last_alive == 0:
            msg.data = "WiFi: connecté, aucun heartbeat reçu"
        elif time.time() - self.last_alive > 1.0:
            msg.data = "WiFi: silencieux / aucun heartbeat"
        else:
            msg.data = "WiFi: OK"
        self.serial_status_pub.publish(msg)


def main(args=None):
    rclpy.init(args=args)
    node = CmdVelToSerial()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node._send(b"0:0\n")  # Stop moteurs à la fermeture
        node.close_tcp()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
