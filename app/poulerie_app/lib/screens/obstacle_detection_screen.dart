import 'dart:io';

import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:path_provider/path_provider.dart';
import 'package:provider/provider.dart';

import '../main.dart';
import '../services/api_service.dart';
import '../widgets/app_background.dart';
import '../services/ros_service.dart';

class ObstacleDetectionScreen extends StatefulWidget {
  const ObstacleDetectionScreen({super.key});

  @override
  State<ObstacleDetectionScreen> createState() =>
      _ObstacleDetectionScreenState();
}

class _ObstacleDetectionScreenState extends State<ObstacleDetectionScreen> {
  bool _isAnalyzing = false;
  int  _lastDetectionSeq = 0;
  final FlutterLocalNotificationsPlugin _notifications =
      FlutterLocalNotificationsPlugin();

  @override
  void initState() {
    super.initState();
    _initNotifications();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _lastDetectionSeq = context.read<RosService>().detectionRequestSeq;
      context.read<RosService>().addListener(_onRosChanged);
    });
  }

  void _onRosChanged() {
    final ros = context.read<RosService>();
    if (ros.detectionRequestSeq != _lastDetectionSeq) {
      _lastDetectionSeq = ros.detectionRequestSeq;
      if (!_isAnalyzing && ros.cameraFrame != null) {
        _captureAndAnalyze();
      }
    }
  }

  @override
  void dispose() {
    context.read<RosService>().removeListener(_onRosChanged);
    super.dispose();
  }

  Future<void> _initNotifications() async {
    const androidInit = AndroidInitializationSettings('@mipmap/ic_launcher');
    const iosInit = DarwinInitializationSettings(
      requestAlertPermission: true,
      requestBadgePermission: true,
      requestSoundPermission: true,
    );
    const linuxInit = LinuxInitializationSettings(defaultActionName: 'Open');

    const initSettings = InitializationSettings(
      android: androidInit,
      iOS: iosInit,
      linux: linuxInit,
    );
    await _notifications.initialize(settings: initSettings);
  }

  String _translateAction(String? action) {
    switch (action) {
      case 'AVANCER':
        return 'MOVE FORWARD';
      case 'GAUCHE':
        return 'TURN LEFT';
      case 'DROITE':
        return 'TURN RIGHT';
      case 'RECULER':
        return 'MOVE BACKWARD';
      case 'STOP':
        return 'STOP';
      default:
        return action ?? 'UNKNOWN';
    }
  }

  Future<void> _showDetectionNotification(Map<String, dynamic> result) async {
    final total = result['total_obstacles'] ?? 0;
    final action = _translateAction(result['action']?.toString());

    final detectedItems = <String>[];

    // Group YOLO detections by name
    final yoloGroups = <String, int>{};
    for (final obj in (result['yolo_detections'] as List? ?? [])) {
      final name = obj['nom']?.toString() ?? 'unknown';
      yoloGroups[name] = (yoloGroups[name] ?? 0) + 1;
    }
    yoloGroups.forEach((name, count) {
      detectedItems.add('$name ($count)');
    });

    // Add Claude detections (already grouped with "nombre" field)
    for (final obs in (result['claude_detections'] as List? ?? [])) {
      final name = obs['nom']?.toString() ?? 'unknown';
      final count = obs['nombre'] ?? 1;
      detectedItems.add('$name ($count)');
    }

    final detectedStr = detectedItems.isEmpty
        ? 'No specific objects'
        : detectedItems.join(', ');
    final body =
        '$total obstacles detected — Action: $action\nDetected: $detectedStr';

    const androidDetails = AndroidNotificationDetails(
      'poulbot_detection',
      'PoulBot Detection',
      channelDescription: 'Obstacle detection notifications',
      importance: Importance.high,
      priority: Priority.high,
      styleInformation: BigTextStyleInformation(''),
    );

    const notifDetails = NotificationDetails(
      android: androidDetails,
      iOS: DarwinNotificationDetails(),
      linux: LinuxNotificationDetails(),
    );

    await _notifications.show(
      id: DateTime.now().millisecondsSinceEpoch ~/ 1000,
      title: '🐔 PoulBot Detection',
      body: body,
      notificationDetails: notifDetails,
    );
  }

  Future<void> _captureAndAnalyze() async {
    final ros = context.read<RosService>();
    final frame = ros.cameraFrame;
    if (frame == null) return;

    setState(() => _isAnalyzing = true);
    try {
      final dir = await getTemporaryDirectory();
      final file = File(
          '${dir.path}/capture_${DateTime.now().millisecondsSinceEpoch}.jpg');
      await file.writeAsBytes(frame.bytes);

      // Send frame to backend cache (RosService already does this every 3s,
      // but we ensure the latest frame is cached right before detection)
      try {
        final cacheReq = http.MultipartRequest(
          'POST',
          Uri.parse('http://127.0.0.1:5000/camera/frame'),
        );
        cacheReq.files.add(await http.MultipartFile.fromPath('image', file.path));
        final streamed = await cacheReq.send().timeout(const Duration(seconds: 5));
        await streamed.stream.drain<void>();
      } catch (_) {}

      final result = await ApiService.detectObstacles(file);

      if (result != null && mounted) {
        // Store results in shared state so the Agent can read them
        context.read<RosService>().setLastObstacles(result);
        await _showDetectionNotification(result);
      }

      try {
        await file.delete();
      } catch (_) {}
    } finally {
      if (mounted) setState(() => _isAnalyzing = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.transparent,
      appBar: gradientAppBar(title: 'Obstacle Detection'),
      body: AppBackground(
        child: Column(
          children: [
            // ── Live ROS2 camera (top) ──────────────────────────────
            Expanded(
              child: Consumer<RosService>(
                builder: (context, ros, _) {
                  final frame = ros.cameraFrame;
                  if (frame == null) {
                    return const Center(
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          Icon(Icons.videocam_off,
                              size: 64, color: Colors.grey),
                          SizedBox(height: 12),
                          Text(
                            'Connecting to ROS2 camera...',
                            style: TextStyle(color: Colors.grey),
                          ),
                          SizedBox(height: 4),
                          Text(
                            '/image_raw/compressed',
                            style: TextStyle(
                              color: Colors.grey,
                              fontSize: 11,
                              fontFamily: 'monospace',
                            ),
                          ),
                        ],
                      ),
                    );
                  }
                  return Center(
                    child: Image.memory(
                      frame.bytes,
                      fit: BoxFit.contain,
                      gaplessPlayback: true,
                    ),
                  );
                },
              ),
            ),

            // ── Capture button (bottom) ───────────────────────────────
            Consumer<RosService>(
              builder: (context, ros, _) {
                final canCapture = ros.cameraFrame != null && !_isAnalyzing;
                return Padding(
                  padding: const EdgeInsets.all(16),
                  child: Container(
                    width: double.infinity,
                    height: 56,
                    decoration: BoxDecoration(
                      gradient: canCapture
                          ? AppColors.headerGradient
                          : null,
                      color: canCapture ? null : Colors.grey[300],
                      borderRadius: BorderRadius.circular(12),
                      boxShadow: canCapture
                          ? [
                              BoxShadow(
                                color: AppColors.accent.withAlpha(80),
                                blurRadius: 8,
                                offset: const Offset(0, 3),
                              )
                            ]
                          : null,
                    ),
                    child: ElevatedButton.icon(
                      onPressed: canCapture ? _captureAndAnalyze : null,
                      icon: _isAnalyzing
                          ? const SizedBox(
                              width: 20,
                              height: 20,
                              child: CircularProgressIndicator(
                                strokeWidth: 2,
                                color: Colors.white,
                              ),
                            )
                          : const Icon(Icons.camera_alt_rounded, size: 24),
                      label: Text(
                        _isAnalyzing
                            ? 'Analyzing...'
                            : 'CAPTURE & ANALYZE',
                        style: const TextStyle(
                            fontWeight: FontWeight.bold, fontSize: 15),
                      ),
                      style: ElevatedButton.styleFrom(
                        backgroundColor: Colors.transparent,
                        disabledBackgroundColor: Colors.transparent,
                        shadowColor: Colors.transparent,
                        foregroundColor: Colors.white,
                        disabledForegroundColor: Colors.grey[600],
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(12),
                        ),
                      ),
                    ),
                  ),
                );
              },
            ),
          ],
        ),
      ),
    );
  }
}
