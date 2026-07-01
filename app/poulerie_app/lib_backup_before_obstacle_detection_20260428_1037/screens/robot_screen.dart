import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../main.dart';
import '../services/ros_service.dart';

class RobotScreen extends StatefulWidget {
  const RobotScreen({super.key});

  @override
  State<RobotScreen> createState() => _RobotScreenState();
}

class _RobotScreenState extends State<RobotScreen>
    with SingleTickerProviderStateMixin {
  late AnimationController _pulseController;

  @override
  void initState() {
    super.initState();
    _pulseController = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1600),
    )..repeat();
  }

  @override
  void dispose() {
    _pulseController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: gradientAppBar(
        title: 'Coop Layout',
        actions: [
          Consumer<RosService>(
            builder: (context, ros, _) => Padding(
              padding: const EdgeInsets.only(right: 16),
              child: Center(
                child: Container(
                  padding: const EdgeInsets.symmetric(
                      horizontal: 10, vertical: 4),
                  decoration: BoxDecoration(
                    color: Colors.white.withAlpha(30),
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: Colors.white.withAlpha(60)),
                  ),
                  child: Text(
                    ros.currentLine,
                    style: const TextStyle(
                        color: Colors.white, fontWeight: FontWeight.bold),
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
      body: Consumer<RosService>(
        builder: (context, ros, _) {
          return SingleChildScrollView(
            child: Column(
              children: [
                // Floor plan
                Container(
                  margin: const EdgeInsets.all(16),
                  decoration: AppColors.gradientCardDecoration(
                      gradient: AppColors.cardGradientDark),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Padding(
                        padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
                        child: Row(
                          children: [
                            const Icon(Icons.map_outlined,
                                color: Colors.white, size: 16),
                            const SizedBox(width: 8),
                            const Text('Building Plan',
                                style: TextStyle(
                                    color: Colors.white,
                                    fontWeight: FontWeight.bold)),
                            const Spacer(),
                            _LegendItem(
                                color: Colors.white, label: 'Robot'),
                            const SizedBox(width: 12),
                            _LegendItem(
                                color: Colors.white54, label: 'Pending'),
                          ],
                        ),
                      ),
                      AspectRatio(
                        aspectRatio: 1.6,
                        child: Padding(
                          padding: const EdgeInsets.fromLTRB(12, 0, 12, 12),
                          child: AnimatedBuilder(
                            animation: _pulseController,
                            builder: (context, _) => CustomPaint(
                              painter: _FloorPlanPainter(
                                ros.odomData,
                                ros.lineProgress,
                                ros.currentLine,
                                _pulseController.value,
                              ),
                              child: const SizedBox.expand(),
                            ),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),

                // Odometry
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 16),
                  child: _OdometryCard(odom: ros.odomData),
                ),

                const SizedBox(height: 12),

                // Line progress
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 16),
                  child: _LineProgressList(
                      lineProgress: ros.lineProgress,
                      currentLine: ros.currentLine),
                ),

                const SizedBox(height: 16),
              ],
            ),
          );
        },
      ),
    );
  }
}

class _LegendItem extends StatelessWidget {
  final Color color;
  final String label;
  const _LegendItem({required this.color, required this.label});

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Container(
            width: 10,
            height: 10,
            decoration:
                BoxDecoration(color: color, shape: BoxShape.circle)),
        const SizedBox(width: 4),
        Text(label,
            style: TextStyle(
                color: Colors.white.withAlpha(180), fontSize: 11)),
      ],
    );
  }
}

// ── Floor plan painter with pulsing robot dot ─────────────────────────────────

class _FloorPlanPainter extends CustomPainter {
  final OdomData odom;
  final Map<String, double> lineProgress;
  final String currentLine;
  final double pulseValue;

  _FloorPlanPainter(
      this.odom, this.lineProgress, this.currentLine, this.pulseValue);

  @override
  void paint(Canvas canvas, Size size) {
    const margin = 20.0;
    final farmRect = Rect.fromLTWH(
        margin, margin, size.width - margin * 2, size.height - margin * 2);

    // Background
    canvas.drawRRect(
      RRect.fromRectAndRadius(farmRect, const Radius.circular(6)),
      Paint()..color = const Color(0xfff0fdf4),
    );

    // Farm border
    canvas.drawRRect(
      RRect.fromRectAndRadius(farmRect, const Radius.circular(6)),
      Paint()
        ..color = const Color(0xffd1fae5)
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2,
    );

    // Entrance marker
    canvas.drawRect(
      Rect.fromLTWH(farmRect.left, farmRect.top, 5, farmRect.height),
      Paint()..color = const Color(0xff10b981).withAlpha(120),
    );

    final lineSpacing = farmRect.width / 9;

    for (int i = 0; i < 8; i++) {
      final key = 'L${i + 1}';
      final lx = farmRect.left + lineSpacing * (i + 1);
      final progress = lineProgress[key] ?? 0.0;
      final isCurrent = key == currentLine;

      // Completed segment
      if (progress > 0) {
        canvas.drawLine(
          Offset(lx, farmRect.top + 4),
          Offset(lx, farmRect.top + 4 + farmRect.height * progress),
          Paint()
            ..color = isCurrent
                ? const Color(0xff10b981)
                : const Color(0xff10b981).withAlpha(100)
            ..strokeWidth = isCurrent ? 3 : 2,
        );
      }

      // Remaining segment
      if (progress < 1.0) {
        canvas.drawLine(
          Offset(lx, farmRect.top + 4 + farmRect.height * progress),
          Offset(lx, farmRect.bottom - 4),
          Paint()
            ..color = const Color(0xffd1fae5)
            ..strokeWidth = 1.5,
        );
      }

      // Chicken dots
      for (int j = 0; j < 4; j++) {
        final cy = farmRect.top + farmRect.height * (j + 0.5) / 4;
        canvas.drawCircle(
            Offset(lx - lineSpacing / 3, cy),
            4,
            Paint()..color = const Color(0xffbbf7d0));
        canvas.drawCircle(
            Offset(lx + lineSpacing / 3, cy),
            4,
            Paint()..color = const Color(0xffbbf7d0));
      }

      // Line label
      final labelTp = TextPainter(
        text: TextSpan(
          text: key,
          style: TextStyle(
            color: isCurrent
                ? const Color(0xff10b981)
                : const Color(0xff64748b),
            fontSize: 9,
            fontWeight:
                isCurrent ? FontWeight.bold : FontWeight.normal,
          ),
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      labelTp.paint(
          canvas, Offset(lx - labelTp.width / 2, farmRect.bottom + 3));

      // Current line glow
      if (isCurrent) {
        canvas.drawLine(
          Offset(lx, farmRect.top),
          Offset(lx, farmRect.bottom),
          Paint()
            ..color = const Color(0xff10b981).withAlpha(25)
            ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 10)
            ..strokeWidth = 8,
        );
      }
    }

    // Robot position
    final scaleX = farmRect.width / 8.0;
    final scaleY = farmRect.height / 5.0;
    final rx = farmRect.left + odom.x.clamp(0, 8) * scaleX;
    final ry = farmRect.top + odom.y.clamp(0, 5) * scaleY;

    // Pulsing rings
    for (int ring = 3; ring >= 1; ring--) {
      final ringRadius = 10.0 + ring * 9.0 * pulseValue;
      final ringAlpha = ((1.0 - pulseValue) * 70).toInt();
      canvas.drawCircle(
        Offset(rx, ry),
        ringRadius,
        Paint()
          ..color = const Color(0xff10b981).withAlpha(ringAlpha)
          ..style = PaintingStyle.stroke
          ..strokeWidth = 1.5,
      );
    }

    // Robot shadow
    canvas.drawCircle(
      Offset(rx, ry),
      12,
      Paint()
        ..color = const Color(0xff10b981).withAlpha(40)
        ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 12),
    );

    // Robot body
    canvas.drawCircle(
        Offset(rx, ry), 8, Paint()..color = const Color(0xff10b981));

    // Direction arrow
    final dirEnd = Offset(
      rx + 16 * math.cos(odom.theta),
      ry - 16 * math.sin(odom.theta),
    );
    canvas.drawLine(
      Offset(rx, ry),
      dirEnd,
      Paint()
        ..color = const Color(0xff10b981)
        ..strokeWidth = 2
        ..strokeCap = StrokeCap.round,
    );

    // Inner dot
    canvas.drawCircle(Offset(rx, ry), 3, Paint()..color = Colors.white);

    // Trajectory path
    canvas.drawPath(
      Path()
        ..moveTo(farmRect.left + 6, ry)
        ..lineTo(rx, ry),
      Paint()
        ..color = const Color(0xff10b981).withAlpha(60)
        ..strokeWidth = 1
        ..style = PaintingStyle.stroke,
    );
  }

  @override
  bool shouldRepaint(_FloorPlanPainter old) => true;
}

// ── Odometry card ─────────────────────────────────────────────────────────────

class _OdometryCard extends StatelessWidget {
  final OdomData odom;
  const _OdometryCard({required this.odom});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: AppColors.gradientCardDecoration(
          gradient: AppColors.cardGradientMedium),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Row(
            children: [
              Icon(Icons.straighten_rounded,
                  color: Colors.white, size: 16),
              SizedBox(width: 8),
              Text('Odometry',
                  style: TextStyle(
                      color: Colors.white,
                      fontWeight: FontWeight.bold)),
            ],
          ),
          const SizedBox(height: 14),
          Row(
            children: [
              Expanded(
                  child: _OdomValue(
                      label: 'X',
                      value: '${odom.x.toStringAsFixed(3)} m',
                      icon: Icons.arrow_right_alt_rounded)),
              Expanded(
                  child: _OdomValue(
                      label: 'Y',
                      value: '${odom.y.toStringAsFixed(3)} m',
                      icon: Icons.arrow_upward_rounded)),
              Expanded(
                  child: _OdomValue(
                      label: 'θ',
                      value:
                          '${(odom.theta * 180 / math.pi).toStringAsFixed(1)}°',
                      icon: Icons.rotate_right_rounded)),
            ],
          ),
          const SizedBox(height: 12),
          Divider(color: Colors.white.withAlpha(80), height: 1),
          const SizedBox(height: 10),
          Row(
            children: [
              Icon(Icons.timeline_rounded,
                  color: Colors.white.withAlpha(220), size: 14),
              const SizedBox(width: 6),
              Text(
                'Updated: ${_formatTime(odom.timestamp)}',
                style: TextStyle(
                    color: Colors.white.withAlpha(220), fontSize: 11),
              ),
            ],
          ),
        ],
      ),
    );
  }

  String _formatTime(DateTime dt) =>
      '${dt.hour.toString().padLeft(2, '0')}:'
      '${dt.minute.toString().padLeft(2, '0')}:'
      '${dt.second.toString().padLeft(2, '0')}';
}

class _OdomValue extends StatelessWidget {
  final String label;
  final String value;
  final IconData icon;
  const _OdomValue(
      {required this.label, required this.value, required this.icon});

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Icon(icon, color: Colors.white, size: 18),
        const SizedBox(height: 4),
        Text(value,
            style: const TextStyle(
                color: Colors.white,
                fontWeight: FontWeight.bold,
                fontSize: 14,
                fontFamily: 'monospace')),
        Text(label,
            style: TextStyle(
                color: Colors.white.withAlpha(220), fontSize: 11)),
      ],
    );
  }
}

// ── Line progress list ────────────────────────────────────────────────────────

class _LineProgressList extends StatelessWidget {
  final Map<String, double> lineProgress;
  final String currentLine;
  const _LineProgressList(
      {required this.lineProgress, required this.currentLine});

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: AppColors.gradientCardDecoration(
          gradient: AppColors.cardGradientLight),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Padding(
            padding: EdgeInsets.fromLTRB(16, 12, 16, 0),
            child: Row(
              children: [
                Icon(Icons.route_rounded,
                    color: Colors.white, size: 16),
                SizedBox(width: 8),
                Text('Line Progress',
                    style: TextStyle(
                        color: Colors.white,
                        fontWeight: FontWeight.bold)),
              ],
            ),
          ),
          const SizedBox(height: 8),
          ...List.generate(8, (i) {
            final key = 'L${i + 1}';
            final progress = lineProgress[key] ?? 0.0;
            final isCurrent = key == currentLine;
            return _LineRow(
                lineKey: key,
                progress: progress,
                isCurrent: isCurrent,
                isLast: i == 7);
          }),
        ],
      ),
    );
  }
}

class _LineRow extends StatelessWidget {
  final String lineKey;
  final double progress;
  final bool isCurrent;
  final bool isLast;

  const _LineRow({
    required this.lineKey,
    required this.progress,
    required this.isCurrent,
    required this.isLast,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Padding(
          padding:
              const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
          child: Row(
            children: [
              Container(
                width: 28,
                height: 28,
                decoration: BoxDecoration(
                  color: Colors.white.withAlpha(isCurrent ? 60 : 30),
                  borderRadius: BorderRadius.circular(6),
                  border: Border.all(
                      color:
                          Colors.white.withAlpha(isCurrent ? 180 : 80)),
                ),
                alignment: Alignment.center,
                child: Text(lineKey,
                    style: const TextStyle(
                        color: Colors.white,
                        fontSize: 10,
                        fontWeight: FontWeight.bold)),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: ClipRRect(
                  borderRadius: BorderRadius.circular(3),
                  child: LinearProgressIndicator(
                    value: progress,
                    backgroundColor: Colors.white.withAlpha(80),
                    valueColor:
                        const AlwaysStoppedAnimation(Colors.white),
                    minHeight: 6,
                  ),
                ),
              ),
              const SizedBox(width: 12),
              SizedBox(
                width: 36,
                child: Text(
                  '${(progress * 100).toStringAsFixed(0)}%',
                  style: const TextStyle(
                      color: Colors.white,
                      fontWeight: FontWeight.bold,
                      fontSize: 12),
                  textAlign: TextAlign.right,
                ),
              ),
              if (isCurrent) ...[
                const SizedBox(width: 6),
                const Icon(Icons.navigation_rounded,
                    color: Colors.white, size: 14),
              ] else if (progress >= 1.0) ...[
                const SizedBox(width: 6),
                const Icon(Icons.check_circle_rounded,
                    color: Colors.white, size: 14),
              ] else
                const SizedBox(width: 20),
            ],
          ),
        ),
        if (!isLast)
          Divider(
              color: Colors.white.withAlpha(80),
              height: 1,
              indent: 16),
      ],
    );
  }
}
