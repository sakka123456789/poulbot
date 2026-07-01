import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_tts/flutter_tts.dart';
import 'package:http/http.dart' as http;
import 'package:provider/provider.dart';
import 'package:speech_to_text/speech_to_text.dart';

import 'package:intl/intl.dart';

import '../main.dart';
import '../services/pdf_report_service.dart';
import '../services/ros_service.dart';
import '../services/settings_service.dart';
import '../widgets/app_background.dart';

// ── Message model ─────────────────────────────────────────────────────────────

class _Msg {
  final String text;
  final bool isUser;
  final bool isError;
  final String? intent;
  final DateTime time;

  _Msg({
    required this.text,
    required this.isUser,
    this.isError = false,
    this.intent,
  }) : time = DateTime.now();
}

// ── Screen ────────────────────────────────────────────────────────────────────

class AgentScreen extends StatefulWidget {
  const AgentScreen({super.key});

  @override
  State<AgentScreen> createState() => _AgentScreenState();
}

class _AgentScreenState extends State<AgentScreen>
    with SingleTickerProviderStateMixin {
  static const _baseUrl = 'http://127.0.0.1:5000';
  static const _apiUrl  = '$_baseUrl/agent/command';

  final SpeechToText _stt = SpeechToText();
  final FlutterTts _tts = FlutterTts();
  final TextEditingController _textCtrl = TextEditingController();
  final ScrollController _scrollCtrl = ScrollController();

  late AnimationController _pulseCtrl;

  bool _sttAvailable = false;
  bool _isListening = false;
  bool _isLoading = false;
  bool _isSpeaking = false;
  String _liveText = '';

  bool get _ttsSupported => !Platform.isLinux && !Platform.isWindows;

  final List<_Msg> _messages = [];

  // Conversation memory (sent to backend with each request)
  final List<Map<String, String>> _conversationHistory = [];

  // Mission tracking
  final DateTime _missionStart = DateTime.now();

  // Auto-alert polling
  Timer? _alertTimer;
  final Map<String, DateTime> _lastAlertTime = {};

  @override
  void initState() {
    super.initState();
    _pulseCtrl = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 900),
    )..repeat(reverse: true);
    _initStt();
    if (_ttsSupported) _initTts();
    _startAlertMonitor();
  }

  void _startAlertMonitor() {
    _alertTimer = Timer.periodic(const Duration(seconds: 10), (_) {
      if (mounted) _checkAlerts();
    });
  }

  bool _shouldAlert(String key) {
    final last = _lastAlertTime[key];
    const cooldown = Duration(minutes: 10);
    if (last == null || DateTime.now().difference(last) > cooldown) {
      _lastAlertTime[key] = DateTime.now();
      return true;
    }
    return false;
  }

  void _checkAlerts() {
    final ros = context.read<RosService>();

    // Alert: sick chickens — only count anomalies from the last 5 minutes
    final now = DateTime.now();
    final recentAnomalies = ros.anomalies.where(
      (a) => now.difference(a.timestamp).inMinutes < 5,
    ).toList();
    final sick = recentAnomalies.where(
      (a) => !['healthy', 'normal', 'sain'].contains(a.disease.toLowerCase()),
    ).length;
    if (sick > 3 && _shouldAlert('sick_chickens')) {
      _addAlert('Alert! $sick sick chickens detected. Sending email report now.');
    }

    // Alert: fresh obstacle scan found obstacles
    final obsTime = ros.lastObstacleTime;
    if (ros.lastObstacleTotal > 0 && obsTime != null) {
      final fresh = DateTime.now().difference(obsTime).inSeconds < 20;
      if (fresh) {
        final names = ros.lastObstacles
            .map((o) => o['nom']?.toString() ?? '')
            .where((n) => n.isNotEmpty)
            .take(3)
            .join(', ');
        if (_shouldAlert('obstacles_fixed')) {
          _addAlert('Warning! ${ros.lastObstacleTotal} obstacle(s) detected: $names.');
        }
      }
    }

    // Alert: camera lost while ROS is connected
    if (ros.isConnected && ros.cameraFrame == null) {
      if (_shouldAlert('camera_lost')) {
        _addAlert('Warning! Camera feed lost. No image received from robot.');
      }
    } else {
      _lastAlertTime.remove('camera_lost');
    }
  }

  void _addAlert(String text) {
    setState(() => _messages.add(_Msg(text: text, isUser: false, intent: 'alert')));
    _scrollToBottom();
    if (_ttsSupported) _tts.speak(text);
  }

  Future<void> _initStt() async {
    if (Platform.isLinux || Platform.isWindows) return;
    final ok = await _stt.initialize(
      onStatus: (status) {
        if (!mounted) return;
        if (status == 'done' || status == 'notListening') {
          final captured = _liveText.trim();
          setState(() {
            _isListening = false;
            _liveText = '';
          });
          if (captured.isNotEmpty) _sendCommand(captured);
        }
      },
      onError: (_) {
        if (mounted) setState(() => _isListening = false);
      },
    );
    if (mounted) setState(() => _sttAvailable = ok);
  }

  Future<void> _initTts() async {
    await _tts.setLanguage('en-US');
    await _tts.setSpeechRate(0.48);
    await _tts.setVolume(1.0);
    await _tts.setPitch(1.0);
    _tts.setStartHandler(() {
      if (mounted) setState(() => _isSpeaking = true);
    });
    _tts.setCompletionHandler(() {
      if (mounted) setState(() => _isSpeaking = false);
    });
    _tts.setCancelHandler(() {
      if (mounted) setState(() => _isSpeaking = false);
    });
  }

  Future<void> _toggleListening() async {
    if (Platform.isLinux || Platform.isWindows) {
      _showSnack('Microphone not available on this device.');
      return;
    }
    if (_isListening) {
      await _stt.stop();
      setState(() => _isListening = false);
      return;
    }
    if (!_sttAvailable) {
      _showSnack('Microphone not available on this device.');
      return;
    }
    setState(() {
      _isListening = true;
      _liveText = '';
    });
    await _stt.listen(
      localeId: 'fr_FR',
      pauseFor: const Duration(seconds: 3),
      listenOptions: SpeechListenOptions(
        listenMode: ListenMode.confirmation,
      ),
      onResult: (r) {
        if (mounted) setState(() => _liveText = r.recognizedWords);
      },
    );
  }

  Future<http.Response> _postWithRetry(
      Uri uri, Map<String, String> headers, String body) async {
    try {
      return await http
          .post(uri, headers: headers, body: body)
          .timeout(const Duration(seconds: 45));
    } catch (_) {
      await Future.delayed(const Duration(seconds: 2));
      return await http
          .post(uri, headers: headers, body: body)
          .timeout(const Duration(seconds: 45));
    }
  }

  Future<void> _sendCommand(String text) async {
    final trimmed = text.trim();
    if (trimmed.isEmpty) return;
    if (_isLoading) return;
    _textCtrl.clear();

    setState(() {
      _messages.add(_Msg(text: trimmed, isUser: true));
      _isLoading = true;
    });
    _scrollToBottom();

    // Trigger obstacle detection when user asks about obstacles OR requests status
    final ros = context.read<RosService>();
    final lower = trimmed.toLowerCase();
    const obstacleKeywords = [
      'obstacle', 'obstacles', 'détect', 'detect', 'devant', 'front',
      'bloqu', 'block', 'objet', 'object', 'chemin', 'path', 'voir',
      'capture', 'analyse', 'analyze', 'scan', 'camera', 'caméra',
    ];
    const statusKeywords = [
      'status', 'statut', 'état', 'situation', 'overview',
      'give me', 'what is', 'current', 'summary',
    ];
    final needsObstacleScan = obstacleKeywords.any((kw) => lower.contains(kw))
        || statusKeywords.any((kw) => lower.contains(kw));
    if (needsObstacleScan) {
      ros.requestObstacleDetection();
      await Future.delayed(const Duration(milliseconds: 1500));
    }

    // ── Disease context ──────────────────────────────────
    final anomalies = ros.anomalies;
    final diseaseCount = <String, int>{};
    for (final a in anomalies) {
      diseaseCount[a.disease] = (diseaseCount[a.disease] ?? 0) + 1;
    }
    final sickCount = anomalies.where(
      (a) => !['healthy', 'normal', 'sain'].contains(a.disease.toLowerCase()),
    ).length;

    // ── Robot position context ───────────────────────────
    final odom     = ros.odomData;
    final thetaDeg = odom.theta * 180.0 / 3.141592653589793;

    // ── Obstacle context ─────────────────────────────────
    final obstacleTime = ros.lastObstacleTime;
    final obstacleNames = ros.lastObstacles
        .map((o) => o['nom']?.toString() ?? '')
        .where((n) => n.isNotEmpty)
        .toList();

    final contextData = jsonEncode({
      // Disease data
      'last_diseases': diseaseCount.entries
          .map((e) => '${e.key}(${e.value})')
          .toList(),
      'sick_chickens': sickCount,
      'total_detections': anomalies.length,
      'has_data': anomalies.isNotEmpty,
      'detection_time': anomalies.isNotEmpty
          ? anomalies.first.timestamp.toIso8601String()
          : null,
      // Robot position + mission
      'robot_x':           double.parse(odom.x.toStringAsFixed(3)),
      'robot_y':           double.parse(odom.y.toStringAsFixed(3)),
      'robot_theta':       double.parse(thetaDeg.toStringAsFixed(1)),
      'odom_time':         odom.timestamp.toIso8601String(),
      'distance_traveled': double.parse(ros.distanceTraveled.toStringAsFixed(2)),
      'mission_start':     _missionStart.toIso8601String(),
      // Obstacle data (auto-captured by Obstacle screen)
      'has_obstacle_data': ros.lastObstacleTotal > 0 || obstacleTime != null,
      'total_obstacles':   ros.lastObstacleTotal,
      'last_obstacles':    obstacleNames,
      'obstacle_time':     obstacleTime?.toIso8601String(),
    });

    // Snapshot history before adding current exchange
    final historyCopy = List<Map<String, String>>.from(_conversationHistory);

    try {
      final res = await _postWithRetry(
        Uri.parse(_apiUrl),
        {'Content-Type': 'application/json'},
        jsonEncode({
          'command': trimmed,
          'context': contextData,
          'history': historyCopy,
        }),
      );

      if (!mounted) return;

      final data = jsonDecode(res.body) as Map<String, dynamic>;
      final reply = data['response']?.toString() ?? 'Response unavailable.';
      final intent = data['intent']?.toString();

      // Maintain conversation history (max 20 messages = 10 exchanges)
      _conversationHistory
        ..add({'role': 'user',      'content': trimmed})
        ..add({'role': 'assistant', 'content': reply});
      if (_conversationHistory.length > 20) {
        _conversationHistory.removeRange(0, _conversationHistory.length - 20);
      }

      setState(() {
        _messages.add(_Msg(text: reply, isUser: false, intent: intent));
        _isLoading = false;
      });
      _scrollToBottom();
      if (_ttsSupported) _tts.speak(reply);

      if (intent == 'report') {
        _sendDiseaseReport();
      }
      if (intent == 'scan_anomalies') {
        context.read<RosService>().setAnomalyOverlay(true);
      }
    } on SocketException {
      if (!mounted) return;
      setState(() {
        _messages.add(_Msg(
          text: 'Cannot connect to server. Make sure the server is running at 127.0.0.1:5000.',
          isUser: false,
          isError: true,
        ));
        _isLoading = false;
      });
      _scrollToBottom();
    } on TimeoutException {
      if (!mounted) return;
      setState(() {
        _messages.add(_Msg(
          text: 'Request timeout. The server is taking too long to respond. Please retry.',
          isUser: false,
          isError: true,
        ));
        _isLoading = false;
      });
      _scrollToBottom();
    } on FormatException {
      if (!mounted) return;
      setState(() {
        _messages.add(_Msg(
          text: 'Server returned an invalid response. Check server logs.',
          isUser: false,
          isError: true,
        ));
        _isLoading = false;
      });
      _scrollToBottom();
    } catch (e) {
      if (!mounted) return;
      debugPrint('Agent error: $e  (${e.runtimeType})');
      setState(() {
        _messages.add(_Msg(
          text: 'Agent error: ${e.runtimeType}. Check server logs.',
          isUser: false,
          isError: true,
        ));
        _isLoading = false;
      });
      _scrollToBottom();
    }
  }

  Future<void> _sendDiseaseReport() async {
    final ros = context.read<RosService>();

    // Generate PDF to temp file
    final tempDir = Directory.systemTemp.createTempSync('poulbot_agent_');
    final pdfPath = '${tempDir.path}/PoulBot_Report.pdf';
    final saved   = await PdfReportService.generateToPath(ros, pdfPath);
    if (!saved || !mounted) return;

    // Build email content (mirrors EmailService body)
    final now        = DateTime.now();
    final dateStr    = DateFormat('yyyy-MM-dd').format(now);
    final anomalies  = ros.anomalies;
    final total      = anomalies.length;
    final severe     = anomalies.where((a) => a.stage.toLowerCase() == 'severe').length;
    final severeRatio = total > 0 ? severe / total : 0.0;
    final level = total == 0 ? 'NORMAL'
        : severeRatio < 0.05 ? 'LOW'
        : severeRatio < 0.20 ? 'MEDIUM' : 'HIGH';

    final Map<String, int> diseaseCount = {};
    for (final a in anomalies) {
      diseaseCount[a.disease] = (diseaseCount[a.disease] ?? 0) + 1;
    }
    final top3 = (diseaseCount.entries.toList()
          ..sort((a, b) => b.value.compareTo(a.value)))
        .take(3);

    final subject = '[PoulBot] Daily Health Report - ${SettingsService.farmName} - $dateStr';
    final body = '''Dear ${SettingsService.vetName} and Client,

Please find attached the daily poultry health monitoring report generated by the PoulBot automated system for ${SettingsService.farmName}.

============================================
QUICK SUMMARY — $dateStr
============================================
Alert Level      : $level
Total Detections : $total
Severe Cases     : $severe${top3.isNotEmpty ? '\nTOP DISEASES:\n${top3.map((e) => '  - ${e.key}: ${e.value} cases').join('\n')}' : ''}
============================================

Full report is attached as PDF.

In case of emergency, contact:
${SettingsService.vetName} — ${SettingsService.vetPhone}

Best regards,
PoulBot Monitoring System
${SettingsService.farmName}''';

    // POST to backend SMTP endpoint
    try {
      final request = http.MultipartRequest(
        'POST',
        Uri.parse('$_baseUrl/agent/send-report-with-pdf'),
      );
      request.fields['subject'] = subject;
      request.fields['body']    = body;
      request.files.add(await http.MultipartFile.fromPath('pdf', pdfPath));

      final streamed  = await request.send().timeout(const Duration(seconds: 30));
      final response  = await http.Response.fromStream(streamed);
      final data      = jsonDecode(response.body) as Map<String, dynamic>;

      try { File(pdfPath).deleteSync(); } catch (_) {}

      if (!mounted) return;
      final reply = data['success'] == true
          ? 'Disease report sent by email successfully.'
          : 'Failed to send report: ${data['error']}';
      final isErr = data['success'] != true;
      setState(() => _messages.add(_Msg(text: reply, isUser: false, isError: isErr, intent: 'report')));
      _scrollToBottom();
      if (!isErr && _ttsSupported) _tts.speak('Report sent successfully.');
    } catch (e) {
      try { File(pdfPath).deleteSync(); } catch (_) {}
      if (!mounted) return;
      setState(() => _messages.add(_Msg(
        text: 'Could not send report: ${e.runtimeType}.',
        isUser: false,
        isError: true,
      )));
      _scrollToBottom();
    }
  }

  void _scrollToBottom() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_scrollCtrl.hasClients) {
        _scrollCtrl.animateTo(
          _scrollCtrl.position.maxScrollExtent,
          duration: const Duration(milliseconds: 300),
          curve: Curves.easeOut,
        );
      }
    });
  }

  void _showSnack(String msg) {
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(
      content: Text(msg),
      behavior: SnackBarBehavior.floating,
      margin: const EdgeInsets.all(16),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
    ));
  }

  Future<void> _showHistorySheet() async {
    // Fetch history from backend
    List<dynamic> entries = [];
    try {
      final res = await http
          .get(Uri.parse('$_baseUrl/agent/history'))
          .timeout(const Duration(seconds: 5));
      final data = jsonDecode(res.body) as Map<String, dynamic>;
      entries = data['history'] as List? ?? [];
    } catch (_) {}

    if (!mounted) return;
    showModalBottomSheet(
      context: context,
      backgroundColor: const Color(0xff1a2e1a),
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (ctx) => Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 16, 20, 8),
            child: Row(
              children: [
                const Icon(Icons.history_rounded, color: AppColors.accent, size: 20),
                const SizedBox(width: 8),
                const Text(
                  'Conversation History',
                  style: TextStyle(color: Colors.white, fontWeight: FontWeight.bold, fontSize: 16),
                ),
                const Spacer(),
                Text(
                  '${entries.length} entries',
                  style: TextStyle(color: Colors.white.withAlpha(120), fontSize: 12),
                ),
              ],
            ),
          ),
          const Divider(color: Color(0xff2d4a2d)),
          Expanded(
            child: entries.isEmpty
                ? const Center(
                    child: Text('No history yet', style: TextStyle(color: Colors.white54)),
                  )
                : ListView.builder(
                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
                    itemCount: entries.length,
                    itemBuilder: (_, i) {
                      final e = entries[i] as Map<String, dynamic>;
                      final ts = (e['timestamp'] as String? ?? '').substring(0, 16).replaceAll('T', ' ');
                      final intent = e['intent'] as String? ?? '';
                      return Padding(
                        padding: const EdgeInsets.symmetric(vertical: 4),
                        child: Container(
                          padding: const EdgeInsets.all(12),
                          decoration: BoxDecoration(
                            color: Colors.white.withAlpha(12),
                            borderRadius: BorderRadius.circular(10),
                            border: Border.all(color: Colors.white.withAlpha(25)),
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                children: [
                                  Container(
                                    padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                                    decoration: BoxDecoration(
                                      color: AppColors.accent.withAlpha(40),
                                      borderRadius: BorderRadius.circular(6),
                                    ),
                                    child: Text(intent, style: const TextStyle(color: AppColors.accent, fontSize: 9, fontFamily: 'monospace')),
                                  ),
                                  const Spacer(),
                                  Text(ts, style: TextStyle(color: Colors.white.withAlpha(80), fontSize: 10)),
                                ],
                              ),
                              const SizedBox(height: 6),
                              Text('You: ${e['user']}', style: const TextStyle(color: Colors.white70, fontSize: 12)),
                              const SizedBox(height: 2),
                              Text('Agent: ${e['agent']}', style: TextStyle(color: Colors.white.withAlpha(180), fontSize: 12)),
                            ],
                          ),
                        ),
                      );
                    },
                  ),
          ),
        ],
      ),
    );
  }

  @override
  void dispose() {
    _alertTimer?.cancel();
    if (_ttsSupported) _stt.cancel();
    if (_ttsSupported) _tts.stop();
    _pulseCtrl.dispose();
    _textCtrl.dispose();
    _scrollCtrl.dispose();
    super.dispose();
  }

  // ── Build ──────────────────────────────────────────────────────────────────

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.transparent,
      appBar: gradientAppBar(
        titleWidget: Row(
          children: [
            const Icon(Icons.psychology_rounded, color: Colors.white, size: 20),
            const SizedBox(width: 8),
            const Text(
              'Agent IA',
              style: TextStyle(
                  color: Colors.white,
                  fontWeight: FontWeight.bold,
                  fontSize: 18),
            ),
          ],
        ),
        actions: [
          if (_isSpeaking)
            IconButton(
              icon: const Icon(Icons.volume_off_rounded, color: Colors.white),
              tooltip: 'Stop speaking',
              onPressed: () {
                if (_ttsSupported) _tts.stop();
                setState(() => _isSpeaking = false);
              },
            ),
          IconButton(
            icon: const Icon(Icons.history_rounded, color: Colors.white),
            tooltip: 'Conversation history',
            onPressed: _showHistorySheet,
          ),
        ],
      ),
      body: AppBackground(
        child: Column(
          children: [
            // ── Chat area ──────────────────────────────────────────
            Expanded(
              child: _messages.isEmpty
                  ? _buildEmptyState()
                  : ListView.builder(
                      controller: _scrollCtrl,
                      padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
                      itemCount: _messages.length + (_isLoading ? 1 : 0),
                      itemBuilder: (_, i) {
                        if (i == _messages.length) return const _TypingDots();
                        return _BubbleWidget(msg: _messages[i]);
                      },
                    ),
            ),

            // ── Live transcript strip ──────────────────────────────
            if (_isListening)
              AnimatedBuilder(
                animation: _pulseCtrl,
                builder: (context, child) => Container(
                  margin:
                      const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
                  padding:
                      const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                  decoration: BoxDecoration(
                    color: AppColors.accent
                        .withAlpha((20 + (_pulseCtrl.value * 20).toInt())),
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(
                        color: AppColors.accent
                            .withAlpha((80 + (_pulseCtrl.value * 60).toInt()))),
                  ),
                  child: Row(
                    children: [
                      Icon(Icons.mic_rounded,
                          color: AppColors.accent
                              .withAlpha(
                                  (180 + (_pulseCtrl.value * 75).toInt())),
                          size: 14),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          _liveText.isEmpty
                              ? 'Listening...'
                              : _liveText,
                          style: TextStyle(
                              color: Colors.white
                                  .withAlpha(_liveText.isEmpty ? 120 : 220),
                              fontSize: 13,
                              fontStyle: _liveText.isEmpty
                                  ? FontStyle.italic
                                  : FontStyle.normal),
                        ),
                      ),
                    ],
                  ),
                ),
              ),

            // ── Input bar ──────────────────────────────────────────
            _buildInputBar(),
          ],
        ),
      ),
    );
  }

  // ── Empty state ────────────────────────────────────────────────────────────

  Widget _buildEmptyState() {
    final hints = [
      'Chicken status?',
      'Obstacles detected?',
      'Health report',
      'Robot position?',
    ];

    return SingleChildScrollView(
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 24),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            const SizedBox(height: 48),
            // Icon circle
            Container(
              width: 90,
              height: 90,
              decoration: BoxDecoration(
                color: AppColors.accent.withAlpha(25),
                shape: BoxShape.circle,
                border: Border.all(
                    color: AppColors.accent.withAlpha(80), width: 2),
              ),
              child: const Icon(Icons.psychology_rounded,
                  color: AppColors.accent, size: 44),
            ),
            const SizedBox(height: 20),
            const Text(
              'PoulBot Agent',
              style: TextStyle(
                  color: Colors.white,
                  fontSize: 20,
                  fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 8),
            Text(
              'Ask your question by voice\nor type it below',
              textAlign: TextAlign.center,
              style:
                  TextStyle(color: Colors.white.withAlpha(180), fontSize: 13),
            ),
            const SizedBox(height: 28),
            // Quick suggestion chips
            Wrap(
              spacing: 8,
              runSpacing: 8,
              alignment: WrapAlignment.center,
              children: hints
                  .map((h) => GestureDetector(
                        onTap: () => _sendCommand(h),
                        child: Container(
                          padding: const EdgeInsets.symmetric(
                              horizontal: 14, vertical: 8),
                          decoration: BoxDecoration(
                            color: Colors.white.withAlpha(18),
                            borderRadius: BorderRadius.circular(20),
                            border: Border.all(
                                color: Colors.white.withAlpha(60)),
                          ),
                          child: Text(h,
                              style: const TextStyle(
                                  color: Colors.white70, fontSize: 12)),
                        ),
                      ))
                  .toList(),
            ),
            const SizedBox(height: 48),
          ],
        ),
      ),
    );
  }

  // ── Text + mic input bar ───────────────────────────────────────────────────

  Widget _buildInputBar() {
    return Container(
      padding: const EdgeInsets.fromLTRB(12, 8, 12, 16),
      decoration: BoxDecoration(
        color: Colors.black.withAlpha(40),
        border: Border(top: BorderSide(color: Colors.white.withAlpha(30))),
      ),
      child: Row(
        children: [
          // Text field
          Expanded(
            child: TextField(
              controller: _textCtrl,
              style: const TextStyle(color: Colors.white, fontSize: 14),
              decoration: InputDecoration(
                hintText: 'Type your question...',
                hintStyle:
                    TextStyle(color: Colors.white.withAlpha(100), fontSize: 13),
                filled: true,
                fillColor: Colors.white.withAlpha(20),
                isDense: true,
                contentPadding: const EdgeInsets.symmetric(
                    horizontal: 14, vertical: 12),
                border: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(24),
                  borderSide:
                      BorderSide(color: Colors.white.withAlpha(60)),
                ),
                enabledBorder: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(24),
                  borderSide:
                      BorderSide(color: Colors.white.withAlpha(60)),
                ),
                focusedBorder: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(24),
                  borderSide: const BorderSide(color: Colors.white, width: 1.2),
                ),
              ),
              textInputAction: TextInputAction.send,
              onSubmitted: _sendCommand,
            ),
          ),
          const SizedBox(width: 8),

          // Send button (visible when text is present)
          ValueListenableBuilder<TextEditingValue>(
            valueListenable: _textCtrl,
            builder: (context, val, child) => val.text.trim().isNotEmpty
                ? Padding(
                    padding: const EdgeInsets.only(right: 6),
                    child: _GradientIconButton(
                      icon: Icons.send_rounded,
                      onTap: () => _sendCommand(_textCtrl.text),
                    ),
                  )
                : const SizedBox.shrink(),
          ),

          // Mic button
          _MicButton(
            isListening: _isListening,
            isLoading: _isLoading,
            pulseCtrl: _pulseCtrl,
            onTap: _isLoading ? null : _toggleListening,
          ),
        ],
      ),
    );
  }
}

// ── Chat bubble ───────────────────────────────────────────────────────────────

class _BubbleWidget extends StatelessWidget {
  final _Msg msg;
  const _BubbleWidget({required this.msg});

  @override
  Widget build(BuildContext context) {
    final isUser = msg.isUser;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 5),
      child: Row(
        mainAxisAlignment:
            isUser ? MainAxisAlignment.end : MainAxisAlignment.start,
        crossAxisAlignment: CrossAxisAlignment.end,
        children: [
          // Agent avatar
          if (!isUser) ...[
            Container(
              width: 30,
              height: 30,
              decoration: BoxDecoration(
                color: AppColors.accent.withAlpha(30),
                shape: BoxShape.circle,
                border: Border.all(
                    color: AppColors.accent.withAlpha(80)),
              ),
              child: const Icon(Icons.psychology_rounded,
                  color: AppColors.accent, size: 16),
            ),
            const SizedBox(width: 8),
          ],

          // Bubble
          Flexible(
            child: Container(
              padding:
                  const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
              constraints: BoxConstraints(
                maxWidth: MediaQuery.of(context).size.width * 0.72,
              ),
              decoration: isUser
                  ? const BoxDecoration(
                      gradient: AppColors.headerGradient,
                      borderRadius: BorderRadius.only(
                        topLeft: Radius.circular(18),
                        topRight: Radius.circular(18),
                        bottomLeft: Radius.circular(18),
                        bottomRight: Radius.circular(4),
                      ),
                    )
                  : BoxDecoration(
                      color: msg.isError
                          ? AppColors.alertRed.withAlpha(25)
                          : Colors.white.withAlpha(18),
                      borderRadius: const BorderRadius.only(
                        topLeft: Radius.circular(4),
                        topRight: Radius.circular(18),
                        bottomLeft: Radius.circular(18),
                        bottomRight: Radius.circular(18),
                      ),
                      border: Border.all(
                        color: msg.isError
                            ? AppColors.alertRed.withAlpha(80)
                            : Colors.white.withAlpha(60),
                      ),
                    ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  // Intent tag (agent only)
                  if (!isUser && msg.intent != null && !msg.isError)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 4),
                      child: Container(
                        padding: const EdgeInsets.symmetric(
                            horizontal: 8, vertical: 2),
                        decoration: BoxDecoration(
                          color: AppColors.accent.withAlpha(40),
                          borderRadius: BorderRadius.circular(8),
                        ),
                        child: Text(
                          msg.intent!,
                          style: const TextStyle(
                              color: AppColors.accent,
                              fontSize: 10,
                              fontWeight: FontWeight.w600,
                              fontFamily: 'monospace'),
                        ),
                      ),
                    ),
                  Text(
                    msg.text,
                    style: TextStyle(
                      color: msg.isError
                          ? AppColors.alertRed
                          : Colors.white,
                      fontSize: 13.5,
                      height: 1.4,
                    ),
                  ),
                  const SizedBox(height: 4),
                  Align(
                    alignment: Alignment.bottomRight,
                    child: Text(
                      '${msg.time.hour.toString().padLeft(2, '0')}:${msg.time.minute.toString().padLeft(2, '0')}',
                      style: TextStyle(
                          color: Colors.white.withAlpha(100), fontSize: 9),
                    ),
                  ),
                ],
              ),
            ),
          ),

          // User avatar
          if (isUser) ...[
            const SizedBox(width: 8),
            Container(
              width: 30,
              height: 30,
              decoration: BoxDecoration(
                gradient: AppColors.headerGradient,
                shape: BoxShape.circle,
              ),
              child: const Icon(Icons.person_rounded,
                  color: Colors.white, size: 16),
            ),
          ],
        ],
      ),
    );
  }
}

// ── Typing indicator ──────────────────────────────────────────────────────────

class _TypingDots extends StatefulWidget {
  const _TypingDots();

  @override
  State<_TypingDots> createState() => _TypingDotsState();
}

class _TypingDotsState extends State<_TypingDots>
    with SingleTickerProviderStateMixin {
  late AnimationController _ctrl;

  @override
  void initState() {
    super.initState();
    _ctrl = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1200),
    )..repeat();
  }

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        children: [
          Container(
            width: 30,
            height: 30,
            decoration: BoxDecoration(
              color: AppColors.accent.withAlpha(30),
              shape: BoxShape.circle,
              border: Border.all(color: AppColors.accent.withAlpha(80)),
            ),
            child: const Icon(Icons.psychology_rounded,
                color: AppColors.accent, size: 16),
          ),
          const SizedBox(width: 8),
          Container(
            padding:
                const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
            decoration: BoxDecoration(
              color: Colors.white.withAlpha(18),
              borderRadius: const BorderRadius.only(
                topLeft: Radius.circular(4),
                topRight: Radius.circular(18),
                bottomLeft: Radius.circular(18),
                bottomRight: Radius.circular(18),
              ),
              border: Border.all(color: Colors.white.withAlpha(60)),
            ),
            child: AnimatedBuilder(
              animation: _ctrl,
              builder: (context, child) {
                return Row(
                  mainAxisSize: MainAxisSize.min,
                  children: List.generate(3, (i) {
                    final delay = i / 3;
                    final phase = (_ctrl.value - delay).clamp(0.0, 1.0);
                    final opacity = (0.3 + 0.7 * (phase < 0.5 ? phase * 2 : (1 - phase) * 2)).clamp(0.3, 1.0);
                    return Container(
                      margin: const EdgeInsets.symmetric(horizontal: 2),
                      width: 6,
                      height: 6,
                      decoration: BoxDecoration(
                        color: Colors.white.withAlpha((opacity * 200).toInt()),
                        shape: BoxShape.circle,
                      ),
                    );
                  }),
                );
              },
            ),
          ),
        ],
      ),
    );
  }
}

// ── Mic button ────────────────────────────────────────────────────────────────

class _MicButton extends StatelessWidget {
  final bool isListening;
  final bool isLoading;
  final AnimationController pulseCtrl;
  final VoidCallback? onTap;

  const _MicButton({
    required this.isListening,
    required this.isLoading,
    required this.pulseCtrl,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTap: onTap,
      child: AnimatedBuilder(
        animation: pulseCtrl,
        builder: (_, child) {
          final scale = isListening ? (1.0 + pulseCtrl.value * 0.08) : 1.0;
          return Transform.scale(scale: scale, child: child);
        },
        child: Container(
          width: 52,
          height: 52,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            gradient: isListening
                ? const LinearGradient(
                    colors: [Color(0xffef4444), Color(0xffb91c1c)],
                    begin: Alignment.topLeft,
                    end: Alignment.bottomRight,
                  )
                : (onTap == null
                    ? null
                    : AppColors.headerGradient),
            color: onTap == null ? Colors.white.withAlpha(30) : null,
            boxShadow: onTap != null
                ? [
                    BoxShadow(
                      color: (isListening
                              ? AppColors.alertRed
                              : AppColors.accent)
                          .withAlpha(80),
                      blurRadius: 10,
                      offset: const Offset(0, 3),
                    )
                  ]
                : null,
          ),
          child: isLoading
              ? const Center(
                  child: SizedBox(
                    width: 22,
                    height: 22,
                    child: CircularProgressIndicator(
                        strokeWidth: 2, color: Colors.white),
                  ),
                )
              : Icon(
                  isListening ? Icons.stop_rounded : Icons.mic_rounded,
                  color: Colors.white,
                  size: 24,
                ),
        ),
      ),
    );
  }
}

// ── Gradient icon button ──────────────────────────────────────────────────────

class _GradientIconButton extends StatelessWidget {
  final IconData icon;
  final VoidCallback onTap;

  const _GradientIconButton({required this.icon, required this.onTap});

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTap: onTap,
      child: Container(
        width: 44,
        height: 44,
        decoration: const BoxDecoration(
          shape: BoxShape.circle,
          gradient: AppColors.headerGradient,
        ),
        child: Icon(icon, color: Colors.white, size: 20),
      ),
    );
  }
}
