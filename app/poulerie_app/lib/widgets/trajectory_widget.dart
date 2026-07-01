import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../main.dart';
import '../services/ros_service.dart';

// ── Public widget ─────────────────────────────────────────────────────────────

class TrajectoryWidget extends StatefulWidget {
  const TrajectoryWidget({super.key});

  @override
  State<TrajectoryWidget> createState() => _TrajectoryWidgetState();
}

class _TrajectoryWidgetState extends State<TrajectoryWidget>
    with SingleTickerProviderStateMixin {
  late AnimationController _ticker;

  final List<Offset> _path = [];        // raw EMA-filtered positions
  final List<Offset> _displayPath = []; // Gaussian-smoothed copy for rendering
  Offset? _rawPrev;
  Offset? _lastRecorded;
  Offset? _smoothedPos;

  static const double _deadband = 0.01;   // 1 cm deadband gate
  static const double _emaAlpha = 0.10;   // EMA on incoming readings
  static const double _minStep  = 0.05;   // 5 cm minimum step before recording
  static const int    _gaussW   = 5;      // Gaussian half-window (11 points total)

  double _userZoom = 1.0;
  bool _showGrid = true;
  bool _showPath = true;

  @override
  void initState() {
    super.initState();
    _ticker = AnimationController(
      vsync: this,
      duration: const Duration(seconds: 1),
    )..repeat();
    _ticker.addListener(_recordPosition);
  }

  void _recordPosition() {
    if (!mounted) return;
    final odom = context.read<RosService>().odomData;
    final raw  = Offset(odom.x, odom.y);

    // Deadband gate: if the raw reading hasn't moved ≥ 1 cm since the last
    // accepted reading, skip entirely — this kills encoder vibration at source.
    if (_rawPrev != null && (raw - _rawPrev!).distance < _deadband) return;
    _rawPrev = raw;

    // EMA low-pass on genuine movement
    _smoothedPos = _smoothedPos == null
        ? raw
        : Offset(
            _emaAlpha * raw.dx + (1 - _emaAlpha) * _smoothedPos!.dx,
            _emaAlpha * raw.dy + (1 - _emaAlpha) * _smoothedPos!.dy,
          );

    // Snap X to the nearest integer line position — robot must stay on one line.
    // Only Y (along-line progress) is allowed to vary freely.
    final snapped = Offset(
      _smoothedPos!.dx.roundToDouble().clamp(0.0, 8.0),
      _smoothedPos!.dy,
    );
    final pos = snapped;
    if (_lastRecorded == null || (pos - _lastRecorded!).distance >= _minStep) {
      _path.add(pos);
      if (_path.length > 500) _path.removeAt(0);
      _lastRecorded = pos;
      _rebuildDisplayPath();
    }
  }

  // Gaussian smoothing over the stored path — recomputed once per new point,
  // not on every frame.  Kernel half-width = _gaussW → 2*_gaussW+1 samples.
  void _rebuildDisplayPath() {
    _displayPath.clear();
    if (_path.length < 3) {
      _displayPath.addAll(_path);
      return;
    }
    for (int i = 0; i < _path.length; i++) {
      double sx = 0, sy = 0, sw = 0;
      for (int j = -_gaussW; j <= _gaussW; j++) {
        final k  = (i + j).clamp(0, _path.length - 1);
        final wt = math.exp(-(j * j) / (_gaussW.toDouble()));
        sx += _path[k].dx * wt;
        sy += _path[k].dy * wt;
        sw += wt;
      }
      _displayPath.add(Offset(sx / sw, sy / sw));
    }
  }

  void _reset() => setState(() {
    _path.clear();
    _displayPath.clear();
    _rawPrev      = null;
    _lastRecorded = null;
    _smoothedPos  = null;
  });

  @override
  void dispose() {
    _ticker.dispose();
    super.dispose();
  }

  // ── Build ──────────────────────────────────────────────────────────────────

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: AppColors.gradientCardDecoration(),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _buildHeader(),
          GestureDetector(
            onScaleUpdate: (d) => setState(
              () => _userZoom = (_userZoom * d.scale).clamp(0.15, 12.0),
            ),
            child: AspectRatio(
              aspectRatio: 1.0,
              child: AnimatedBuilder(
                animation: _ticker,
                builder: (ctx, _) => CustomPaint(
                  painter: _TrajectoryPainter(
                    path:        List<Offset>.unmodifiable(_displayPath),
                    odom:        ctx.read<RosService>().odomData,
                    smoothedPos: _smoothedPos,
                    userZoom:    _userZoom,
                    showGrid:    _showGrid,
                    showPath:    _showPath,
                  ),
                  child: const SizedBox.expand(),
                ),
              ),
            ),
          ),
          _buildControls(),
        ],
      ),
    );
  }

  // ── Header row ─────────────────────────────────────────────────────────────

  Widget _buildHeader() {
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
      child: Row(
        children: [
          const Icon(Icons.route_rounded, color: Colors.white, size: 16),
          const SizedBox(width: 8),
          const Text(
            'Live Trajectory',
            style: TextStyle(color: Colors.white, fontWeight: FontWeight.bold),
          ),
          const SizedBox(width: 12),
          AnimatedBuilder(
            animation: _ticker,
            builder: (ctx, _) {
              final odom = ctx.read<RosService>().odomData;
              final deg  = odom.theta * 180 / math.pi;
              return Text(
                'X:${odom.x.toStringAsFixed(2)}  '
                'Y:${odom.y.toStringAsFixed(2)}  '
                'θ:${deg.toStringAsFixed(0)}°',
                style: const TextStyle(
                  color: Colors.white60,
                  fontSize: 10,
                  fontFamily: 'monospace',
                ),
              );
            },
          ),
        ],
      ),
    );
  }

  // ── Controls row ───────────────────────────────────────────────────────────

  Widget _buildControls() {
    return Padding(
      padding: const EdgeInsets.fromLTRB(12, 2, 12, 12),
      child: Row(
        children: [
          _iconBtn(Icons.refresh_rounded,  'Reset',   _reset),
          const SizedBox(width: 6),
          _iconBtn(Icons.add_rounded,      'Zoom in',
              () => setState(() => _userZoom = (_userZoom * 1.5).clamp(0.15, 12.0))),
          const SizedBox(width: 6),
          _iconBtn(Icons.remove_rounded,   'Zoom out',
              () => setState(() => _userZoom = (_userZoom / 1.5).clamp(0.15, 12.0))),
          const SizedBox(width: 6),
          _toggleBtn(Icons.grid_on_rounded,  _showGrid,
              () => setState(() => _showGrid  = !_showGrid)),
          const SizedBox(width: 6),
          _toggleBtn(Icons.timeline_rounded, _showPath,
              () => setState(() => _showPath  = !_showPath)),
          const Spacer(),
          AnimatedBuilder(
            animation: _ticker,
            builder: (ctx, _) {
              final dist = ctx.read<RosService>().distanceTraveled;
              final pts  = _path.length;
              return Text(
                '${dist.toStringAsFixed(2)} m  ·  $pts pts',
                style: const TextStyle(
                  color: Colors.white54,
                  fontSize: 10,
                  fontFamily: 'monospace',
                ),
              );
            },
          ),
        ],
      ),
    );
  }

  // ── Small helper button builders ───────────────────────────────────────────

  Widget _iconBtn(IconData icon, String tip, VoidCallback onTap) {
    return Tooltip(
      message: tip,
      child: GestureDetector(
        onTap: onTap,
        child: Container(
          width: 30,
          height: 30,
          decoration: BoxDecoration(
            color: Colors.white.withAlpha(18),
            borderRadius: BorderRadius.circular(6),
            border: Border.all(color: Colors.white.withAlpha(45)),
          ),
          child: Icon(icon, color: Colors.white70, size: 16),
        ),
      ),
    );
  }

  Widget _toggleBtn(IconData icon, bool active, VoidCallback onTap) {
    return GestureDetector(
      onTap: onTap,
      child: Container(
        width: 30,
        height: 30,
        decoration: BoxDecoration(
          color: active
              ? AppColors.accent.withAlpha(50)
              : Colors.white.withAlpha(18),
          borderRadius: BorderRadius.circular(6),
          border: Border.all(
            color: active
                ? AppColors.accent.withAlpha(160)
                : Colors.white.withAlpha(45),
          ),
        ),
        child: Icon(
          icon,
          color: active ? AppColors.accent : Colors.white38,
          size: 16,
        ),
      ),
    );
  }
}

// ── CustomPainter ─────────────────────────────────────────────────────────────

class _TrajectoryPainter extends CustomPainter {
  final List<Offset> path;
  final OdomData     odom;
  final Offset?      smoothedPos;  // EMA-filtered position for robot arrow
  final double       userZoom;
  final bool         showGrid;
  final bool         showPath;

  const _TrajectoryPainter({
    required this.path,
    required this.odom,
    this.smoothedPos,
    required this.userZoom,
    required this.showGrid,
    required this.showPath,
  });

  // ── Entry point ─────────────────────────────────────────────────────────────

  @override
  void paint(Canvas canvas, Size size) {
    // Dark farm-floor background
    canvas.drawRect(
      Offset.zero & size,
      Paint()..color = const Color(0xff07140a),
    );
    canvas.clipRect(Offset.zero & size);

    final currentPos = smoothedPos ?? Offset(odom.x, odom.y);
    final allPoints  = path.isEmpty ? [currentPos] : [...path, currentPos];

    // ── Compute world bounding box ──────────────────────────────────────────
    var minX = allPoints.map((p) => p.dx).reduce(math.min);
    var maxX = allPoints.map((p) => p.dx).reduce(math.max);
    var minY = allPoints.map((p) => p.dy).reduce(math.min);
    var maxY = allPoints.map((p) => p.dy).reduce(math.max);

    // Enforce a minimum 4 m × 4 m view
    final spanX = math.max(maxX - minX, 4.0);
    final spanY = math.max(maxY - minY, 4.0);
    final wcX   = (minX + maxX) / 2;
    final wcY   = (minY + maxY) / 2;

    // 25 % padding on each side
    final viewW = spanX * 1.5;
    final viewH = spanY * 1.5;

    // ── Compute pixels-per-meter ────────────────────────────────────────────
    const edge = 28.0; // border reserved for axis labels
    final drawW = size.width  - edge * 2;
    final drawH = size.height - edge * 2;
    final basePpm = math.min(drawW / viewW, drawH / viewH);
    final ppm     = basePpm * userZoom;

    // Canvas centre
    final cx = size.width  / 2;
    final cy = size.height / 2;

    // World → screen  (Y flipped: world +Y = screen up)
    Offset w2s(Offset w) => Offset(
      cx + (w.dx - wcX) * ppm,
      cy - (w.dy - wcY) * ppm,
    );

    // Visible world extent (for grid)
    final vLeft   = wcX - cx / ppm;
    final vRight  = wcX + cx / ppm;
    final vBottom = wcY - cy / ppm;
    final vTop    = wcY + cy / ppm;

    // ── Grid ────────────────────────────────────────────────────────────────
    if (showGrid) {
      final step = ppm > 180 ? 0.5
                 : ppm > 70  ? 1.0
                 : ppm > 30  ? 2.0
                 : 5.0;

      final gridPaint = Paint()
        ..color     = Colors.white.withAlpha(18)
        ..strokeWidth = 0.6;
      final axisLabelColor = Colors.white.withAlpha(70);

      // Vertical lines (iso-X)
      var gx = (vLeft  / step).floor() * step;
      while (gx <= vRight + step) {
        final sx = w2s(Offset(gx, 0)).dx;
        canvas.drawLine(Offset(sx, 0), Offset(sx, size.height), gridPaint);
        _label(canvas, _fmtGrid(gx, step),
               Offset(sx - 10, size.height - edge + 4), 8, axisLabelColor);
        gx = _roundStep(gx + step, step);
      }

      // Horizontal lines (iso-Y)
      var gy = (vBottom / step).floor() * step;
      while (gy <= vTop + step) {
        final sy = w2s(Offset(0, gy)).dy;
        canvas.drawLine(Offset(0, sy), Offset(size.width, sy), gridPaint);
        _label(canvas, _fmtGrid(gy, step),
               Offset(2, sy - 8), 8, axisLabelColor);
        gy = _roundStep(gy + step, step);
      }

      // Axis lines (world X=0, Y=0) in slightly brighter green
      final axisPaint = Paint()
        ..color     = AppColors.accent.withAlpha(55)
        ..strokeWidth = 0.8;
      canvas.drawLine(Offset(w2s(Offset(0, vBottom)).dx, 0),
                      Offset(w2s(Offset(0, vBottom)).dx, size.height), axisPaint);
      canvas.drawLine(Offset(0,          w2s(Offset(0, 0)).dy),
                      Offset(size.width, w2s(Offset(0, 0)).dy), axisPaint);
    }

    // ── Origin marker ───────────────────────────────────────────────────────
    final originSc = w2s(Offset.zero);
    if (_inCanvas(originSc, size)) {
      final cp = Paint()
        ..color     = AppColors.accent.withAlpha(120)
        ..strokeWidth = 1.2;
      canvas.drawLine(Offset(originSc.dx - 7, originSc.dy),
                      Offset(originSc.dx + 7, originSc.dy), cp);
      canvas.drawLine(Offset(originSc.dx, originSc.dy - 7),
                      Offset(originSc.dx, originSc.dy + 7), cp);
    }

    // ── Path (Catmull-Rom spline → smooth curve through every point) ──────────
    if (showPath && path.length > 1) {
      // Convert all world points to screen space once
      final sp = path.map(w2s).toList();

      const numChunks = 6;
      for (int c = 0; c < numChunks; c++) {
        final si = (sp.length * c       / numChunks).floor();
        final ei = (sp.length * (c + 1) / numChunks).floor();
        if (ei < si + 2) continue;

        final t = (c + 0.5) / numChunks;   // 0 = oldest, 1 = newest
        final p = Path()..moveTo(sp[si].dx, sp[si].dy);

        for (int i = si; i < math.min(ei, sp.length - 1); i++) {
          // Catmull-Rom neighbours (clamp at ends)
          final p0 = sp[i == 0            ? 0           : i - 1];
          final p1 = sp[i];
          final p2 = sp[i + 1];
          final p3 = sp[i + 1 >= sp.length - 1 ? sp.length - 1 : i + 2];

          // Convert Catmull-Rom → cubic Bézier control points
          final cp1 = Offset(p1.dx + (p2.dx - p0.dx) / 6,
                             p1.dy + (p2.dy - p0.dy) / 6);
          final cp2 = Offset(p2.dx - (p3.dx - p1.dx) / 6,
                             p2.dy - (p3.dy - p1.dy) / 6);

          p.cubicTo(cp1.dx, cp1.dy, cp2.dx, cp2.dy, p2.dx, p2.dy);
        }

        canvas.drawPath(p, Paint()
          ..color       = AppColors.accent.withAlpha((28 + 200 * t).toInt())
          ..strokeWidth = 1.2 + t * 1.4
          ..style       = PaintingStyle.stroke
          ..strokeJoin  = StrokeJoin.round
          ..strokeCap   = StrokeCap.round);
      }

      // Start marker
      final s0 = w2s(path.first);
      canvas.drawCircle(s0, 7,
          Paint()..color = AppColors.accent.withAlpha(50));
      canvas.drawCircle(s0, 4,
          Paint()..color = AppColors.accent.withAlpha(200));
      canvas.drawCircle(s0, 2,
          Paint()..color = Colors.white);
    }

    // ── Robot icon ──────────────────────────────────────────────────────────
    _drawRobot(canvas, w2s(currentPos), odom.theta);

    // ── Scale bar ───────────────────────────────────────────────────────────
    _drawScaleBar(canvas, size, ppm);
  }

  // ── Robot arrow ────────────────────────────────────────────────────────────

  void _drawRobot(Canvas canvas, Offset pos, double theta) {
    // Glow halo
    canvas.drawCircle(pos, 20, Paint()
      ..color      = AppColors.accent.withAlpha(22)
      ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 14));

    canvas.save();
    canvas.translate(pos.dx, pos.dy);
    // theta=0 → pointing right; theta=π/2 → pointing up (screen)
    canvas.rotate(math.pi / 2 - theta);

    const r = 9.0;
    final arrow = Path()
      ..moveTo(0,          -r * 1.6)   // tip  (forward direction)
      ..lineTo(-r * 0.75,  r * 0.9)   // left  rear
      ..lineTo(0,          r * 0.25)  // centre notch
      ..lineTo( r * 0.75,  r * 0.9)   // right rear
      ..close();

    // Body fill with subtle gradient effect
    canvas.drawPath(arrow, Paint()
      ..color = AppColors.accent);
    // Bright outline
    canvas.drawPath(arrow, Paint()
      ..color       = Colors.white.withAlpha(130)
      ..style       = PaintingStyle.stroke
      ..strokeWidth = 1.2);
    // Centre dot
    canvas.drawCircle(Offset.zero, 2.2,
        Paint()..color = Colors.white);

    canvas.restore();
  }

  // ── Scale bar ───────────────────────────────────────────────────────────────

  void _drawScaleBar(Canvas canvas, Size size, double ppm) {
    // Pick a "nice" distance whose pixel width is ~12–18 % of canvas width
    final target = size.width * 0.15 / ppm;
    final nice = [0.25, 0.5, 1.0, 2.0, 5.0, 10.0]
        .firstWhere((v) => v >= target, orElse: () => 10.0);
    final barPx = nice * ppm;

    const by = 14.0;
    const bx = 14.0;
    final barY  = size.height - by;
    final barX1 = bx;
    final barX2 = bx + barPx;

    final p = Paint()
      ..color     = Colors.white.withAlpha(200)
      ..strokeWidth = 1.8
      ..strokeCap = StrokeCap.round;

    canvas.drawLine(Offset(barX1, barY), Offset(barX2, barY), p);
    canvas.drawLine(Offset(barX1, barY - 4), Offset(barX1, barY + 4), p);
    canvas.drawLine(Offset(barX2, barY - 4), Offset(barX2, barY + 4), p);

    final lbl = nice < 1.0 ? '${(nice * 100).toInt()} cm' : '${nice.toInt()} m';
    _label(canvas, lbl,
           Offset(barX1 + barPx / 2 - 12, barY - 16),
           9, Colors.white.withAlpha(200));
  }

  // ── Helpers ────────────────────────────────────────────────────────────────

  static bool _inCanvas(Offset p, Size s) =>
      p.dx > 0 && p.dx < s.width && p.dy > 0 && p.dy < s.height;

  // Prevent floating-point drift in grid loops
  static double _roundStep(double v, double step) =>
      (v / step).round() * step;

  static String _fmtGrid(double v, double step) {
    if (step >= 1.0) return v.toStringAsFixed(0);
    return v.toStringAsFixed(1);
  }

  static void _label(
      Canvas canvas, String text, Offset pos, double fs, Color color) {
    final tp = TextPainter(
      text: TextSpan(
        text: text,
        style: TextStyle(
          color:      color,
          fontSize:   fs,
          fontFamily: 'monospace',
        ),
      ),
      textDirection: TextDirection.ltr,
    )..layout();
    tp.paint(canvas, pos);
  }

  @override
  bool shouldRepaint(_TrajectoryPainter old) => true;
}
