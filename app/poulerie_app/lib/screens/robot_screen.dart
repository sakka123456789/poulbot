import 'dart:async';
import 'dart:convert';
import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'package:flutter/scheduler.dart';
import 'package:web_socket_channel/web_socket_channel.dart';
import 'package:provider/provider.dart';
import '../services/ros_service.dart';
import '../widgets/app_background.dart';
import '../widgets/app_theme.dart';

// ═══════════════════════════════════════════════════════════════════════════
// RobotScreen
// ═══════════════════════════════════════════════════════════════════════════

class RobotScreen extends StatefulWidget {
  const RobotScreen({super.key});

  @override
  State<RobotScreen> createState() => _RobotScreenState();
}

class _RobotScreenState extends State<RobotScreen>
    with SingleTickerProviderStateMixin {

  WebSocketChannel? _channel;
  DateTime _lastUpdate = DateTime.fromMillisecondsSinceEpoch(0);

  // Target position — updated from ROS2 ~10 Hz (never drives setState directly)
  double _targetX     = 0.0;
  double _targetY     = 0.0;
  double _targetTheta = 0.0;

  // Display position — smoothly interpolated at 60 fps by ticker
  double _displayX     = 0.0;
  double _displayY     = 0.0;
  double _displayTheta = 0.0;

  Ticker? _ticker;

  // ── Odometry gate — progress/highlight only after real data arrives ────────
  bool _hasRealOdom = false;

  // ── Internal PPO animation ────────────────────────────────────────────────
  static const double _fieldH   = 4.5;   // real field height in metres
  static const double _simSpeed = 0.2;  // m/s (same as Gazebo V_LIN)
  static const double _simDt    = 0.05;  // 50 ms tick → 20 fps

  bool   _simRunning = false;
  int    _simLineIdx = 0;    // current line index (0-based)
  bool   _simGoingUp = true; // true = y increasing
  double _simX       = 0.0;
  double _simY       = 0.0;
  double _simTheta   = 0.0;
  Timer? _simTimer;

  // ── Farm configuration ────────────────────────────────────────────────────
  int _feederCount  = 0; // mangeoire lines — starts empty until user enters count
  int _drinkerCount = 0; // pipette / abreuvoir lines

  final TextEditingController _feederCtrl  = TextEditingController(text: '');
  final TextEditingController _drinkerCtrl = TextEditingController(text: '');

  // ── Lifecycle ─────────────────────────────────────────────────────────────

  @override
  void initState() {
    super.initState();
    // Place robot on first vertical line at entrance level
    _targetX  = _firstLineX;
    _displayX = _firstLineX;
    _targetY  = 0.0;
    _displayY = 0.0;
    _ticker = createTicker((_) => _interpolate());
    _ticker!.start();
    _connect();
  }

  @override
  void dispose() {
    _ticker?.dispose();
    _simTimer?.cancel();
    _channel?.sink.close();
    _feederCtrl.dispose();
    _drinkerCtrl.dispose();
    super.dispose();
  }

  // ── Interpolation — THE ONLY PLACE setState is called ─────────────────────

  void _interpolate() {
    const alpha = 0.15;
    setState(() {
      _displayX     += (_targetX     - _displayX)     * alpha;
      _displayY     += (_targetY     - _displayY)     * alpha;
      _displayTheta += (_targetTheta - _displayTheta) * alpha;
    });
  }

  // ── WebSocket connection ──────────────────────────────────────────────────

  void _connect() {
    _channel?.sink.close();
    try {
      _channel = WebSocketChannel.connect(
          Uri.parse('ws://192.168.1.161:9090'));
      _channel!.sink.add(jsonEncode({
        'op':    'subscribe',
        'topic': '/odom',
        'type':  'nav_msgs/Odometry',
      }));
      _channel!.stream.listen(
        _onMessage,
        onError: (_) {},
        onDone:  ()  {},
      );
    } catch (_) {}
  }

  // ── Message handler — NO setState here ───────────────────────────────────

  void _onMessage(dynamic raw) {
    // 1. Throttle: max 1 update per 80 ms
    final now = DateTime.now();
    if (now.difference(_lastUpdate).inMilliseconds < 80) return;
    _lastUpdate = now;

    try {
      final data = jsonDecode(raw as String);

      // 2. Filter: only 'publish' op messages
      if (data['op'] != 'publish') return;

      final pos = data['msg']['pose']['pose']['position'];
      final ori = data['msg']['pose']['pose']['orientation'];

      final newX     = (pos['x'] as num).toDouble();
      final newY     = (pos['y'] as num).toDouble();
      final qz       = (ori['z'] as num).toDouble();
      final qw       = (ori['w'] as num).toDouble();
      final newTheta = 2.0 * math.atan2(qz, qw);

      // 3. Delta threshold: ignore micro-noise < 2 cm
      if ((newX - _targetX).abs() < 0.02 &&
          (newY - _targetY).abs() < 0.02) { return; }

      // 4. Update ONLY targets — ticker handles the rest
      _targetX     = newX;
      _targetY     = newY;
      _targetTheta = newTheta;
      _hasRealOdom = true;
      // Real robot takes over — stop internal simulation
      if (_simRunning) _stopSimulation();
    } catch (_) {}
  }

  // ── Derived state ─────────────────────────────────────────────────────────

  // Total field length (matches PoulaillerPainter)
  static const double _fieldW = 10.0;

  /// Canvas X position (in field metres) of the first vertical line.
  double get _firstLineX {
    final total = _feederCount + _drinkerCount;
    if (total == 0) return 0.0;
    // First line to the RIGHT of the entrance (entrance at _fieldW/2 = 5.0m)
    final spacing = _fieldW / (total + 1);
    final centerX = _fieldW / 2;
    for (int i = 1; i <= total; i++) {
      if (spacing * i > centerX) return spacing * i;
    }
    return spacing * total; // fallback: last line
  }

  /// Which line segment the robot is currently on, based on X position.
  int get _currentLineIdx {
    if (!_hasRealOdom) return -1; // -1 = no line highlighted before real data
    final total = _feederCount + _drinkerCount;
    if (total == 0) return -1;
    final lineWidth = _fieldW / total;
    return (_displayX / lineWidth).floor().clamp(0, total - 1);
  }

  /// Progress [0..1] of robot through segment [lineIdx] of [totalLines].
  double _computeLineProgress(int lineIdx, int totalLines) {
    if (!_hasRealOdom) return 0.0; // freeze at 0% until real odometry arrives
    if (totalLines == 0) return 0.0;
    final lineWidth  = _fieldW / totalLines;
    final lineStartX = lineIdx * lineWidth;
    final lineEndX   = (lineIdx + 1) * lineWidth;
    if (_displayX < lineStartX) return 0.0;
    if (_displayX > lineEndX)   return 1.0;
    return (_displayX - lineStartX) / lineWidth;
  }

  // ── Internal simulation ───────────────────────────────────────────────────

  double _getLineX(int lineIdx) {
    final total = _feederCount + _drinkerCount;
    if (total == 0) return 0.0;
    return _fieldW / (total + 1) * (lineIdx + 1);
  }

  void _startSimulation() {
    final total = _feederCount + _drinkerCount;
    if (total == 0) return;
    _simTimer?.cancel();

    // Find line index matching _firstLineX (first line right of entrance)
    final spacing = _fieldW / (total + 1);
    final startX  = _firstLineX;
    int startIdx  = 0;
    for (int i = 0; i < total; i++) {
      if ((spacing * (i + 1) - startX).abs() < 0.01) {
        startIdx = i;
        break;
      }
    }

    _simLineIdx = startIdx;
    _simGoingUp = true;
    _simX       = startX;
    _simY       = 0.0;
    _simTheta   = math.pi / 2; // pointing up (north)
    setState(() => _simRunning = true);
    _simTimer = Timer.periodic(
      const Duration(milliseconds: 50),
      (_) => _updateSimulation(),
    );
  }

  void _stopSimulation() {
    _simTimer?.cancel();
    _simTimer = null;
    setState(() => _simRunning = false);
  }

  void _updateSimulation() {
    if (!mounted) return;
    final total = _feederCount + _drinkerCount;
    if (total == 0) { _stopSimulation(); return; }

    final step = _simSpeed * _simDt;

    if (_simGoingUp) {
      _simY    += step;
      _simTheta = math.pi / 2;   // north

      if (_simY >= _fieldH) {
        _simY = _fieldH;
        if (_simLineIdx >= total - 1) {
          // All lines done → restart from beginning
          _simLineIdx = 0;
          _simGoingUp = true;
          _simX       = _getLineX(0);
          _simY       = 0.0;
        } else {
          _simLineIdx++;
          _simX       = _getLineX(_simLineIdx);
          _simGoingUp = false;
        }
      }
    } else {
      _simY    -= step;
      _simTheta = -math.pi / 2;  // south

      if (_simY <= 0.0) {
        _simY = 0.0;
        if (_simLineIdx >= total - 1) {
          // All lines done → restart from beginning
          _simLineIdx = 0;
          _simGoingUp = true;
          _simX       = _getLineX(0);
          _simY       = 0.0;
        } else {
          _simLineIdx++;
          _simX       = _getLineX(_simLineIdx);
          _simGoingUp = true;
        }
      }
    }

    // Build per-line progress map
    final progress = <String, double>{};
    for (int i = 0; i < total; i++) {
      if (i < _simLineIdx) {
        progress['L${i + 1}'] = 1.0;
      } else if (i == _simLineIdx) {
        progress['L${i + 1}'] =
            _simGoingUp ? _simY / _fieldH : 1.0 - _simY / _fieldH;
      } else {
        progress['L${i + 1}'] = 0.0;
      }
    }
    context.read<RosService>().updateLineProgress(
        progress, 'L${_simLineIdx + 1}');

    setState(() {
      _targetX      = _simX;
      _targetY      = _simY;
      _targetTheta  = _simTheta;
      _hasRealOdom  = true;
    });
  }

  // ── Build ─────────────────────────────────────────────────────────────────

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.transparent, // AppBackground shows through

      // ── AppBar ─────────────────────────────────────────────────────────────
      appBar: gradientAppBar(title: 'Robot'),

      body: AppBackground(child: SingleChildScrollView(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [

            // ── 1. Farm Configuration Card ─────────────────────────────────
            Container(
              margin: const EdgeInsets.fromLTRB(16, 16, 16, 0),
              padding: const EdgeInsets.all(20),
              decoration: BoxDecoration(
                color: Colors.white.withAlpha(15),
                borderRadius: BorderRadius.circular(16),
                border: Border.all(
                    color: const Color(0xFF1D9E75).withAlpha(60)),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  // Header
                  Row(children: [
                    Container(
                      padding: const EdgeInsets.all(8),
                      decoration: BoxDecoration(
                        color: const Color(0xFF1D9E75).withAlpha(30),
                        borderRadius: BorderRadius.circular(8),
                      ),
                      child: const Icon(Icons.tune,
                          color: Color(0xFF1D9E75), size: 20),
                    ),
                    const SizedBox(width: 8),
                    const Text('Farm Configuration',
                        style: TextStyle(
                            color: Colors.white,
                            fontWeight: FontWeight.bold,
                            fontSize: 16)),
                  ]),
                  const SizedBox(height: 16),
                  // Inputs row
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                    children: [
                      // ── Mangeoire ─────────────────────────────────────
                      Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          const Text('Feeder',
                              style: TextStyle(
                                  color: Color(0xFFEF9F27),
                                  fontSize: 16,
                                  fontWeight: FontWeight.bold)),
                          const SizedBox(height: 10),
                          Container(
                            width: 90,
                            height: 50,
                            decoration: BoxDecoration(
                              color: const Color(0xFF064e3b),
                              borderRadius: BorderRadius.circular(10),
                              border: Border.all(
                                  color: const Color(0xFF10b981),
                                  width: 1.5),
                            ),
                            child: TextField(
                              controller: _feederCtrl,
                              keyboardType: TextInputType.number,
                              textAlign: TextAlign.center,
                              style: const TextStyle(
                                  color: Colors.white,
                                  fontSize: 20,
                                  fontWeight: FontWeight.bold),
                              decoration: const InputDecoration(
                                isDense: true,
                                contentPadding: EdgeInsets.symmetric(
                                    horizontal: 4, vertical: 14),
                                border: InputBorder.none,
                                enabledBorder: InputBorder.none,
                                focusedBorder: InputBorder.none,
                                hintText: '0',
                                hintStyle: TextStyle(
                                    color: Colors.white38, fontSize: 20),
                              ),
                              onSubmitted: (val) {
                                _stopSimulation();
                                final n = int.tryParse(val) ?? 0;
                                setState(() {
                                  _feederCount = n.clamp(0, 20);
                                  _targetX  = _firstLineX;
                                  _displayX = _firstLineX;
                                });
                                context.read<RosService>().setLineConfig(
                                    _feederCount, _drinkerCount);
                              },
                            ),
                          ),
                        ],
                      ),
                      // Divider
                      Container(
                          width: 1,
                          height: 60,
                          color: Colors.white.withAlpha(30)),
                      // ── Pipette ───────────────────────────────────────
                      Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          const Text('Drinker',
                              style: TextStyle(
                                  color: Color(0xFF378ADD),
                                  fontSize: 16,
                                  fontWeight: FontWeight.bold)),
                          const SizedBox(height: 10),
                          Container(
                            width: 90,
                            height: 50,
                            decoration: BoxDecoration(
                              color: const Color(0xFF064e3b),
                              borderRadius: BorderRadius.circular(10),
                              border: Border.all(
                                  color: const Color(0xFF10b981),
                                  width: 1.5),
                            ),
                            child: TextField(
                              controller: _drinkerCtrl,
                              keyboardType: TextInputType.number,
                              textAlign: TextAlign.center,
                              style: const TextStyle(
                                  color: Colors.white,
                                  fontSize: 20,
                                  fontWeight: FontWeight.bold),
                              decoration: const InputDecoration(
                                isDense: true,
                                contentPadding: EdgeInsets.symmetric(
                                    horizontal: 4, vertical: 14),
                                border: InputBorder.none,
                                enabledBorder: InputBorder.none,
                                focusedBorder: InputBorder.none,
                                hintText: '0',
                                hintStyle: TextStyle(
                                    color: Colors.white38, fontSize: 20),
                              ),
                              onSubmitted: (val) {
                                _stopSimulation();
                                final n = int.tryParse(val) ?? 0;
                                setState(() {
                                  _drinkerCount = n.clamp(0, 20);
                                  _targetX  = _firstLineX;
                                  _displayX = _firstLineX;
                                });
                                context.read<RosService>().setLineConfig(
                                    _feederCount, _drinkerCount);
                              },
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                  const SizedBox(height: 16),
                  // ── Start / Stop simulation button ─────────────────────
                  Row(
                    mainAxisAlignment: MainAxisAlignment.end,
                    children: [
                      GestureDetector(
                        onTap: _simRunning
                            ? _stopSimulation
                            : _startSimulation,
                        child: Container(
                          padding: const EdgeInsets.symmetric(
                              horizontal: 16, vertical: 10),
                          decoration: BoxDecoration(
                            color: _simRunning
                                ? Colors.red.withAlpha(30)
                                : const Color(0xFF1D9E75).withAlpha(30),
                            borderRadius: BorderRadius.circular(10),
                            border: Border.all(
                              color: _simRunning
                                  ? Colors.red
                                  : const Color(0xFF1D9E75),
                              width: 1.5,
                            ),
                          ),
                          child: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Icon(
                                _simRunning
                                    ? Icons.stop_rounded
                                    : Icons.play_arrow_rounded,
                                color: _simRunning
                                    ? Colors.red
                                    : const Color(0xFF1D9E75),
                                size: 20,
                              ),
                              const SizedBox(width: 6),
                              Text(
                                _simRunning ? 'Stop' : 'Start',
                                style: TextStyle(
                                  color: _simRunning
                                      ? Colors.red
                                      : const Color(0xFF1D9E75),
                                  fontWeight: FontWeight.bold,
                                  fontSize: 14,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),

            // ── 2. Legend Row ──────────────────────────────────────────────
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  _LegendDot(
                      color: const Color(0xFFEF9F27), label: 'Feeder'),
                  const SizedBox(width: 32),
                  _LegendDot(
                      color: const Color(0xFF378ADD), label: 'Drinker'),
                  const SizedBox(width: 32),
                  _LegendDot(
                      color: const Color(0xFF1D9E75), label: 'Robot'),
                ],
              ),
            ),

            // ── 3. Building Plan Map ────────────────────────────────────────
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16),
              child: AspectRatio(
                aspectRatio: 1.6,
                child: CustomPaint(
                  painter: PoulaillerPainter(
                    x:            _displayX,
                    y:            _displayY,
                    theta:        _displayTheta,
                    feederCount:  _feederCount,
                    drinkerCount: _drinkerCount,
                  ),
                ),
              ),
            ),

            // ── 4. Live Trajectory Bar ──────────────────────────────────────
            Container(
              margin: const EdgeInsets.only(top: 8),
              color: Colors.white.withAlpha(15),
              padding: const EdgeInsets.symmetric(
                  horizontal: 16, vertical: 14),
              child: Row(children: [
                const Icon(Icons.timeline_rounded,
                    size: 18, color: Color(0xFF10b981)),
                const SizedBox(width: 6),
                const Text('Live Trajectory',
                    style: TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.bold,
                        color: Color(0xFF10b981))),
                const Spacer(),
                Text(
                  'Lines: ${_feederCount + _drinkerCount}',
                  style: const TextStyle(
                      color: Color(0xFF10b981), fontSize: 13),
                ),
                const SizedBox(width: 16),
                _TrajValue('X', '${_displayX.toStringAsFixed(2)}m'),
                const SizedBox(width: 16),
                _TrajValue('Y', '${_displayY.toStringAsFixed(2)}m'),
                const SizedBox(width: 16),
                _TrajValue(
                  'θ',
                  '${(_displayTheta * 180 / math.pi).toStringAsFixed(1)}°',
                ),
              ]),
            ),

            // ── 6. Line Progress Section ────────────────────────────────────
            Container(
              margin: const EdgeInsets.fromLTRB(16, 4, 16, 4),
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: Colors.white.withAlpha(15),
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: Colors.white.withAlpha(20)),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Row(children: [
                    Icon(Icons.route_rounded,
                        color: Color(0xFF1D9E75), size: 16),
                    SizedBox(width: 8),
                    Text('Line Progress',
                        style: TextStyle(
                            color: Colors.white,
                            fontSize: 14,
                            fontWeight: FontWeight.bold)),
                  ]),
                  const SizedBox(height: 14),
                  ...() {
                    final total = _feederCount + _drinkerCount;
                    if (total == 0) {
                      return [
                        const Center(
                          child: Padding(
                            padding: EdgeInsets.symmetric(vertical: 12),
                            child: Text(
                              'Enter line count above to see progress',
                              style: TextStyle(
                                  color: Colors.white54, fontSize: 12),
                            ),
                          ),
                        ),
                      ];
                    }
                    int fi = 0, di = 0;
                    return List.generate(total, (i) {
                      final isFeeder =
                          fi < _feederCount &&
                          (di >= _drinkerCount || fi <= di);
                      if (isFeeder) { fi++; } else { di++; }
                      final color = isFeeder
                          ? const Color(0xFFEF9F27) // orange — mangeoire
                          : const Color(0xFF378ADD); // blue  — pipette
                      return Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          _LineProgressBar(
                            label: 'L${i + 1}',
                            color: color,
                            progress: _computeLineProgress(i, total),
                            isCurrent: _hasRealOdom && _currentLineIdx == i,
                          ),
                          if (i < total - 1) const SizedBox(height: 14),
                        ],
                      );
                    });
                  }(),
                ],
              ),
            ),

            const SizedBox(height: 20),
          ],
        ),      // Column
      )),       // SingleChildScrollView + AppBackground
    );
  }
}

// ═══════════════════════════════════════════════════════════════════════════
// _TrajValue — inline label + value with green label colour
// ═══════════════════════════════════════════════════════════════════════════

class _TrajValue extends StatelessWidget {
  final String label;
  final String value;
  const _TrajValue(this.label, this.value);

  @override
  Widget build(BuildContext context) {
    return RichText(
      text: TextSpan(
        style: const TextStyle(fontSize: 14, color: Colors.white),
        children: [
          TextSpan(
              text: '$label:',
              style: const TextStyle(
                  color: Color(0xFF10b981),
                  fontWeight: FontWeight.bold,
                  fontSize: 14)),
          TextSpan(text: ' $value'),
        ],
      ),
    );
  }
}

// ═══════════════════════════════════════════════════════════════════════════
// _LegendDot — short coloured bar + label
// ═══════════════════════════════════════════════════════════════════════════

class _LegendDot extends StatelessWidget {
  final Color color;
  final String label;
  const _LegendDot({required this.color, required this.label});

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(
          width: 24,
          height: 4,
          decoration: BoxDecoration(
              color: color, borderRadius: BorderRadius.circular(2)),
        ),
        const SizedBox(width: 8),
        Text(label,
            style: TextStyle(
                fontSize: 14, color: color, fontWeight: FontWeight.bold)),
      ],
    );
  }
}

// ═══════════════════════════════════════════════════════════════════════════
// _LineProgressBar — label + progress bar + percentage
// ═══════════════════════════════════════════════════════════════════════════

class _LineProgressBar extends StatelessWidget {
  final String label;
  final Color color;
  final double progress; // 0.0–1.0
  final bool isCurrent;

  const _LineProgressBar({
    required this.label,
    required this.color,
    required this.progress,
    required this.isCurrent,
  });

  @override
  Widget build(BuildContext context) {
    return Row(children: [
      // Label (fixed width)
      SizedBox(
        width: 72,
        child: Row(children: [
          if (isCurrent)
            Container(
              width: 6,
              height: 6,
              margin: const EdgeInsets.only(right: 4),
              decoration:
                  BoxDecoration(color: color, shape: BoxShape.circle),
            ),
          Expanded(
            child: Text(
              label,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                color: isCurrent ? Colors.white : Colors.white70,
                fontSize: 15,
                fontWeight:
                    isCurrent ? FontWeight.bold : FontWeight.w500,
              ),
            ),
          ),
        ]),
      ),
      const SizedBox(width: 8),
      // Progress bar
      Expanded(
        child: Stack(children: [
          // Background track
          Container(
            height: 10,
            decoration: BoxDecoration(
              color: Colors.white.withAlpha(15),
              borderRadius: BorderRadius.circular(4),
            ),
          ),
          // Filled portion
          FractionallySizedBox(
            widthFactor: progress.clamp(0.0, 1.0),
            child: Container(
              height: 10,
              decoration: BoxDecoration(
                color: color,
                borderRadius: BorderRadius.circular(4),
                boxShadow: isCurrent
                    ? [BoxShadow(color: color.withAlpha(100), blurRadius: 4)]
                    : null,
              ),
            ),
          ),
        ]),
      ),
      const SizedBox(width: 8),
      // Percentage
      SizedBox(
        width: 36,
        child: Text(
          '${(progress * 100).toStringAsFixed(0)}%',
          textAlign: TextAlign.right,
          style: TextStyle(
            color: isCurrent ? color : Colors.white60,
            fontSize: 13,
            fontWeight: FontWeight.w600,
          ),
        ),
      ),
    ]);
  }
}

// ═══════════════════════════════════════════════════════════════════════════
// PoulaillerPainter — dark-themed farm map (landscape 1.6)
// ═══════════════════════════════════════════════════════════════════════════

class PoulaillerPainter extends CustomPainter {
  final double x, y, theta;
  final int feederCount;
  final int drinkerCount;

  const PoulaillerPainter({
    required this.x,
    required this.y,
    required this.theta,
    required this.feederCount,
    required this.drinkerCount,
  });

  // Real field dimensions
  static const double _fieldW = 10.0; // X axis: 0 → 10 m
  static const double _fieldH = 4.5;  // Y axis: 0 → 4.5 m

  // Colours
  static const _green     = Color(0xFF10b981); // accent green
  static const _mangeoire = Color(0xFFEF9F27); // orange — feeder
  static const _pipette   = Color(0xFF378ADD); // blue   — drinker

  @override
  void paint(Canvas canvas, Size size) {
    // ── Margins ──────────────────────────────────────────────────────────────
    const marginLeft   = 8.0;  // no label margin — PPO lines removed
    const marginBottom = 26.0; // entrance door + label

    final drawW  = size.width  - marginLeft * 2; // symmetric side margins
    final drawH  = size.height - marginBottom;
    final scaleX = drawW / _fieldW;
    final scaleY = drawH / _fieldH;

    // ── 1. Farm rectangle — light mint fill ───────────────────────────────────
    final farmRect = Rect.fromLTWH(marginLeft, 0, drawW, drawH);

    canvas.drawRRect(
      RRect.fromRectAndRadius(farmRect, const Radius.circular(8)),
      Paint()..color = const Color(0xFFF0FDF4),
    );
    // Border
    canvas.drawRRect(
      RRect.fromRectAndRadius(farmRect, const Radius.circular(8)),
      Paint()
        ..color = const Color(0xFF10b981).withAlpha(128) // opacity 0.5
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.5,
    );

    // ── 2. Empty-state message when no lines are configured ──────────────────
    final totalLines = feederCount + drinkerCount;
    if (totalLines == 0) {
      final tp = TextPainter(
        text: const TextSpan(
          text: 'Enter line count above to configure',
          style: TextStyle(
            color: Color(0xFF10b981),
            fontSize: 11,
            fontWeight: FontWeight.w500,
          ),
        ),
        textDirection: TextDirection.ltr,
      )..layout(maxWidth: drawW);
      tp.paint(
        canvas,
        Offset(
          marginLeft + drawW / 2 - tp.width / 2,
          drawH / 2 - tp.height / 2,
        ),
      );
      return; // nothing else to draw — no lines, no robot
    }

    // ── 3. Feeder / drinker vertical lines (subtle, alternating F/D) ──────────
    canvas.save();
    canvas.clipRRect(
        RRect.fromRectAndRadius(farmRect, const Radius.circular(8)));
    if (totalLines > 0) {
      final spacing = drawW / (totalLines + 1);
      int fi = 0, di = 0;
      for (int i = 0; i < totalLines; i++) {
        final isFeeder =
            fi < feederCount && (di >= drinkerCount || fi <= di);
        final lineColor = isFeeder ? _mangeoire : _pipette;
        if (isFeeder) { fi++; } else { di++; }
        final lx = marginLeft + spacing * (i + 1);
        canvas.drawLine(
          Offset(lx, 0),
          Offset(lx, drawH),
          Paint()
            ..color = lineColor.withAlpha(128) // opacity 0.5
            ..strokeWidth = 1.0,
        );
      }
    }

    canvas.restore();

    // ── 3. Entrance door at bottom centre ─────────────────────────────────────
    const doorWidth = 36.0;
    final doorCenterX = marginLeft + drawW / 2;
    final doorPaint = Paint()
      ..color = _green
      ..strokeWidth = 2.5
      ..strokeCap = StrokeCap.round;

    // Left wall segment
    canvas.drawLine(
      Offset(marginLeft, drawH),
      Offset(doorCenterX - doorWidth / 2, drawH),
      doorPaint,
    );
    // Right wall segment
    canvas.drawLine(
      Offset(doorCenterX + doorWidth / 2, drawH),
      Offset(marginLeft + drawW, drawH),
      doorPaint,
    );
    // Left pillar
    canvas.drawRect(
      Rect.fromLTWH(doorCenterX - doorWidth / 2 - 7, drawH - 14, 7, 14),
      Paint()..color = _green.withAlpha(200),
    );
    // Right pillar
    canvas.drawRect(
      Rect.fromLTWH(doorCenterX + doorWidth / 2, drawH - 14, 7, 14),
      Paint()..color = _green.withAlpha(200),
    );
    // Header bar
    canvas.drawRect(
      Rect.fromLTWH(
          doorCenterX - doorWidth / 2 - 7, drawH - 18, doorWidth + 14, 4),
      Paint()..color = _green,
    );
    // Up arrow inside doorway
    final doorArrow = Path()
      ..moveTo(doorCenterX, drawH - 9)
      ..lineTo(doorCenterX - 4, drawH - 3)
      ..lineTo(doorCenterX + 4, drawH - 3)
      ..close();
    canvas.drawPath(doorArrow, Paint()..color = _green);

    // "▲ Entrance" label below farm
    final entrTp = TextPainter(
      text: const TextSpan(
        text: '▲ Entrance',
        style: TextStyle(
            color: _green, fontSize: 9, fontWeight: FontWeight.w600),
      ),
      textDirection: TextDirection.ltr,
    )..layout();
    entrTp.paint(
      canvas,
      Offset(doorCenterX - entrTp.width / 2, drawH + 7),
    );

    // ── 4. Robot — triangle pointing up ──────────────────────────────────────
    final rx = marginLeft + x.clamp(0.0, _fieldW) * scaleX;
    final ry = drawH - y.clamp(0.0, _fieldH) * scaleY;

    // Shadow
    final shadowPath = Path()
      ..moveTo(rx + 1.5, ry - 14 + 1.5)
      ..lineTo(rx - 9  + 1.5, ry + 7 + 1.5)
      ..lineTo(rx + 9  + 1.5, ry + 7 + 1.5)
      ..close();
    canvas.drawPath(shadowPath, Paint()..color = Colors.black.withAlpha(40));

    // Triangle body (green fill)
    final trianglePath = Path()
      ..moveTo(rx,      ry - 14) // top tip
      ..lineTo(rx - 9,  ry + 7)  // bottom left
      ..lineTo(rx + 9,  ry + 7)  // bottom right
      ..close();
    canvas.drawPath(trianglePath, Paint()..color = _green);

    // White outline
    canvas.drawPath(
      trianglePath,
      Paint()
        ..color = Colors.white.withAlpha(200)
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.5,
    );
  }

  @override
  bool shouldRepaint(PoulaillerPainter old) =>
      old.x != x ||
      old.y != y ||
      old.theta != theta ||
      old.feederCount != feederCount ||
      old.drinkerCount != drinkerCount;
}
