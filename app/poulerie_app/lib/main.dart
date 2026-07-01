import 'dart:async';

import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';
import 'services/ros_service.dart';
import 'services/settings_service.dart';
import 'services/email_service.dart';
import 'screens/login_screen.dart';
import 'screens/dashboard_screen.dart';
import 'screens/camera_screen.dart';
import 'screens/robot_screen.dart';
import 'screens/stats_screen.dart';
import 'screens/config_screen.dart';
import 'screens/obstacle_detection_screen.dart';
import 'screens/agent_screen.dart';
import 'widgets/app_theme.dart';

// Re-export so that all screens using `import '../main.dart'`
// still resolve AppColors and gradientAppBar without any change.
export 'widgets/app_theme.dart' show AppColors, gradientAppBar;

void main() async {
  runZonedGuarded(() async {
    WidgetsFlutterBinding.ensureInitialized();

    // Catch any Flutter framework errors
    FlutterError.onError = (FlutterErrorDetails details) {
      debugPrint('══ FLUTTER ERROR ══');
      debugPrint(details.exceptionAsString());
      debugPrint(details.stack.toString());
      FlutterError.dumpErrorToConsole(details);
    };

    await SettingsService.load();
    runApp(
      ChangeNotifierProvider(
        create: (_) => RosService(),
        child: const PoultryApp(),
      ),
    );
  }, (error, stack) {
    debugPrint('══ ZONE ERROR ══');
    debugPrint(error.toString());
    debugPrint(stack.toString());
  });
}

// ── App root ──────────────────────────────────────────────────────────────────

class PoultryApp extends StatelessWidget {
  const PoultryApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'PoulBot Monitor',
      debugShowCheckedModeBanner: false,
      theme: buildAppTheme(),
      home: const LoginScreen(),
    );
  }
}

// ── Main shell ────────────────────────────────────────────────────────────────

class MainShell extends StatefulWidget {
  const MainShell({super.key});

  @override
  State<MainShell> createState() => _MainShellState();
}

class _MainShellState extends State<MainShell> {
  int _currentIndex = 0;
  Timer? _dailyCheckTimer;

  // RobotScreen is stateful (AnimationController) — no const
  final List<Widget> _screens = [
    const DashboardScreen(),
    const CameraScreen(),
    RobotScreen(),
    const StatsScreen(),
    const ObstacleDetectionScreen(),
    const AgentScreen(),
    const ConfigScreen(),
  ];

  @override
  void initState() {
    super.initState();
    _startDailyEmailCheck();
  }

  void _startDailyEmailCheck() {
    _dailyCheckTimer = Timer.periodic(
      const Duration(minutes: 1),
      (_) => _checkDailyEmail(),
    );
    Future.microtask(_checkDailyEmail);
  }

  Future<void> _checkDailyEmail() async {
    if (!mounted) return;
    if (!SettingsService.emailEnabled) return;

    final now      = DateTime.now();
    final todayStr = DateFormat('yyyy-MM-dd').format(now);
    if (SettingsService.lastEmailSentDate == todayStr) return;

    final parts = SettingsService.emailTime.split(':');
    if (parts.length != 2) return;
    final targetHour = int.tryParse(parts[0]) ?? 20;
    final targetMin  = int.tryParse(parts[1]) ?? 0;

    if (now.hour < targetHour ||
        (now.hour == targetHour && now.minute < targetMin)) {
      return;
    }

    final ros = context.read<RosService>();
    await EmailService.sendDailyReport(ros);
  }

  @override
  void dispose() {
    _dailyCheckTimer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.background,
      body: IndexedStack(index: _currentIndex, children: _screens),
      bottomNavigationBar: _BottomNav(
        currentIndex: _currentIndex,
        onTap: (i) => setState(() => _currentIndex = i),
      ),
    );
  }
}

// ── Bottom navigation ─────────────────────────────────────────────────────────

class _BottomNav extends StatelessWidget {
  final int currentIndex;
  final ValueChanged<int> onTap;
  const _BottomNav({required this.currentIndex, required this.onTap});

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: const BoxDecoration(
        color: Colors.white,
        border: Border(top: BorderSide(color: Color(0xffd1fae5))),
        boxShadow: [
          BoxShadow(
            color: Color(0x1a10b981),
            blurRadius: 12,
            offset: Offset(0, -2),
          ),
        ],
      ),
      child: SafeArea(
        child: SizedBox(
          height: 64,
          child: Row(
            children: [
              _NavItem(icon: Icons.dashboard_rounded,               label: 'Dashboard', index: 0, currentIndex: currentIndex, onTap: onTap),
              _NavItem(icon: Icons.videocam_rounded,                label: 'Anomalies', index: 1, currentIndex: currentIndex, onTap: onTap),
              _NavItem(icon: Icons.precision_manufacturing_rounded, label: 'Robot',     index: 2, currentIndex: currentIndex, onTap: onTap),
              _NavItem(icon: Icons.bar_chart_rounded,               label: 'Stats',     index: 3, currentIndex: currentIndex, onTap: onTap),
              _NavItem(icon: Icons.visibility_rounded,              label: 'Obstacles', index: 4, currentIndex: currentIndex, onTap: onTap),
              _NavItem(icon: Icons.psychology_rounded,              label: 'Agent',     index: 5, currentIndex: currentIndex, onTap: onTap),
              _NavItem(icon: Icons.settings_rounded,                label: 'Config',    index: 6, currentIndex: currentIndex, onTap: onTap),
            ],
          ),
        ),
      ),
    );
  }
}

class _NavItem extends StatelessWidget {
  final IconData icon;
  final String label;
  final int index;
  final int currentIndex;
  final ValueChanged<int> onTap;

  const _NavItem({
    required this.icon,
    required this.label,
    required this.index,
    required this.currentIndex,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final selected = index == currentIndex;
    return Expanded(
      child: GestureDetector(
        onTap: () => onTap(index),
        behavior: HitTestBehavior.opaque,
        child: Center(
          // AnimatedSwitcher gives a smooth fade+scale when the selected
          // tab changes (220 ms, easeOutCubic).
          child: AnimatedSwitcher(
            duration: const Duration(milliseconds: 220),
            switchInCurve: Curves.easeOutCubic,
            switchOutCurve: Curves.easeOutCubic,
            transitionBuilder: (child, animation) => FadeTransition(
              opacity: animation,
              child: ScaleTransition(scale: animation, child: child),
            ),
            child: selected
                ? Container(
                    key: ValueKey('sel_$index'),
                    padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                    decoration: const BoxDecoration(
                      gradient: AppColors.headerGradient,
                      borderRadius: BorderRadius.all(Radius.circular(20)),
                    ),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Icon(icon, color: Colors.white, size: 18),
                        const SizedBox(width: 5),
                        Text(
                          label,
                          style: const TextStyle(
                            color: Colors.white,
                            fontSize: 11,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ],
                    ),
                  )
                : Column(
                    key: ValueKey('idle_$index'),
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(icon, color: AppColors.textSecondary, size: 22),
                      const SizedBox(height: 2),
                      Text(
                        label,
                        style: const TextStyle(
                          color: AppColors.textSecondary,
                          fontSize: 10,
                        ),
                      ),
                    ],
                  ),
          ),
        ),
      ),
    );
  }
}
