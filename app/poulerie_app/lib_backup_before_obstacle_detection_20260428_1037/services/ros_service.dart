import 'dart:async';
import 'dart:convert';
import 'dart:math' as math;
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:web_socket_channel/web_socket_channel.dart';
import 'package:web_socket_channel/status.dart' as status;

// ── Data models ───────────────────────────────────────────────────────────────

class Anomaly {
  final String disease;
  final String stage;
  final double confidence;
  final DateTime timestamp;

  // TODO: Si le backend ROS2 est mis à jour pour inclure
  // les coordonnées de bounding box dans le topic /anomalies
  // (format: "maladie:X, stade:Y, conf:Z, x:120, y:80, w:200, h:180"),
  // parser ces champs dans Anomaly.fromRosMessage() et
  // dessiner la vraie box à l'emplacement détecté.
  final int? bboxX;
  final int? bboxY;
  final int? bboxW;
  final int? bboxH;

  Anomaly({
    required this.disease,
    required this.stage,
    required this.confidence,
    required this.timestamp,
    this.bboxX,
    this.bboxY,
    this.bboxW,
    this.bboxH,
  });

  factory Anomaly.fromRosMessage(String msg) {
    final parts = <String, String>{};
    for (final part in msg.split(',')) {
      final kv = part.split(':');
      if (kv.length == 2) parts[kv[0].trim()] = kv[1].trim();
    }
    return Anomaly(
      disease: parts['maladie'] ?? 'Unknown',
      stage: parts['stade'] ?? 'Unknown',
      confidence: double.tryParse(parts['conf'] ?? '0') ?? 0.0,
      timestamp: DateTime.now(),
      bboxX: int.tryParse(parts['x'] ?? ''),
      bboxY: int.tryParse(parts['y'] ?? ''),
      bboxW: int.tryParse(parts['w'] ?? ''),
      bboxH: int.tryParse(parts['h'] ?? ''),
    );
  }

  Color get stageColor {
    switch (stage.toLowerCase()) {
      case 'severe':
        return const Color(0xffef4444);
      case 'modéré':
      case 'modere':
      case 'moderate':
        return const Color(0xfff59e0b);
      default:
        return const Color(0xff10b981);
    }
  }
}

class HealthStatus {
  final String status;
  final double confidence;
  final DateTime timestamp;

  HealthStatus({
    required this.status,
    required this.confidence,
    required this.timestamp,
  });

  factory HealthStatus.fromRosMessage(String msg) {
    final parts = <String, String>{};
    for (final part in msg.split(',')) {
      final kv = part.split(':');
      if (kv.length == 2) parts[kv[0].trim()] = kv[1].trim();
    }
    return HealthStatus(
      status: parts['status'] ?? 'unknown',
      confidence: double.tryParse(parts['conf'] ?? '0') ?? 0.0,
      timestamp: DateTime.now(),
    );
  }

  bool get isHealthy => status.toLowerCase() == 'saine';
}

class OdomData {
  final double x;
  final double y;
  final double theta;
  final DateTime timestamp;

  OdomData({
    required this.x,
    required this.y,
    required this.theta,
    required this.timestamp,
  });
}

/// Unified camera frame for both raw (sensor_msgs/Image) and
/// compressed (sensor_msgs/CompressedImage) data.
class CameraFrame {
  /// Pixel width – 0 for compressed frames (not present in the message).
  final int width;

  /// Pixel height – 0 for compressed frames.
  final int height;

  /// Encoding string: e.g. "rgb8", "bgr8" for raw, "jpeg" / "png" for compressed.
  final String encoding;

  /// Raw pixel bytes for raw frames; JPEG/PNG bytes for compressed frames.
  final Uint8List bytes;

  /// True when [bytes] is a compressed image (JPEG/PNG) that Flutter can decode
  /// natively with Image.memory.  False means raw pixel data that needs
  /// manual RGBA conversion.
  final bool isCompressed;

  /// Monotonically increasing counter – increment on every new frame so the
  /// UI can detect a new frame via inequality instead of reference comparison.
  final int sequence;

  CameraFrame({
    required this.width,
    required this.height,
    required this.encoding,
    required this.bytes,
    required this.isCompressed,
    required this.sequence,
  });
}

// ── Service ───────────────────────────────────────────────────────────────────

class RosService extends ChangeNotifier {
  // ── Notifications ──────────────────────────────────────────────────────────
  static final FlutterLocalNotificationsPlugin _notifications =
      FlutterLocalNotificationsPlugin();
  static bool _notificationsInitialized = false;

  bool _pushNotificationsEnabled = true;
  bool get pushNotificationsEnabled => _pushNotificationsEnabled;
  void setPushNotifications(bool value) {
    _pushNotificationsEnabled = value;
    notifyListeners();
  }

  Future<void> _initNotifications() async {
    if (_notificationsInitialized) return;
    const androidSettings =
        AndroidInitializationSettings('@mipmap/ic_launcher');
    const iosSettings     = DarwinInitializationSettings();
    const linuxSettings   = LinuxInitializationSettings(defaultActionName: 'Open');
    const initSettings    = InitializationSettings(
      android: androidSettings,
      iOS:     iosSettings,
      linux:   linuxSettings,
    );
    await _notifications.initialize(settings: initSettings);
    _notificationsInitialized = true;
  }

  Future<void> _showSevereDiseaseNotification(Anomaly anomaly) async {
    if (!_pushNotificationsEnabled) return;
    const androidDetails = AndroidNotificationDetails(
      'severe_disease_channel',
      'Severe Disease Alerts',
      channelDescription: 'Alerts for severe disease detection',
      importance:        Importance.max,
      priority:          Priority.high,
      playSound:         true,
      enableVibration:   true,
      color:             Color(0xffef4444),
    );
    const iosDetails   = DarwinNotificationDetails(
      presentAlert: true,
      presentSound: true,
    );
    const linuxDetails = LinuxNotificationDetails();
    const details = NotificationDetails(
      android: androidDetails,
      iOS:     iosDetails,
      linux:   linuxDetails,
    );
    await _notifications.show(
      id:                  anomaly.hashCode & 0x7fffffff,
      title:               '⚠ Severe Disease Detected',
      body:                '${anomaly.disease} detected at '
                           '${(anomaly.confidence * 100).toStringAsFixed(0)}% confidence',
      notificationDetails: details,
    );
  }

  // ── WebSocket state ────────────────────────────────────────────────────────
  WebSocketChannel? _channel;
  StreamSubscription? _subscription;
  Timer? _reconnectTimer;

  String _wsUrl = 'ws://192.168.1.10:9090';
  bool _isConnected = false;
  bool _isConnecting = false;
  bool _autoReconnect = true;

  /// Last connection / parse error, shown in the Config screen.
  String? _lastError;

  List<Anomaly> _anomalies = [];
  HealthStatus? _healthStatus;
  OdomData _odomData = OdomData(x: 0, y: 0, theta: 0, timestamp: DateTime.now());

  // Per-line progress (L1–L8), 0.0 to 1.0
  final Map<String, double> _lineProgress = {
    for (int i = 1; i <= 8; i++) 'L$i': 0.0,
  };
  String _currentLine = 'L1';

  // Zone health percentages
  final Map<String, double> _zoneHealth = {
    'Zone A': 95.0,
    'Zone B': 87.0,
    'Zone C': 72.0,
    'Zone D': 91.0,
  };

  // Detection history per hour (last 8 hours) — starts empty, filled by real data
  final List<int> _detectionsPerHour = [0, 0, 0, 0, 0, 0, 0, 0];

  // Latest camera frame (compressed preferred, raw fallback)
  CameraFrame? _cameraFrame;

  // Topic subscription status
  final Map<String, bool> _topicStatus = {
    '/anomalies':            false,
    '/sante':                false,
    '/odom':                 false,
    '/image_raw/compressed': false,
  };

  RosService() {
    _initNotifications();
  }

  // ── Getters ────────────────────────────────────────────────────────────────

  String   get wsUrl              => _wsUrl;
  bool     get isConnected        => _isConnected;
  bool     get isConnecting       => _isConnecting;
  bool     get autoReconnect      => _autoReconnect;
  String?  get lastError          => _lastError;
  List<Anomaly>       get anomalies         => List.unmodifiable(_anomalies);
  HealthStatus?       get healthStatus      => _healthStatus;
  OdomData            get odomData          => _odomData;
  Map<String, double> get lineProgress      => Map.unmodifiable(_lineProgress);
  String              get currentLine       => _currentLine;
  Map<String, double> get zoneHealth        => Map.unmodifiable(_zoneHealth);
  List<int>           get detectionsPerHour => List.unmodifiable(_detectionsPerHour);
  Map<String, bool>   get topicStatus       => Map.unmodifiable(_topicStatus);
  CameraFrame?        get cameraFrame       => _cameraFrame;

  // ── Configuration ──────────────────────────────────────────────────────────

  void updateWsUrl(String ip, String port) {
    final cleanIp   = ip.trim();
    final cleanPort = port.trim();
    if (cleanIp.isEmpty || cleanPort.isEmpty) {
      debugPrint('updateWsUrl: IP or port empty, keeping current URL');
      return;
    }
    _wsUrl = 'ws://$cleanIp:$cleanPort';
    debugPrint('WebSocket URL updated to: $_wsUrl');
    notifyListeners();
  }

  void setAutoReconnect(bool value) {
    _autoReconnect = value;
    if (!value) {
      _reconnectTimer?.cancel();
      _reconnectTimer = null;
    } else if (!_isConnected && !_isConnecting) {
      _startReconnectTimer();
    }
    notifyListeners();
  }

  // ── Connection ─────────────────────────────────────────────────────────────

  Future<void> connect() async {
    if (_isConnected || _isConnecting) return;
    _isConnecting = true;
    _lastError = null;
    notifyListeners();

    try {
      debugPrint('Connecting to: $_wsUrl');
      _channel = WebSocketChannel.connect(Uri.parse(_wsUrl));

      // 6-second connection timeout
      await _channel!.ready.timeout(const Duration(seconds: 6));

      _isConnected = true;
      _isConnecting = false;
      _reconnectTimer?.cancel();
      _reconnectTimer = null;

      _subscribeToTopics();
      _listenToMessages();
    } catch (e) {
      _isConnected = false;
      _isConnecting = false;
      _lastError = e.toString();
      _channel = null;
      debugPrint('ROS connection error: $e');
      if (_autoReconnect) _startReconnectTimer();
    }

    notifyListeners();
  }

  void _startReconnectTimer() {
    _reconnectTimer?.cancel();
    _reconnectTimer = Timer.periodic(const Duration(seconds: 3), (_) async {
      if (!_autoReconnect || _isConnected || _isConnecting) return;
      await connect();
    });
  }

  void _subscribeToTopics() {
    final topics = [
      {'topic': '/anomalies', 'type': 'std_msgs/String'},
      {'topic': '/sante',     'type': 'std_msgs/String'},
      {'topic': '/odom',      'type': 'nav_msgs/Odometry'},
      // Compressed video: much lighter over WebSocket (~15 fps, 1 frame buffer)
      {
        'topic':         '/image_raw/compressed',
        'type':          'sensor_msgs/CompressedImage',
        'throttle_rate': 66,   // ms between frames ≈ 15 fps
        'queue_length':  1,
      },
    ];

    for (final t in topics) {
      _channel!.sink.add(jsonEncode({
        'op':    'subscribe',
        'topic': t['topic'],
        'type':  t['type'],
        if (t['throttle_rate'] != null) 'throttle_rate': t['throttle_rate'],
        if (t['queue_length']  != null) 'queue_length':  t['queue_length'],
      }));
    }
  }

  void _listenToMessages() {
    _subscription = _channel!.stream.listen(
      (data) {
        try {
          final json = jsonDecode(data as String) as Map<String, dynamic>;
          final topic = json['topic'] as String?;
          final msg   = json['msg'];

          if (topic == null || msg == null) return;

          _topicStatus[topic] = true;

          switch (topic) {
            case '/anomalies':
              _handleAnomaly(msg);
            case '/sante':
              _handleHealth(msg);
            case '/odom':
              _handleOdom(msg);
            case '/image_raw/compressed':
              _handleCompressedImage(msg);
          }

          notifyListeners();
        } catch (e) {
          debugPrint('Parse error: $e');
        }
      },
      onDone: _onDisconnect,
      onError: (e) {
        _lastError = e.toString();
        debugPrint('WebSocket error: $e');
        _onDisconnect();
      },
    );
  }

  // ── Message handlers ───────────────────────────────────────────────────────

  void _handleAnomaly(dynamic msg) {
    final data = msg is Map ? msg['data'] as String? : msg.toString();
    if (data == null) return;

    final anomaly = Anomaly.fromRosMessage(data);
    _anomalies.insert(0, anomaly);
    if (_anomalies.length > 50) _anomalies = _anomalies.take(50).toList();

    _detectionsPerHour[_detectionsPerHour.length - 1]++;

    if (anomaly.stage.toLowerCase() == 'severe') {
      final zone = _zoneHealth.keys.toList()[_anomalies.length % 4];
      _zoneHealth[zone] = (_zoneHealth[zone]! - 2.0).clamp(0.0, 100.0);
      _showSevereDiseaseNotification(anomaly);
      SystemSound.play(SystemSoundType.alert);
    }
  }

  void _handleHealth(dynamic msg) {
    final data = msg is Map ? msg['data'] as String? : msg.toString();
    if (data == null) return;
    _healthStatus = HealthStatus.fromRosMessage(data);
  }

  void _handleOdom(dynamic msg) {
    if (msg is! Map) return;

    double x = 0, y = 0, theta = 0;

    try {
      final pose = msg['pose']?['pose'];
      if (pose != null) {
        x = (pose['position']?['x'] as num?)?.toDouble() ?? 0;
        y = (pose['position']?['y'] as num?)?.toDouble() ?? 0;

        // Correct yaw extraction from quaternion using dart:math.atan2
        final q = pose['orientation'];
        if (q != null) {
          final qx = (q['x'] as num?)?.toDouble() ?? 0;
          final qy = (q['y'] as num?)?.toDouble() ?? 0;
          final qz = (q['z'] as num?)?.toDouble() ?? 0;
          final qw = (q['w'] as num?)?.toDouble() ?? 1;
          final siny = 2 * (qw * qz + qx * qy);
          final cosy = 1 - 2 * (qy * qy + qz * qz);
          theta = math.atan2(siny, cosy);
        }
      }
    } catch (_) {}

    _odomData = OdomData(x: x, y: y, theta: theta, timestamp: DateTime.now());

    final lineIndex = (x / 1.0).clamp(0, 7).floor();
    _currentLine = 'L${lineIndex + 1}';
    final progressInLine = (x % 1.0).clamp(0.0, 1.0);

    for (int i = 0; i < lineIndex; i++) {
      _lineProgress['L${i + 1}'] = 1.0;
    }
    _lineProgress['L${lineIndex + 1}'] = progressInLine;
  }

  /// Handles sensor_msgs/CompressedImage (JPEG/PNG base64).
  void _handleCompressedImage(dynamic msg) {
    if (msg is! Map) return;
    final data   = msg['data']   as String?;
    final format = msg['format'] as String? ?? 'jpeg';
    if (data == null || data.isEmpty) return;
    try {
      _cameraFrame = CameraFrame(
        width:        0,  // not present in CompressedImage
        height:       0,
        encoding:     format,
        bytes:        base64Decode(data),
        isCompressed: true,
        sequence:     (_cameraFrame?.sequence ?? 0) + 1,
      );
    } catch (_) {}
  }

  // ── Publishing ─────────────────────────────────────────────────────────────

  /// Publish a geometry_msgs/Twist to /cmd_vel to drive the robot.
  void publishCmdVel(double linearX, double angularZ) {
    if (!_isConnected || _channel == null) return;
    _channel!.sink.add(jsonEncode({
      'op':    'publish',
      'topic': '/cmd_vel',
      'type':  'geometry_msgs/Twist',
      'msg': {
        'linear':  {'x': linearX, 'y': 0.0, 'z': 0.0},
        'angular': {'x': 0.0, 'y': 0.0, 'z': angularZ},
      },
    }));
  }

  // ── Disconnect / cleanup ───────────────────────────────────────────────────

  void _onDisconnect() {
    _isConnected = false;
    _subscription?.cancel();
    _subscription = null;
    _channel = null;
    _cameraFrame = null;
    for (final key in _topicStatus.keys) {
      _topicStatus[key] = false;
    }
    if (_autoReconnect) _startReconnectTimer();
    notifyListeners();
  }

  void disconnect() {
    _autoReconnect = false; // don't auto-reconnect after explicit disconnect
    _reconnectTimer?.cancel();
    _reconnectTimer = null;
    _channel?.sink.close(status.goingAway);
    _isConnected  = false;
    _isConnecting = false;
    _subscription?.cancel();
    _subscription = null;
    _channel = null;
    _cameraFrame = null;
    for (final key in _topicStatus.keys) {
      _topicStatus[key] = false;
    }
    notifyListeners();
  }

  // Demo mode disabled — app shows only real ROS2 data.
  void simulateData() {}

  @override
  void dispose() {
    _reconnectTimer?.cancel();
    _subscription?.cancel();
    _channel?.sink.close(status.goingAway);
    super.dispose();
  }
}
