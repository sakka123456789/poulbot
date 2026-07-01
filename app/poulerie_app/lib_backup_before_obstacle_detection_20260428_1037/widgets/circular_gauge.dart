import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'app_theme.dart';

/// Animated speedometer-style circular gauge.
/// Zone name and percentage are displayed at the centre of the arc, layered
/// above the needle via the Stack z-order.
class CircularGauge extends StatefulWidget {
  final double percentage;
  final String zoneName;

  const CircularGauge({
    super.key,
    required this.percentage,
    required this.zoneName,
  });

  @override
  State<CircularGauge> createState() => _CircularGaugeState();
}

class _CircularGaugeState extends State<CircularGauge>
    with SingleTickerProviderStateMixin {
  late AnimationController _controller;
  late Animation<double> _animation;
  double _fromPct = 0;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1500),
    );
    _animation = Tween<double>(begin: 0, end: widget.percentage).animate(
        CurvedAnimation(parent: _controller, curve: Curves.easeOutCubic));
    _controller.forward();
  }

  @override
  void didUpdateWidget(CircularGauge old) {
    super.didUpdateWidget(old);
    if (old.percentage != widget.percentage) {
      _fromPct = _animation.value;
      _animation =
          Tween<double>(begin: _fromPct, end: widget.percentage).animate(
              CurvedAnimation(
                  parent: _controller, curve: Curves.easeOutCubic));
      _controller
        ..reset()
        ..forward();
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final size = math.max(
          math.min(constraints.maxWidth, constraints.maxHeight),
          80.0,
        ).toDouble();
        final strokeWidth       = size * 0.08;
        final needleStrokeWidth = size * 0.015;

        return SizedBox(
          width:  size,
          height: size,
          child: Container(
            decoration: AppColors.gradientCardDecoration(),
            child: AnimatedBuilder(
              animation: _animation,
              builder: (context, _) {
                final pct = _animation.value;
                return Stack(
                  alignment: Alignment.center,
                  children: [
                    // Arc + needle drawn first (behind the text)
                    CustomPaint(
                      painter: _GaugePainter(
                        percentage:    pct,
                        strokeWidth:   strokeWidth,
                        needleStrokeW: needleStrokeWidth,
                      ),
                      child: const SizedBox.expand(),
                    ),
                    // Text overlaid on top of the needle
                    Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Text(
                          widget.zoneName,
                          style: TextStyle(
                            color:      Colors.white,
                            fontSize:   size * 0.10,
                            fontWeight: FontWeight.w700,
                            shadows: const [
                              Shadow(
                                color:      Colors.black54,
                                offset:     Offset(0, 1),
                                blurRadius: 6,
                              ),
                            ],
                          ),
                        ),
                        Text(
                          '${pct.toStringAsFixed(0)}%',
                          style: TextStyle(
                            color:         Colors.white,
                            fontSize:      (size * 0.22).clamp(14.0, 44.0),
                            fontWeight:    FontWeight.w900,
                            letterSpacing: -0.5,
                            shadows: const [
                              Shadow(
                                color:      Colors.black54,
                                offset:     Offset(0, 2),
                                blurRadius: 8,
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ],
                );
              },
            ),
          ),
        );
      },
    );
  }
}

// ── CustomPainter (arc + ticks + needle — no text) ───────────────────────────

class _GaugePainter extends CustomPainter {
  final double percentage;
  final double strokeWidth;
  final double needleStrokeW;

  _GaugePainter({
    required this.percentage,
    required this.strokeWidth,
    required this.needleStrokeW,
  });

  static const double _startRad = 135 * math.pi / 180;
  static const double _sweepRad = 270 * math.pi / 180;

  @override
  void paint(Canvas canvas, Size size) {
    final cx     = size.width  / 2;
    final cy     = size.height / 2;
    final center = Offset(cx, cy);
    final dim    = math.min(size.width, size.height);
    final sw     = strokeWidth;
    final radius = dim / 2 - sw - 4;
    final rect   = Rect.fromCircle(center: center, radius: radius);

    // Track arc
    canvas.drawArc(
      rect, _startRad, _sweepRad, false,
      Paint()
        ..color = Colors.white.withAlpha(45)
        ..style = PaintingStyle.stroke
        ..strokeWidth = sw
        ..strokeCap = StrokeCap.round,
    );

    // Progress arc
    final progress = (percentage / 100).clamp(0.0, 1.0);
    if (progress > 0) {
      canvas.drawArc(
        rect, _startRad, _sweepRad * progress, false,
        Paint()
          ..color = Colors.white
          ..style = PaintingStyle.stroke
          ..strokeWidth = sw
          ..strokeCap = StrokeCap.round,
      );
    }

    // Tick marks at 0 / 25 / 50 / 75 / 100 %
    final tickThickness = dim * 0.008;
    final tickLength    = dim * 0.06;
    final tickR1 = radius + sw / 2 + 2;
    final tickR2 = tickR1 + tickLength;
    for (int i = 0; i <= 4; i++) {
      final angle = _startRad + (i / 4) * _sweepRad;
      canvas.drawLine(
        Offset(cx + tickR1 * math.cos(angle), cy + tickR1 * math.sin(angle)),
        Offset(cx + tickR2 * math.cos(angle), cy + tickR2 * math.sin(angle)),
        Paint()
          ..color = Colors.white.withAlpha(160)
          ..strokeWidth = tickThickness,
      );
    }

    // Needle
    final needleAngle = _startRad + _sweepRad * progress;
    final needleLen   = radius - sw - 4;
    canvas.drawLine(
      center,
      Offset(cx + needleLen * math.cos(needleAngle),
             cy + needleLen * math.sin(needleAngle)),
      Paint()
        ..color = Colors.white.withAlpha(210)
        ..strokeWidth = needleStrokeW
        ..strokeCap = StrokeCap.round,
    );

    // Pivot circle
    canvas.drawCircle(
      center,
      dim * 0.025,
      Paint()..color = Colors.white..style = PaintingStyle.fill,
    );
  }

  @override
  bool shouldRepaint(_GaugePainter old) =>
      old.percentage    != percentage    ||
      old.strokeWidth   != strokeWidth   ||
      old.needleStrokeW != needleStrokeW;
}
