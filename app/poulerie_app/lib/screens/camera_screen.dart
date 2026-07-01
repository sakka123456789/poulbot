// TODO: Si le backend ROS2 est mis à jour pour inclure
// les coordonnées de bounding box dans le topic /anomalies
// (format: "maladie:X, stade:Y, conf:Z, x:120, y:80, w:200, h:180"),
// parser ces champs dans Anomaly.fromRosMessage() et
// dessiner la vraie box à l'emplacement détecté.
import 'dart:async';
import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../main.dart';
import '../widgets/app_background.dart';
import '../services/ros_service.dart';

class CameraScreen extends StatefulWidget {
  const CameraScreen({super.key});

  @override
  State<CameraScreen> createState() => _CameraScreenState();
}

class _CameraScreenState extends State<CameraScreen>
    with TickerProviderStateMixin {
  late AnimationController _scanController;
  late AnimationController _pulseController;
  bool _showOverlay = true;
  bool _recording   = false;

  @override
  void initState() {
    super.initState();
    _scanController = AnimationController(
      vsync: this,
      duration: const Duration(seconds: 3),
    )..repeat();
    _pulseController = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1200),
    )..repeat(reverse: true);
  }

  @override
  void dispose() {
    _scanController.dispose();
    _pulseController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.transparent,
      appBar: gradientAppBar(
        title: 'Anomalies Detection',
        actions: [
          IconButton(
            icon: Icon(
              _showOverlay ? Icons.layers_rounded : Icons.layers_clear_rounded,
              color: Colors.white,
            ),
            onPressed: () => setState(() => _showOverlay = !_showOverlay),
            tooltip: 'Toggle overlay',
          ),
          IconButton(
            icon: Icon(
              _recording
                  ? Icons.stop_circle_rounded
                  : Icons.fiber_manual_record_rounded,
              color: _recording ? AppColors.alertRed : Colors.white70,
            ),
            onPressed: () => setState(() => _recording = !_recording),
          ),
        ],
      ),
      body: AppBackground(child: Consumer<RosService>(
        builder: (context, ros, _) {
          return Column(
            children: [
              Expanded(
                flex: 3,
                child: _CameraFeed(
                  ros: ros,
                  showOverlay: _showOverlay,
                  scanController: _scanController,
                  pulseController: _pulseController,
                  recording: _recording,
                ),
              ),
              Expanded(
                flex: 2,
                child: _BottomPanel(ros: ros),
              ),
            ],
          );
        },
      ),
      ),
    );
  }
}

// ── Camera feed ───────────────────────────────────────────────────────────────

class _CameraFeed extends StatelessWidget {
  final RosService ros;
  final bool showOverlay;
  final AnimationController scanController;
  final AnimationController pulseController;
  final bool recording;

  const _CameraFeed({
    required this.ros,
    required this.showOverlay,
    required this.scanController,
    required this.pulseController,
    required this.recording,
  });

  @override
  Widget build(BuildContext context) {
    final frame = ros.cameraFrame;

    return Stack(
      fit: StackFit.expand,
      children: [
        frame != null
            ? _CameraFrameDisplay(frame: frame)
            : const _CameraPlaceholder(),

        if (showOverlay && ros.showAnomalyOverlay && frame != null && ros.anomalies.isNotEmpty)
          Positioned(
            top: 12,
            left: 12,
            right: 12,
            child: _DetectionBanner(anomaly: ros.anomalies.first),
          ),

        if (showOverlay && frame != null)
          AnimatedBuilder(
            animation: scanController,
            builder: (context, _) => CustomPaint(
              painter: _ScanLinePainter(scanController.value),
            ),
          ),

        if (frame != null) const _HudCorners(),

        if (recording)
          Positioned(
            top: 12,
            right: 12,
            child: AnimatedBuilder(
              animation: pulseController,
              builder: (context, _) => Row(
                children: [
                  Container(
                    width: 10,
                    height: 10,
                    decoration: BoxDecoration(
                      color: AppColors.alertRed
                          .withAlpha((pulseController.value * 255).toInt()),
                      shape: BoxShape.circle,
                    ),
                  ),
                  const SizedBox(width: 4),
                  const Text('REC',
                      style: TextStyle(
                          color: AppColors.alertRed,
                          fontSize: 12,
                          fontWeight: FontWeight.bold)),
                ],
              ),
            ),
          ),

        Positioned(
          bottom: 0,
          left: 0,
          right: 0,
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
            color: Colors.black.withAlpha(150),
            child: Row(
              children: [
                Icon(
                  Icons.circle,
                  color: frame != null
                      ? AppColors.accent
                      : AppColors.textSecondary,
                  size: 8,
                ),
                const SizedBox(width: 6),
                Text(
                  frame != null ? 'LIVE' : 'WAITING',
                  style: TextStyle(
                    color: frame != null
                        ? AppColors.accent
                        : AppColors.textSecondary,
                    fontSize: 11,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(width: 16),
                Text(
                  _frameLabel(frame),
                  style: const TextStyle(
                      color: AppColors.textSecondary, fontSize: 10),
                ),
                const Spacer(),
                Text(
                  frame == null
                      ? 'YOLOv8s | WAITING'
                      : (ros.showAnomalyOverlay && ros.anomalies.isNotEmpty)
                          ? 'YOLOv8s | DETECTION'
                          : 'YOLOv8s | LIVE',
                  style: TextStyle(
                    color: frame == null
                        ? AppColors.textSecondary
                        : (ros.showAnomalyOverlay && ros.anomalies.isNotEmpty)
                            ? AppColors.alertOrange
                            : AppColors.textSecondary,
                    fontSize: 10,
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  String _frameLabel(CameraFrame? frame) {
    if (frame == null) return 'ws://127.0.0.1:9090';
    if (frame.isCompressed) return '${frame.encoding.toUpperCase()} compressed';
    return '${frame.width}×${frame.height} ${frame.encoding}';
  }
}

// ── Frame display ─────────────────────────────────────────────────────────────

class _CameraFrameDisplay extends StatefulWidget {
  final CameraFrame frame;
  const _CameraFrameDisplay({required this.frame});

  @override
  State<_CameraFrameDisplay> createState() => _CameraFrameDisplayState();
}

class _CameraFrameDisplayState extends State<_CameraFrameDisplay> {
  ui.Image? _uiImage;
  bool _converting = false;

  @override
  void initState() {
    super.initState();
    if (!widget.frame.isCompressed) _convert(widget.frame);
  }

  @override
  void didUpdateWidget(_CameraFrameDisplay old) {
    super.didUpdateWidget(old);
    if (widget.frame.sequence == old.frame.sequence) return;
    if (widget.frame.isCompressed) return;
    if (!_converting) _convert(widget.frame);
  }

  Future<void> _convert(CameraFrame frame) async {
    _converting = true;
    try {
      final rgba = _toRgba(frame);
      final completer = Completer<ui.Image>();
      ui.decodeImageFromPixels(
        rgba, frame.width, frame.height, ui.PixelFormat.rgba8888,
        (img) => completer.complete(img),
      );
      final img = await completer.future;
      if (mounted) {
        setState(() {
          _uiImage?.dispose();
          _uiImage = img;
        });
      } else {
        img.dispose();
      }
    } finally {
      _converting = false;
    }
  }

  Uint8List _toRgba(CameraFrame f) {
    final src    = f.bytes;
    final pixels = f.width * f.height;
    switch (f.encoding) {
      case 'rgb8':
        final dst = Uint8List(pixels * 4);
        for (int i = 0; i < pixels; i++) {
          dst[i*4]   = src[i*3];     dst[i*4+1] = src[i*3+1];
          dst[i*4+2] = src[i*3+2];  dst[i*4+3] = 255;
        }
        return dst;
      case 'bgr8':
        final dst = Uint8List(pixels * 4);
        for (int i = 0; i < pixels; i++) {
          dst[i*4]   = src[i*3+2];  dst[i*4+1] = src[i*3+1];
          dst[i*4+2] = src[i*3];    dst[i*4+3] = 255;
        }
        return dst;
      case 'rgba8': return src;
      case 'bgra8':
        final dst = Uint8List(pixels * 4);
        for (int i = 0; i < pixels; i++) {
          dst[i*4]   = src[i*4+2];  dst[i*4+1] = src[i*4+1];
          dst[i*4+2] = src[i*4];    dst[i*4+3] = src[i*4+3];
        }
        return dst;
      case 'mono8':
        final dst = Uint8List(pixels * 4);
        for (int i = 0; i < pixels; i++) {
          dst[i*4]   = src[i]; dst[i*4+1] = src[i];
          dst[i*4+2] = src[i]; dst[i*4+3] = 255;
        }
        return dst;
      default: return src;
    }
  }

  @override
  void dispose() {
    _uiImage?.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (widget.frame.isCompressed) {
      return Image.memory(
        widget.frame.bytes,
        gaplessPlayback: true,
        fit: BoxFit.cover,
        width: double.infinity,
        height: double.infinity,
      );
    }
    if (_uiImage == null) return const SizedBox.shrink();
    return RawImage(image: _uiImage, fit: BoxFit.cover);
  }
}

// ── Placeholder ───────────────────────────────────────────────────────────────

class _CameraPlaceholder extends StatelessWidget {
  const _CameraPlaceholder();

  @override
  Widget build(BuildContext context) {
    return const Column(
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        Icon(Icons.videocam_off_rounded, color: Colors.white54, size: 64),
        SizedBox(height: 18),
        Text(
          'Waiting for ROS2 camera feed...',
          style: TextStyle(
            color: Colors.white70,
            fontSize: 13,
            fontWeight: FontWeight.w500,
          ),
        ),
        SizedBox(height: 8),
        Text('/image_raw/compressed',
            style: TextStyle(
                color: Colors.white54,
                fontSize: 10,
                fontFamily: 'monospace')),
        SizedBox(height: 4),
        Text('ws://127.0.0.1:9090',
            style: TextStyle(
                color: Colors.white54,
                fontSize: 10,
                fontFamily: 'monospace')),
      ],
    );
  }
}

// ── Detection banner (replaces the fictional bounding-box overlay) ────────────

class _DetectionBanner extends StatefulWidget {
  final Anomaly anomaly;
  const _DetectionBanner({required this.anomaly});

  @override
  State<_DetectionBanner> createState() => _DetectionBannerState();
}

class _DetectionBannerState extends State<_DetectionBanner>
    with SingleTickerProviderStateMixin {
  late AnimationController _pulseController;
  late Animation<double>   _opacityAnim;
  late Animation<double>   _scaleAnim;

  @override
  void initState() {
    super.initState();
    _pulseController = AnimationController(
      vsync:    this,
      duration: const Duration(milliseconds: 800),
    )..repeat(reverse: true);
    _opacityAnim = Tween<double>(begin: 0.6, end: 1.0)
        .animate(CurvedAnimation(parent: _pulseController, curve: Curves.easeInOut));
    _scaleAnim = Tween<double>(begin: 1.0, end: 1.02)
        .animate(CurvedAnimation(parent: _pulseController, curve: Curves.easeInOut));
  }

  @override
  void dispose() {
    _pulseController.dispose();
    super.dispose();
  }

  Color get _bgColor {
    switch (widget.anomaly.stage.toLowerCase()) {
      case 'severe':
        return AppColors.alertRed;
      case 'modéré':
      case 'modere':
      case 'moderate':
        return AppColors.alertOrange;
      default:
        return AppColors.accent;
    }
  }

  bool get _isSevere =>
      widget.anomaly.stage.toLowerCase() == 'severe';

  @override
  Widget build(BuildContext context) {
    final bg      = _bgColor;
    final content = Container(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
      decoration: BoxDecoration(
        color: bg.withAlpha(210),
        borderRadius: BorderRadius.circular(10),
        boxShadow: const [
          BoxShadow(color: Colors.black26, blurRadius: 8, offset: Offset(0, 2)),
        ],
      ),
      child: Row(
        children: [
          const Icon(Icons.coronavirus_rounded, color: Colors.white, size: 22),
          const SizedBox(width: 12),
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              const Text('⚠ Disease detected',
                  style: TextStyle(
                      color: Colors.white,
                      fontSize: 11,
                      fontWeight: FontWeight.bold)),
              Text(widget.anomaly.disease,
                  style: const TextStyle(
                      color: Colors.white,
                      fontSize: 16,
                      fontWeight: FontWeight.bold)),
            ],
          ),
          const Spacer(),
          Column(
            crossAxisAlignment: CrossAxisAlignment.end,
            mainAxisSize: MainAxisSize.min,
            children: [
              Text('${(widget.anomaly.confidence * 100).toStringAsFixed(0)}%',
                  style: const TextStyle(
                      color: Colors.white,
                      fontSize: 20,
                      fontWeight: FontWeight.bold)),
              const Text('confidence',
                  style: TextStyle(color: Colors.white70, fontSize: 10)),
            ],
          ),
        ],
      ),
    );

    if (!_isSevere) return content;

    return AnimatedBuilder(
      animation: _pulseController,
      builder: (context, child) => Opacity(
        opacity: _opacityAnim.value,
        child: Transform.scale(
          scale: _scaleAnim.value,
          child: child,
        ),
      ),
      child: content,
    );
  }
}

class _ScanLinePainter extends CustomPainter {
  final double progress;
  _ScanLinePainter(this.progress);

  @override
  void paint(Canvas canvas, Size size) {
    final y = size.height * progress;
    canvas.drawLine(
      Offset(0, y), Offset(size.width, y),
      Paint()
        ..shader = LinearGradient(colors: [
          Colors.transparent,
          const Color(0xff10b981).withAlpha(100),
          Colors.transparent,
        ]).createShader(Rect.fromLTWH(0, y - 2, size.width, 4))
        ..strokeWidth = 2,
    );
  }

  @override
  bool shouldRepaint(_ScanLinePainter old) => old.progress != progress;
}

class _HudCorners extends StatelessWidget {
  const _HudCorners();

  @override
  Widget build(BuildContext context) {
    return Stack(
      fit: StackFit.expand,
      children: [
        Positioned(top: 8,     left: 8,  child: _Corner(true,  true)),
        Positioned(top: 8,     right: 8, child: _Corner(true,  false)),
        Positioned(bottom: 28, left: 8,  child: _Corner(false, true)),
        Positioned(bottom: 28, right: 8, child: _Corner(false, false)),
      ],
    );
  }
}

class _Corner extends StatelessWidget {
  final bool top, left;
  const _Corner(this.top, this.left);
  @override
  Widget build(BuildContext context) =>
      CustomPaint(size: const Size(16, 16), painter: _CornerPainter(top, left));
}

class _CornerPainter extends CustomPainter {
  final bool top, left;
  _CornerPainter(this.top, this.left);

  @override
  void paint(Canvas canvas, Size size) {
    final p  = Paint()..color = AppColors.accent..strokeWidth = 2..style = PaintingStyle.stroke;
    final x  = left ? 0.0 : size.width;
    final y  = top  ? 0.0 : size.height;
    final dx = left ? size.width  : -size.width;
    final dy = top  ? size.height : -size.height;
    canvas.drawLine(Offset(x, y), Offset(x+dx, y), p);
    canvas.drawLine(Offset(x, y), Offset(x, y+dy), p);
  }

  @override
  bool shouldRepaint(_) => false;
}

// ── Bottom panel ──────────────────────────────────────────────────────────────

class _BottomPanel extends StatelessWidget {
  final RosService ros;
  const _BottomPanel({required this.ros});

  @override
  Widget build(BuildContext context) {
    return SingleChildScrollView(
      padding: const EdgeInsets.all(12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('Line Progress',
              style: TextStyle(
                  color: Colors.white,
                  fontWeight: FontWeight.bold,
                  fontSize: 13)),
          const SizedBox(height: 10),
          if (ros.totalLines == 0)
            const Center(
              child: Padding(
                padding: EdgeInsets.symmetric(vertical: 16),
                child: Text(
                  'Configure lines in Robot screen',
                  style: TextStyle(color: Colors.white54, fontSize: 12),
                ),
              ),
            )
          else
            GridView.builder(
              shrinkWrap: true,
              physics: const NeverScrollableScrollPhysics(),
              gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                crossAxisCount: 4,
                mainAxisSpacing: 6,
                crossAxisSpacing: 6,
                childAspectRatio: 2.2,
              ),
              itemCount: ros.totalLines,
              itemBuilder: (_, i) {
                final key       = 'L${i + 1}';
                final progress  = ros.lineProgress[key] ?? 0.0;
                final isCurrent = key == ros.currentLine;
                // Alternate feeder (orange) / drinker (blue) — same logic as painter
                int fi = 0, di = 0;
                bool isFeeder = false;
                for (int j = 0; j <= i; j++) {
                  isFeeder = fi < ros.feederCount &&
                      (di >= ros.drinkerCount || fi <= di);
                  if (isFeeder) { fi++; } else { di++; }
                }
                final lineColor = isFeeder
                    ? const Color(0xFFEF9F27)
                    : const Color(0xFF378ADD);
                return _LineChip(
                    label: key,
                    progress: progress,
                    isCurrent: isCurrent,
                    color: lineColor);
              },
            ),
          const SizedBox(height: 10),
          if (ros.showAnomalyOverlay && ros.anomalies.isNotEmpty && ros.cameraFrame != null) ...[
            const Text('Latest AI Detection',
                style: TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.bold,
                    fontSize: 13)),
            const SizedBox(height: 6),
            _DiagnosisCard(ros.anomalies.first),
          ] else if (ros.cameraFrame == null) ...[
            const SizedBox(height: 4),
            Text(
              'Waiting for video feed for AI analysis',
              style: TextStyle(
                  color: AppColors.textSecondary.withAlpha(180),
                  fontSize: 12,
                  fontStyle: FontStyle.italic),
            ),
          ],
        ],
      ),
    );
  }
}

class _LineChip extends StatelessWidget {
  final String label;
  final double progress;
  final bool isCurrent;
  final Color color;

  const _LineChip({
      required this.label,
      required this.progress,
      required this.isCurrent,
      this.color = const Color(0xFF10b981)});

  @override
  Widget build(BuildContext context) {
    final decoration = isCurrent
        ? AppColors.gradientCardDecoration(gradient: AppColors.cardGradientDark)
            .copyWith(border: Border.all(color: Colors.white.withAlpha(160), width: 2))
        : AppColors.gradientCardDecoration(gradient: AppColors.cardGradientLight);

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
      decoration: decoration,
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(label,
                  style: const TextStyle(
                      color: Colors.white,
                      fontSize: 11,
                      fontWeight: FontWeight.bold)),
              Text('${(progress * 100).toInt()}%',
                  style: TextStyle(
                      color: Colors.white.withAlpha(220), fontSize: 9,
                      fontWeight: FontWeight.w600)),
            ],
          ),
          const SizedBox(height: 3),
          ClipRRect(
            borderRadius: BorderRadius.circular(2),
            child: LinearProgressIndicator(
              value: progress,
              backgroundColor: Colors.white.withAlpha(60),
              valueColor: AlwaysStoppedAnimation(color),
              minHeight: 7,
            ),
          ),
        ],
      ),
    );
  }
}

class _DiagnosisCard extends StatelessWidget {
  final Anomaly anomaly;
  const _DiagnosisCard(this.anomaly);

  Color get _color {
    switch (anomaly.stage.toLowerCase()) {
      case 'severe':  return AppColors.alertRed;
      case 'modéré':
      case 'modere':
      case 'moderate':  return AppColors.alertOrange;
      default:        return AppColors.accent;
    }
  }

  @override
  Widget build(BuildContext context) {
    final color = _color;
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: AppColors.gradientCardDecoration(
          gradient: AppColors.cardGradientMedium),
      child: Row(
        children: [
          const Icon(Icons.biotech_rounded, color: Colors.white, size: 24),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('Diagnosis',
                    style: TextStyle(
                        color: Colors.white,
                        fontWeight: FontWeight.bold)),
                Text('Stage: ${anomaly.stage}',
                    style: TextStyle(
                        color: Colors.white.withAlpha(220),
                        fontSize: 12,
                        fontWeight: FontWeight.w600)),
              ],
            ),
          ),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
            decoration: BoxDecoration(
              color: Colors.white.withAlpha(60),
              borderRadius: BorderRadius.circular(8),
            ),
            child: Text(
              anomaly.disease,
              style: TextStyle(
                  color: color,
                  fontWeight: FontWeight.bold,
                  fontSize: 13),
            ),
          ),
          const SizedBox(width: 8),
          Column(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              Text('${(anomaly.confidence * 100).toStringAsFixed(1)}%',
                  style: const TextStyle(
                      color: Colors.white,
                      fontWeight: FontWeight.bold,
                      fontSize: 16)),
              Text('confiance',
                  style: TextStyle(
                      color: Colors.white.withAlpha(220),
                      fontSize: 10,
                      fontWeight: FontWeight.w600)),
            ],
          ),
        ],
      ),
    );
  }
}
