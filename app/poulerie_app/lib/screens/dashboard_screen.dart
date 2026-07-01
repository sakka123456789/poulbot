import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../main.dart';
import '../services/ros_service.dart';
import '../widgets/app_background.dart';
import '../widgets/circular_gauge.dart';
import 'login_screen.dart';

class DashboardScreen extends StatelessWidget {
  const DashboardScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.transparent,
      appBar: gradientAppBar(
        titleWidget: const Row(
          children: [
            Icon(Icons.agriculture_rounded, color: Colors.white, size: 20),
            SizedBox(width: 8),
            Text(
              'PoulBot Monitor',
              style: TextStyle(
                  color: Colors.white,
                  fontSize: 18,
                  fontWeight: FontWeight.bold),
            ),
          ],
        ),
        actions: [
          Consumer<RosService>(
            builder: (context, ros, _) => Padding(
              padding: const EdgeInsets.only(left: 16),
              child: Row(
                children: [
                  Container(
                    width: 8,
                    height: 8,
                    decoration: BoxDecoration(
                      color: ros.isConnected ? Colors.white : AppColors.alertRed,
                      shape: BoxShape.circle,
                    ),
                  ),
                  const SizedBox(width: 6),
                  Text(
                    ros.isConnected ? 'Live' : 'Offline',
                    style: TextStyle(
                      color: ros.isConnected ? Colors.white : Colors.white70,
                      fontSize: 12,
                    ),
                  ),
                ],
              ),
            ),
          ),
          IconButton(
            icon: const Icon(Icons.logout_rounded, color: Colors.white),
            tooltip: 'Logout',
            onPressed: () {
              context.read<RosService>().disconnect();
              Navigator.of(context).pushReplacement(
                MaterialPageRoute(builder: (_) => const LoginScreen()),
              );
            },
          ),
        ],
      ),
      body: AppBackground(child: Consumer<RosService>(
        builder: (context, ros, _) {
          return SingleChildScrollView(
            physics: const BouncingScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                _StatusBar(ros: ros),
                const SizedBox(height: 16),
                _AlertsSection(ros: ros),
                const SizedBox(height: 16),
                _MiniMap(ros: ros),
                const SizedBox(height: 16),
                _HealthStatsRow(ros: ros),
                const SizedBox(height: 8),
              ],
            ),
          );
        },
      ),
      ),
    );
  }
}

// ── Status bar ────────────────────────────────────────────────────────────────

class _StatusBar extends StatelessWidget {
  final RosService ros;
  const _StatusBar({required this.ros});

  @override
  Widget build(BuildContext context) {
    final health    = ros.healthStatus;
    final isHealthy = health?.isHealthy ?? true;
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: AppColors.gradientCardDecoration(
          gradient: AppColors.cardGradientDark),
      child: Row(
        children: [
          Expanded(
            child: _StatChip(
              icon: Icons.monitor_heart_rounded,
              label: 'Health',
              value: health == null ? '--' : (isHealthy ? 'Healthy' : 'Sick'),
            ),
          ),
          Container(width: 1, height: 40,
              color: Colors.white.withAlpha(80)),
          Expanded(
            child: _StatChip(
              icon: Icons.warning_rounded,
              label: 'Alerts',
              value: ros.anomalies.length.toString(),
            ),
          ),
          Container(width: 1, height: 40,
              color: Colors.white.withAlpha(80)),
          Expanded(
            child: _StatChip(
              icon: Icons.route_rounded,
              label: 'Line',
              value: ros.currentLine,
            ),
          ),
        ],
      ),
    );
  }
}

class _StatChip extends StatelessWidget {
  final IconData icon;
  final String label;
  final String value;

  const _StatChip({
    required this.icon,
    required this.label,
    required this.value,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(
          width: 36,
          height: 36,
          decoration: BoxDecoration(
            color: Colors.white.withAlpha(40),
            shape: BoxShape.circle,
          ),
          child: Icon(icon, color: Colors.white, size: 18),
        ),
        const SizedBox(height: 6),
        Text(value,
            style: const TextStyle(
                color: Colors.white,
                fontSize: 16,
                fontWeight: FontWeight.bold)),
        Text(label,
            style: TextStyle(
                color: Colors.white.withAlpha(220),
                fontSize: 11,
                fontWeight: FontWeight.w600)),
      ],
    );
  }
}

// ── Alerts section ────────────────────────────────────────────────────────────

class _AlertsSection extends StatelessWidget {
  final RosService ros;
  const _AlertsSection({required this.ros});

  @override
  Widget build(BuildContext context) {
    debugPrint('Anomalies count: ${ros.anomalies.length}');
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            const Icon(Icons.notifications_active_rounded,
                color: Colors.white, size: 18),
            const SizedBox(width: 8),
            const Text('Disease Alerts',
                style: TextStyle(
                    color: Colors.white,
                    fontSize: 15,
                    fontWeight: FontWeight.bold)),
            const Spacer(),
            if (ros.anomalies.isNotEmpty)
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                decoration: BoxDecoration(
                  color: AppColors.alertRed.withAlpha(20),
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: AppColors.alertRed.withAlpha(80)),
                ),
                child: Text(
                  '${ros.anomalies.length}',
                  style: const TextStyle(
                      color: AppColors.alertRed,
                      fontSize: 12,
                      fontWeight: FontWeight.bold),
                ),
              ),
          ],
        ),
        const SizedBox(height: 8),
        if (ros.anomalies.isEmpty)
          _EmptyAlerts()
        else
          ...ros.anomalies.take(5).map((a) => Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: _AnomalyCard(anomaly: a),
              )),
      ],
    );
  }
}

class _EmptyAlerts extends StatelessWidget {
  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(20),
      decoration: AppColors.gradientCardDecoration(
          gradient: AppColors.cardGradientLight),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          const Icon(Icons.check_circle_rounded, color: Colors.white, size: 20),
          const SizedBox(width: 8),
          Text('No anomalies detected',
              style: TextStyle(
                  color: Colors.white.withAlpha(220),
                  fontWeight: FontWeight.w600)),
        ],
      ),
    );
  }
}

class _AnomalyCard extends StatelessWidget {
  final Anomaly anomaly;
  const _AnomalyCard({required this.anomaly});

  Color get _stageColor {
    switch (anomaly.stage.toLowerCase()) {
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

  @override
  Widget build(BuildContext context) {
    final stageColor = _stageColor;
    // Uniform outer border (no asymmetric border + borderRadius assertion).
    // The colored left accent is a plain strip inside the ClipRRect.
    return Container(
      decoration: AppColors.gradientCardDecoration(
          gradient: AppColors.cardGradientMedium),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(15),
        child: IntrinsicHeight(
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              // Left accent bar (semantic stage color)
              Container(width: 4, color: stageColor),
              // Card content
              Expanded(
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Row(
                    children: [
                      Container(
                        width: 40,
                        height: 40,
                        decoration: BoxDecoration(
                          color: Colors.white.withAlpha(40),
                          borderRadius: BorderRadius.circular(10),
                        ),
                        child: const Icon(Icons.coronavirus_rounded,
                            color: Colors.white, size: 20),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              anomaly.disease,
                              style: const TextStyle(
                                  color: Colors.white,
                                  fontWeight: FontWeight.bold,
                                  fontSize: 14),
                            ),
                            const SizedBox(height: 4),
                            Row(
                              children: [
                                Container(
                                  padding: const EdgeInsets.symmetric(
                                      horizontal: 6, vertical: 2),
                                  decoration: BoxDecoration(
                                    color: Colors.white.withAlpha(60),
                                    borderRadius: BorderRadius.circular(6),
                                  ),
                                  child: Text(
                                    anomaly.stage,
                                    style: TextStyle(
                                        color: stageColor,
                                        fontSize: 10,
                                        fontWeight: FontWeight.w600),
                                  ),
                                ),
                                const SizedBox(width: 8),
                                Text(
                                  _formatTime(anomaly.timestamp),
                                  style: TextStyle(
                                      color: Colors.white.withAlpha(220),
                                      fontSize: 11,
                                      fontWeight: FontWeight.w600),
                                ),
                              ],
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(width: 8),
                      Column(
                        mainAxisSize: MainAxisSize.min,
                        crossAxisAlignment: CrossAxisAlignment.end,
                        children: [
                          Text(
                            '${(anomaly.confidence * 100).toStringAsFixed(0)}%',
                            style: const TextStyle(
                                color: Colors.white,
                                fontWeight: FontWeight.bold,
                                fontSize: 16),
                          ),
                          Text(
                            'conf.',
                            style: TextStyle(
                                color: Colors.white.withAlpha(220),
                                fontSize: 10,
                                fontWeight: FontWeight.w600),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  String _formatTime(DateTime dt) {
    final diff = DateTime.now().difference(dt);
    if (diff.inSeconds < 60) return '${diff.inSeconds}s';
    if (diff.inMinutes < 60) return '${diff.inMinutes}m';
    return '${diff.inHours}h';
  }
}

// ── Mini map ──────────────────────────────────────────────────────────────────

class _MiniMap extends StatelessWidget {
  final RosService ros;
  const _MiniMap({required this.ros});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: AppColors.gradientCardDecoration(
          gradient: AppColors.cardGradientDark),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.map_rounded, color: Colors.white, size: 16),
              const SizedBox(width: 8),
              const Text('Robot Position',
                  style: TextStyle(
                      color: Colors.white,
                      fontWeight: FontWeight.bold,
                      fontSize: 13)),
            ],
          ),
          const SizedBox(height: 12),
          SizedBox(
            height: 140,
            child: CustomPaint(
              painter: _MiniMapPainter(
                ros.odomData,
                ros.lineProgress,
                ros.feederCount,
                ros.drinkerCount,
              ),
              child: const SizedBox.expand(),
            ),
          ),
          const SizedBox(height: 8),
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceAround,
            children: [
              _CoordChip('X', ros.odomData.x.toStringAsFixed(2)),
              _CoordChip('Y', ros.odomData.y.toStringAsFixed(2)),
              _CoordChip('θ',
                  '${(ros.odomData.theta * 180 / math.pi).toStringAsFixed(0)}°'),
            ],
          ),
        ],
      ),
    );
  }
}

class _CoordChip extends StatelessWidget {
  final String label;
  final String value;
  const _CoordChip(this.label, this.value);

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Text('$label: ',
            style: TextStyle(
                color: Colors.white.withAlpha(220),
                fontSize: 12,
                fontWeight: FontWeight.w600)),
        Text(value,
            style: const TextStyle(
                color: Colors.white,
                fontSize: 12,
                fontWeight: FontWeight.bold,
                fontFamily: 'monospace')),
      ],
    );
  }
}

class _MiniMapPainter extends CustomPainter {
  final OdomData odom;
  final Map<String, double> lineProgress;
  final int feederCount;
  final int drinkerCount;

  _MiniMapPainter(this.odom, this.lineProgress,
      [this.feederCount = 0, this.drinkerCount = 0]);

  int get totalLines => feederCount + drinkerCount;

  @override
  void paint(Canvas canvas, Size size) {
    // Transparent background (gradient card shows through)
    canvas.drawRRect(
        RRect.fromRectAndRadius(
            Offset.zero & size, const Radius.circular(8)),
        Paint()..color = Colors.white.withAlpha(15));

    // Farm boundary
    canvas.drawRRect(
      RRect.fromRectAndRadius(
          Rect.fromLTWH(8, 8, size.width - 16, size.height - 16),
          const Radius.circular(4)),
      Paint()
        ..color = Colors.white.withAlpha(80)
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.5,
    );

    const marginX = 20.0;
    const marginY = 20.0;
    final farmW = size.width  - marginX * 2;
    final farmH = size.height - marginY * 2;

    if (totalLines == 0) {
      // Empty state — no lines configured yet
      final tp = TextPainter(
        text: const TextSpan(
          text: 'Configure lines in Robot screen',
          style: TextStyle(color: Colors.white38, fontSize: 9),
        ),
        textDirection: TextDirection.ltr,
      )..layout(maxWidth: farmW);
      tp.paint(canvas, Offset(
        marginX + farmW / 2 - tp.width / 2,
        marginY + farmH / 2 - tp.height / 2,
      ));
    } else {
      // Dynamic lines — alternating feeder/drinker colors
      final lineSpacing = farmW / (totalLines + 1);
      int fi = 0, di = 0;
      for (int i = 0; i < totalLines; i++) {
        final lx       = marginX + lineSpacing * (i + 1);
        final progress = lineProgress['L${i + 1}'] ?? 0.0;

        final isFeeder = fi < feederCount && (di >= drinkerCount || fi <= di);
        if (isFeeder) { fi++; } else { di++; }

        // Pending (dim)
        canvas.drawLine(
          Offset(lx, marginY),
          Offset(lx, marginY + farmH),
          Paint()
            ..color = Colors.white.withAlpha(60)
            ..strokeWidth = 4.0,
        );

        // Completed portion (colored)
        if (progress > 0) {
          canvas.drawLine(
            Offset(lx, marginY + farmH),
            Offset(lx, marginY + farmH * (1.0 - progress)),
            Paint()
              ..color = Colors.white
              ..strokeWidth = 4,
          );
        }

        // Line label
        final tp = TextPainter(
          text: TextSpan(
            text: 'L${i + 1}',
            style: TextStyle(color: Colors.white.withAlpha(200), fontSize: 9),
          ),
          textDirection: TextDirection.ltr,
        )..layout();
        tp.paint(canvas, Offset(lx - tp.width / 2, marginY + farmH + 2));
      }
    }

    final scaleX = farmW / 10.0; // match _fieldW = 10 m
    final scaleY = farmH / 4.5;  // match _fieldH = 4.5 m
    final rx = marginX + odom.x.clamp(0, 10) * scaleX;
    final ry = marginY + odom.y.clamp(0, 4.5) * scaleY;

    // Glow
    canvas.drawCircle(Offset(rx, ry), 10,
        Paint()
          ..color = Colors.white.withAlpha(40)
          ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 8));

    // Robot dot
    canvas.drawCircle(Offset(rx, ry), 5, Paint()..color = Colors.white);

    // Direction
    canvas.drawLine(
      Offset(rx, ry),
      Offset(rx + 10 * math.cos(odom.theta), ry - 10 * math.sin(odom.theta)),
      Paint()
        ..color = Colors.white
        ..strokeWidth = 1.5,
    );
  }

  @override
  bool shouldRepaint(_MiniMapPainter old) =>
      old.odom != odom ||
      old.lineProgress != lineProgress ||
      old.feederCount != feederCount ||
      old.drinkerCount != drinkerCount;
}

// ── Health stats ──────────────────────────────────────────────────────────────

class _HealthStatsRow extends StatelessWidget {
  final RosService ros;
  const _HealthStatsRow({required this.ros});

  @override
  Widget build(BuildContext context) {
    final values   = ros.zoneHealth.values;
    final avg      = values.isEmpty ? 0.0 : values.reduce((a, b) => a + b) / values.length;
    final good     = values.where((v) => v >= 85).length;
    final warning  = values.where((v) => v >= 70 && v < 85).length;
    final critical = values.where((v) => v < 70).length;
    final entries  = ros.zoneHealth.entries.toList();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Row(
          children: [
            Icon(Icons.health_and_safety_rounded,
                color: Colors.white, size: 16),
            SizedBox(width: 8),
            Text('Zone Health',
                style: TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.bold,
                    fontSize: 13)),
          ],
        ),
        const SizedBox(height: 12),
        if (entries.isEmpty)
          SizedBox(
            height: 120,
            child: Center(
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Icon(Icons.grid_off_rounded,
                      color: Colors.white.withAlpha(80), size: 28),
                  const SizedBox(height: 8),
                  Text(
                    'No zones configured\nSet zone count in the Stats tab',
                    textAlign: TextAlign.center,
                    style: TextStyle(
                        color: Colors.white.withAlpha(120), fontSize: 12),
                  ),
                ],
              ),
            ),
          )
        else
          LayoutBuilder(
            builder: (context, constraints) {
              // Pad to 4 entries so the 2×2 gauge grid is always full.
              final padded = List<MapEntry<String, double>>.from(entries);
              while (padded.length < 4) {
                padded.add(const MapEntry('—', 0.0));
              }
              if (constraints.maxWidth < 600) {
                return _buildMobile(padded, avg, good, warning, critical);
              }
              return _buildDesktop(constraints, padded, avg, good, warning, critical);
            },
          ),
      ],
    );
  }

  Widget _buildMobile(
    List<MapEntry<String, double>> entries,
    double avg,
    int good,
    int warning,
    int critical,
  ) {
    const spacing = 8.0;
    return Column(
      children: [
        _HealthSummaryPanel(
          averageHealth: avg,
          goodZones:     good,
          warningZones:  warning,
          criticalZones: critical,
          isCompact:     true,
        ),
        const SizedBox(height: spacing),
        Row(
          children: [
            Expanded(child: AspectRatio(aspectRatio: 1, child: CircularGauge(
              percentage: entries[0].value, zoneName: entries[0].key))),
            const SizedBox(width: spacing),
            Expanded(child: AspectRatio(aspectRatio: 1, child: CircularGauge(
              percentage: entries[1].value, zoneName: entries[1].key))),
          ],
        ),
        const SizedBox(height: spacing),
        Row(
          children: [
            Expanded(child: AspectRatio(aspectRatio: 1, child: CircularGauge(
              percentage: entries[2].value, zoneName: entries[2].key))),
            const SizedBox(width: spacing),
            Expanded(child: AspectRatio(aspectRatio: 1, child: CircularGauge(
              percentage: entries[3].value, zoneName: entries[3].key))),
          ],
        ),
      ],
    );
  }

  Widget _buildDesktop(
    BoxConstraints constraints,
    List<MapEntry<String, double>> entries,
    double avg,
    int good,
    int warning,
    int critical,
  ) {
    const summaryWidth = 150.0;
    const spacing      = 12.0;
    final gridWidth    = constraints.maxWidth - summaryWidth - spacing;
    final gaugeSize    = (gridWidth - spacing) / 2;
    final totalHeight  = gaugeSize * 2 + spacing;

    return SizedBox(
      height: totalHeight,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          SizedBox(
            width: summaryWidth,
            child: _HealthSummaryPanel(
              averageHealth: avg,
              goodZones:     good,
              warningZones:  warning,
              criticalZones: critical,
            ),
          ),
          const SizedBox(width: spacing),
          SizedBox(
            width:  gridWidth,
            height: totalHeight,
            child: Column(
              children: [
                Expanded(
                  child: Row(
                    children: [
                      Expanded(child: CircularGauge(
                        percentage: entries[0].value, zoneName: entries[0].key)),
                      const SizedBox(width: spacing),
                      Expanded(child: CircularGauge(
                        percentage: entries[1].value, zoneName: entries[1].key)),
                    ],
                  ),
                ),
                const SizedBox(height: spacing),
                Expanded(
                  child: Row(
                    children: [
                      Expanded(child: CircularGauge(
                        percentage: entries[2].value, zoneName: entries[2].key)),
                      const SizedBox(width: spacing),
                      Expanded(child: CircularGauge(
                        percentage: entries[3].value, zoneName: entries[3].key)),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

// ── Health summary panel ──────────────────────────────────────────────────────

class _HealthSummaryPanel extends StatefulWidget {
  final double averageHealth;
  final int    goodZones;
  final int    warningZones;
  final int    criticalZones;
  final bool   isCompact;

  const _HealthSummaryPanel({
    required this.averageHealth,
    required this.goodZones,
    required this.warningZones,
    required this.criticalZones,
    this.isCompact = false,
  });

  @override
  State<_HealthSummaryPanel> createState() => _HealthSummaryPanelState();
}

class _HealthSummaryPanelState extends State<_HealthSummaryPanel>
    with SingleTickerProviderStateMixin {
  late AnimationController _controller;
  late Animation<double>   _animation;
  double _fromAvg = 0;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1500),
    );
    _animation = Tween<double>(begin: 0, end: widget.averageHealth).animate(
        CurvedAnimation(parent: _controller, curve: Curves.easeOutCubic));
    _controller.forward();
  }

  @override
  void didUpdateWidget(_HealthSummaryPanel old) {
    super.didUpdateWidget(old);
    if (old.averageHealth != widget.averageHealth) {
      _fromAvg  = _animation.value;
      _animation = Tween<double>(begin: _fromAvg, end: widget.averageHealth)
          .animate(CurvedAnimation(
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
    return Container(
      padding: EdgeInsets.all(widget.isCompact ? 10 : 16),
      decoration: AppColors.gradientCardDecoration(
          gradient: AppColors.cardGradientDark),
      child: AnimatedBuilder(
        animation: _animation,
        builder: (context, _) {
          return widget.isCompact ? _buildCompact() : _buildFull();
        },
      ),
    );
  }

  Widget _buildCompact() {
    return Row(
      children: [
        Container(
          width: 40, height: 40,
          decoration: BoxDecoration(
            color: Colors.white.withAlpha(60),
            shape: BoxShape.circle,
          ),
          child: const Icon(Icons.favorite_rounded, color: Colors.white, size: 22),
        ),
        const SizedBox(width: 10),
        Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text('Average',
                style: TextStyle(
                    color: Colors.white.withAlpha(220),
                    fontSize: 11,
                    fontWeight: FontWeight.bold)),
            Row(
              crossAxisAlignment: CrossAxisAlignment.baseline,
              textBaseline: TextBaseline.alphabetic,
              children: [
                Text(
                  _animation.value.toStringAsFixed(0),
                  style: const TextStyle(
                      color: Colors.white, fontSize: 26,
                      fontWeight: FontWeight.w900, height: 1.0),
                ),
                const Text('%',
                    style: TextStyle(
                        color: Colors.white, fontSize: 14,
                        fontWeight: FontWeight.w700)),
              ],
            ),
            Row(
              children: [
                const Icon(Icons.trending_flat_rounded,
                    color: Colors.white, size: 12),
                const SizedBox(width: 3),
                Text('Stable',
                    style: TextStyle(
                        color: Colors.white.withAlpha(220),
                        fontSize: 10,
                        fontWeight: FontWeight.w600)),
              ],
            ),
          ],
        ),
        const Spacer(),
        Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.end,
          children: [
            _StatLine(icon: Icons.check_circle_rounded,
                label: '${widget.goodZones} good'),
            if (widget.warningZones > 0) ...[
              const SizedBox(height: 2),
              _StatLine(icon: Icons.warning_rounded,
                  label: '${widget.warningZones} avg'),
            ],
            if (widget.criticalZones > 0) ...[
              const SizedBox(height: 2),
              _StatLine(icon: Icons.error_rounded,
                  label: '${widget.criticalZones} crit'),
            ],
          ],
        ),
      ],
    );
  }

  Widget _buildFull() {
    return Column(
      mainAxisAlignment: MainAxisAlignment.spaceAround,
      children: [
        Container(
          width: 52, height: 52,
          decoration: BoxDecoration(
            color: Colors.white.withAlpha(60),
            shape: BoxShape.circle,
          ),
          child: const Icon(Icons.favorite_rounded,
              color: Colors.white, size: 28),
        ),
        const SizedBox(height: 8),
        Text('Average',
            style: TextStyle(
                color: Colors.white.withAlpha(220),
                fontSize: 13,
                fontWeight: FontWeight.bold)),
        const SizedBox(height: 4),
        Row(
          mainAxisAlignment: MainAxisAlignment.center,
          crossAxisAlignment: CrossAxisAlignment.baseline,
          textBaseline: TextBaseline.alphabetic,
          children: [
            Text(
              _animation.value.toStringAsFixed(0),
              style: const TextStyle(
                  color: Colors.white, fontSize: 36,
                  fontWeight: FontWeight.w900, height: 1.0),
            ),
            const Text('%',
                style: TextStyle(
                    color: Colors.white, fontSize: 20,
                    fontWeight: FontWeight.w700)),
          ],
        ),
        const SizedBox(height: 6),
        Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            const Icon(Icons.trending_flat_rounded,
                color: Colors.white, size: 14),
            const SizedBox(width: 4),
            Text('Stable',
                style: TextStyle(
                    color: Colors.white.withAlpha(220),
                    fontSize: 11,
                    fontWeight: FontWeight.w600)),
          ],
        ),
        const SizedBox(height: 10),
        Divider(
            color: Colors.white.withAlpha(80),
            height: 1, indent: 12, endIndent: 12),
        const SizedBox(height: 10),
        _StatLine(icon: Icons.check_circle_rounded,
            label: '${widget.goodZones} good'),
        if (widget.warningZones > 0) ...[
          const SizedBox(height: 4),
          _StatLine(icon: Icons.warning_rounded,
              label: '${widget.warningZones} average'),
        ],
        if (widget.criticalZones > 0) ...[
          const SizedBox(height: 4),
          _StatLine(icon: Icons.error_rounded,
              label: '${widget.criticalZones} critical'),
        ],
      ],
    );
  }
}

class _StatLine extends StatelessWidget {
  final IconData icon;
  final String   label;

  const _StatLine({required this.icon, required this.label});

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        Icon(icon, color: Colors.white, size: 13),
        const SizedBox(width: 4),
        Text(
          label,
          style: const TextStyle(
            color:      Colors.white,
            fontSize:   11,
            fontWeight: FontWeight.w700,
          ),
        ),
      ],
    );
  }
}
