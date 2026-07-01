import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../main.dart';
import '../services/ros_service.dart';
import '../widgets/app_background.dart';
import '../services/settings_service.dart';

class ConfigScreen extends StatefulWidget {
  final VoidCallback? onConnected;
  const ConfigScreen({super.key, this.onConnected});

  @override
  State<ConfigScreen> createState() => _ConfigScreenState();
}

class _ConfigScreenState extends State<ConfigScreen> {
  // Defaults ensure the fields are never empty even if URL parsing fails.
  final _ipController   = TextEditingController(text: '127.0.0.1');
  final _portController = TextEditingController(text: '9090');

  bool _pdfReport = false;
  bool _emailVet  = false;

  // Email recipients controllers
  late final TextEditingController _farmNameCtrl;
  late final TextEditingController _vetNameCtrl;
  late final TextEditingController _vetEmailCtrl;
  late final TextEditingController _vetPhoneCtrl;
  late final TextEditingController _clientEmailCtrl;
  bool _emailEnabled = false;

  @override
  void initState() {
    super.initState();
    final ros = context.read<RosService>();
    final uri = Uri.tryParse(ros.wsUrl);
    if (uri != null && uri.host.isNotEmpty) {
      _ipController.text   = uri.host;
      _portController.text = uri.port != 0 ? uri.port.toString() : '9090';
    }

    // Populate email fields from persisted settings
    _farmNameCtrl    = TextEditingController(text: SettingsService.farmName);
    _vetNameCtrl     = TextEditingController(text: SettingsService.vetName);
    _vetEmailCtrl    = TextEditingController(text: SettingsService.vetEmail);
    _vetPhoneCtrl    = TextEditingController(text: SettingsService.vetPhone);
    _clientEmailCtrl = TextEditingController(text: SettingsService.clientEmail);
    _emailEnabled    = SettingsService.emailEnabled;
  }

  @override
  void dispose() {
    _ipController.dispose();
    _portController.dispose();
    _farmNameCtrl.dispose();
    _vetNameCtrl.dispose();
    _vetEmailCtrl.dispose();
    _vetPhoneCtrl.dispose();
    _clientEmailCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: gradientAppBar(title: 'Settings'),
      body: AppBackground(child: Consumer<RosService>(
        builder: (context, ros, _) {
          return SingleChildScrollView(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                _ConnectionCard(
                  ros: ros,
                  ipController: _ipController,
                  portController: _portController,
                ),
                const SizedBox(height: 16),
                _TopicStatusCard(ros: ros),
                const SizedBox(height: 16),
                _EmailRecipientsCard(
                  farmNameCtrl:    _farmNameCtrl,
                  vetNameCtrl:     _vetNameCtrl,
                  vetEmailCtrl:    _vetEmailCtrl,
                  vetPhoneCtrl:    _vetPhoneCtrl,
                  clientEmailCtrl: _clientEmailCtrl,
                  emailEnabled:    _emailEnabled,
                  onEmailEnabledChanged: (v) async {
                    setState(() => _emailEnabled = v);
                    await SettingsService.setEmailEnabled(v);
                  },
                ),
                const SizedBox(height: 16),
                _NotificationsCard(
                  pushNotifications: ros.pushNotificationsEnabled,
                  pdfReport: _pdfReport,
                  emailVet: _emailVet,
                  autoReconnect: ros.autoReconnect,
                  onPushChanged: (v) => ros.setPushNotifications(v),
                  onPdfChanged:  (v) => setState(() => _pdfReport = v),
                  onEmailChanged:(v) => setState(() => _emailVet = v),
                  // Delegate auto-reconnect to the service so the timer starts/stops
                  onAutoReconnectChanged: (v) => ros.setAutoReconnect(v),
                ),
                // Display last connection error in red, if any
                if (ros.lastError != null) ...[
                  const SizedBox(height: 12),
                  Container(
                    padding: const EdgeInsets.symmetric(
                        horizontal: 12, vertical: 10),
                    decoration: BoxDecoration(
                      color: AppColors.alertRed.withAlpha(15),
                      borderRadius: BorderRadius.circular(10),
                      border:
                          Border.all(color: AppColors.alertRed.withAlpha(60)),
                    ),
                    child: Row(
                      children: [
                        const Icon(Icons.error_outline_rounded,
                            color: AppColors.alertRed, size: 16),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            ros.lastError!,
                            style: const TextStyle(
                                color: AppColors.alertRed, fontSize: 12),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
                const SizedBox(height: 16),
                _AboutCard(),
              ],
            ),
          );
        },
      ),
      ),
    );
  }
}

class _ConnectionCard extends StatelessWidget {
  final RosService ros;
  final TextEditingController ipController;
  final TextEditingController portController;

  const _ConnectionCard({
    required this.ros,
    required this.ipController,
    required this.portController,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: AppColors.gradientCardDecoration(
          gradient: AppColors.cardGradientDark),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.wifi_rounded, color: Colors.white, size: 16),
              const SizedBox(width: 8),
              const Text('ROS2 Connection',
                  style: TextStyle(
                      color: Colors.white, fontWeight: FontWeight.bold)),
              const Spacer(),
              _ConnectionBadge(
                  isConnected: ros.isConnected,
                  isConnecting: ros.isConnecting),
            ],
          ),
          const SizedBox(height: 16),
          Row(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              Expanded(
                flex: 3,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('IP Address',
                        style: TextStyle(
                            color: Colors.white.withAlpha(220),
                            fontSize: 12,
                            fontWeight: FontWeight.w600)),
                    const SizedBox(height: 6),
                    TextField(
                      controller: ipController,
                      decoration: InputDecoration(
                        hintText: '192.168.1.10',
                        prefixIcon: const Icon(Icons.router_rounded,
                            color: Colors.white70, size: 18),
                        isDense: true,
                        filled: true,
                        fillColor: Colors.white.withAlpha(25),
                        floatingLabelBehavior: FloatingLabelBehavior.never,
                      ),
                      style: const TextStyle(
                          color: Colors.white, fontSize: 14),
                      keyboardType:
                          const TextInputType.numberWithOptions(decimal: true),
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Port',
                        style: TextStyle(
                            color: Colors.white.withAlpha(220),
                            fontSize: 12,
                            fontWeight: FontWeight.w600)),
                    const SizedBox(height: 6),
                    TextField(
                      controller: portController,
                      decoration: InputDecoration(
                        hintText: '9090',
                        isDense: true,
                        filled: true,
                        fillColor: Colors.white.withAlpha(25),
                        floatingLabelBehavior: FloatingLabelBehavior.never,
                      ),
                      style: const TextStyle(
                          color: Colors.white, fontSize: 14),
                      keyboardType: TextInputType.number,
                    ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),
          Row(
            children: [
              Expanded(
                child: _ActionButton(
                  label: ros.isConnected
                      ? 'Disconnect'
                      : ros.isConnecting
                          ? 'Connecting...'
                          : 'Connect',
                  color: ros.isConnected
                      ? AppColors.alertRed
                      : AppColors.accent,
                  icon: ros.isConnected
                      ? Icons.link_off_rounded
                      : Icons.link_rounded,
                  onPressed: ros.isConnecting
                      ? null
                      : () {
                          final ip   = ipController.text.trim();
                          final port = portController.text.trim();
                          if (ip.isEmpty || port.isEmpty) {
                            ScaffoldMessenger.of(context).showSnackBar(
                              const SnackBar(
                                  content: Text('Please enter IP and port')),
                            );
                            return;
                          }
                          final svc = context.read<RosService>();
                          svc.updateWsUrl(ip, port);
                          if (ros.isConnected) {
                            svc.disconnect();
                          } else {
                            svc.connect();
                          }
                        },
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _ActionButton(
                  label: 'Test Ping',
                  color: AppColors.alertOrange,
                  icon: Icons.network_ping_rounded,
                  onPressed: () =>
                      _showPingResult(context, ipController.text),
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Container(
            padding: const EdgeInsets.all(10),
            decoration: BoxDecoration(
              color: Colors.white.withAlpha(20),
              borderRadius: BorderRadius.circular(8),
              border: Border.all(color: Colors.white.withAlpha(60)),
            ),
            child: Row(
              children: [
                Icon(Icons.terminal_rounded,
                    color: Colors.white.withAlpha(220), size: 14),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    'ws://${ipController.text}:${portController.text}',
                    style: const TextStyle(
                      color: Colors.white,
                      fontSize: 12,
                      fontFamily: 'monospace',
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  void _showPingResult(BuildContext context, String ip) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Row(
          children: [
            const Icon(Icons.network_ping_rounded,
                color: AppColors.alertOrange, size: 18),
            const SizedBox(width: 8),
            Text('Ping $ip... (simulation: 12ms)',
                style: const TextStyle(color: AppColors.textPrimary)),
          ],
        ),
        backgroundColor: AppColors.card,
        behavior: SnackBarBehavior.floating,
        duration: const Duration(seconds: 2),
      ),
    );
  }
}

class _ConnectionBadge extends StatelessWidget {
  final bool isConnected;
  final bool isConnecting;

  const _ConnectionBadge(
      {required this.isConnected, required this.isConnecting});

  @override
  Widget build(BuildContext context) {
    final color = isConnected
        ? AppColors.accent
        : isConnecting
            ? AppColors.alertOrange
            : AppColors.alertRed;
    final label = isConnected
        ? 'Connected'
        : isConnecting
            ? 'Connecting...'
            : 'Disconnected';

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: Colors.white.withAlpha(40),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: Colors.white.withAlpha(80)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            width: 7,
            height: 7,
            decoration: BoxDecoration(color: color, shape: BoxShape.circle),
          ),
          const SizedBox(width: 5),
          Text(label,
              style: const TextStyle(
                  color: Colors.white,
                  fontSize: 11,
                  fontWeight: FontWeight.w600)),
        ],
      ),
    );
  }
}

class _ActionButton extends StatelessWidget {
  final String label;
  final Color color;
  final IconData icon;
  final VoidCallback? onPressed;

  const _ActionButton(
      {required this.label,
      required this.color,
      required this.icon,
      this.onPressed});

  @override
  Widget build(BuildContext context) {
    return ElevatedButton.icon(
      onPressed: onPressed,
      style: ElevatedButton.styleFrom(
        backgroundColor: Colors.white.withAlpha(40),
        foregroundColor: Colors.white,
        side: BorderSide(color: Colors.white.withAlpha(100)),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
        padding: const EdgeInsets.symmetric(vertical: 10),
      ),
      icon: Icon(icon, size: 16),
      label: Text(label, style: const TextStyle(fontSize: 13)),
    );
  }
}

// ── Topic status card ─────────────────────────────────────────────────────────

class _TopicStatusCard extends StatelessWidget {
  final RosService ros;
  const _TopicStatusCard({required this.ros});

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
              Icon(Icons.topic_rounded, color: Colors.white, size: 16),
              SizedBox(width: 8),
              Text('ROS2 Topics',
                  style: TextStyle(
                      color: Colors.white, fontWeight: FontWeight.bold)),
            ],
          ),
          const SizedBox(height: 12),
          ...ros.topicStatus.entries.toList().asMap().entries.map((entry) {
            final i    = entry.key;
            final e    = entry.value;
            final isLast = i == ros.topicStatus.length - 1;

            String typeLabel;
            String description;
            switch (e.key) {
              case '/anomalies':
                typeLabel   = 'std_msgs/String';
                description = 'YOLO disease detections';
              case '/sante':
                typeLabel   = 'std_msgs/String';
                description = 'General health status';
              case '/odom':
                typeLabel   = 'nav_msgs/Odometry';
                description = 'Position and orientation';
              case '/image_raw/compressed':
                typeLabel   = 'sensor_msgs/CompressedImage';
                description = 'Camera video feed';
              default:
                typeLabel   = 'Unknown';
                description = '';
            }

            return Column(
              children: [
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 8),
                  child: Row(
                    children: [
                      Container(
                        width: 8,
                        height: 8,
                        decoration: BoxDecoration(
                          color: e.value
                              ? AppColors.accent
                              : Colors.white.withAlpha(100),
                          shape: BoxShape.circle,
                          boxShadow: e.value
                              ? [
                                  BoxShadow(
                                      color: AppColors.accent.withAlpha(100),
                                      blurRadius: 6,
                                      spreadRadius: 1)
                                ]
                              : null,
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(e.key,
                                style: const TextStyle(
                                    color: Colors.white,
                                    fontWeight: FontWeight.w600,
                                    fontSize: 13,
                                    fontFamily: 'monospace')),
                            Text(description,
                                style: TextStyle(
                                    color: Colors.white.withAlpha(220),
                                    fontSize: 11)),
                          ],
                        ),
                      ),
                      Column(
                        crossAxisAlignment: CrossAxisAlignment.end,
                        children: [
                          Text(typeLabel,
                              style: TextStyle(
                                  color: Colors.white.withAlpha(220),
                                  fontSize: 10,
                                  fontFamily: 'monospace')),
                          Text(
                            e.value ? 'Active' : 'Inactive',
                            style: TextStyle(
                              color: e.value
                                  ? Colors.white
                                  : Colors.white.withAlpha(150),
                              fontSize: 11,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                if (!isLast)
                  Divider(
                      color: Colors.white.withAlpha(80), height: 1),
              ],
            );
          }),
        ],
      ),
    );
  }
}

// ── Email recipients card ─────────────────────────────────────────────────────

class _EmailRecipientsCard extends StatelessWidget {
  final TextEditingController farmNameCtrl;
  final TextEditingController vetNameCtrl;
  final TextEditingController vetEmailCtrl;
  final TextEditingController vetPhoneCtrl;
  final TextEditingController clientEmailCtrl;
  final bool emailEnabled;
  final ValueChanged<bool> onEmailEnabledChanged;

  const _EmailRecipientsCard({
    required this.farmNameCtrl,
    required this.vetNameCtrl,
    required this.vetEmailCtrl,
    required this.vetPhoneCtrl,
    required this.clientEmailCtrl,
    required this.emailEnabled,
    required this.onEmailEnabledChanged,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: AppColors.gradientCardDecoration(
          gradient: AppColors.cardGradientDark),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Title
          const Row(
            children: [
              Icon(Icons.email_outlined, color: Colors.white, size: 16),
              SizedBox(width: 8),
              Text('Email Recipients',
                  style: TextStyle(
                      color: Colors.white, fontWeight: FontWeight.bold)),
            ],
          ),
          const SizedBox(height: 14),

          // Daily email switch
          Row(
            children: [
              Container(
                width: 36, height: 36,
                decoration: BoxDecoration(
                  color: Colors.white.withAlpha(40),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: const Icon(Icons.schedule_send_rounded,
                    color: Colors.white, size: 18),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('Daily email report',
                        style: TextStyle(
                            color: Colors.white, fontWeight: FontWeight.w600)),
                    Text('Send PDF report every day at 20:00',
                        style: TextStyle(
                            color: Colors.white.withAlpha(220), fontSize: 11)),
                  ],
                ),
              ),
              Switch(value: emailEnabled, onChanged: onEmailEnabledChanged),
            ],
          ),
          const SizedBox(height: 14),
          Divider(color: Colors.white.withAlpha(80), height: 1),
          const SizedBox(height: 14),

          // Form fields
          _EmailField(label: 'Farm name',          ctrl: farmNameCtrl),
          const SizedBox(height: 10),
          _EmailField(label: 'Veterinarian name',  ctrl: vetNameCtrl),
          const SizedBox(height: 10),
          _EmailField(label: 'Veterinarian email', ctrl: vetEmailCtrl,
              keyboardType: TextInputType.emailAddress),
          const SizedBox(height: 10),
          _EmailField(label: 'Veterinarian phone', ctrl: vetPhoneCtrl,
              keyboardType: TextInputType.phone),
          const SizedBox(height: 10),
          _EmailField(label: 'Client email',       ctrl: clientEmailCtrl,
              keyboardType: TextInputType.emailAddress),
          const SizedBox(height: 16),

          // Save button
          SizedBox(
            width: double.infinity,
            child: ElevatedButton.icon(
              onPressed: () async {
                await Future.wait([
                  SettingsService.setFarmName(farmNameCtrl.text.trim()),
                  SettingsService.setVetName(vetNameCtrl.text.trim()),
                  SettingsService.setVetEmail(vetEmailCtrl.text.trim()),
                  SettingsService.setVetPhone(vetPhoneCtrl.text.trim()),
                  SettingsService.setClientEmail(clientEmailCtrl.text.trim()),
                ]);
                if (!context.mounted) return;
                ScaffoldMessenger.of(context).showSnackBar(
                  SnackBar(
                    content: const Row(
                      children: [
                        Icon(Icons.check_circle_rounded, color: Colors.white),
                        SizedBox(width: 10),
                        Text('Settings saved',
                            style: TextStyle(color: Colors.white)),
                      ],
                    ),
                    backgroundColor: AppColors.accent,
                    behavior: SnackBarBehavior.floating,
                    margin: const EdgeInsets.all(16),
                    shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(12)),
                  ),
                );
              },
              style: ElevatedButton.styleFrom(
                backgroundColor: AppColors.accent,
                foregroundColor: Colors.white,
                shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(8)),
                padding: const EdgeInsets.symmetric(vertical: 12),
              ),
              icon: const Icon(Icons.save_rounded, size: 16),
              label: const Text('Save recipients',
                  style: TextStyle(fontWeight: FontWeight.bold)),
            ),
          ),
        ],
      ),
    );
  }
}

class _EmailField extends StatelessWidget {
  final String label;
  final TextEditingController ctrl;
  final TextInputType? keyboardType;

  const _EmailField(
      {required this.label, required this.ctrl, this.keyboardType});

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label,
            style: TextStyle(
                color: Colors.white.withAlpha(220),
                fontSize: 12,
                fontWeight: FontWeight.w600)),
        const SizedBox(height: 5),
        TextField(
          controller: ctrl,
          keyboardType: keyboardType,
          decoration: InputDecoration(
            isDense: true,
            filled: true,
            fillColor: Colors.white.withAlpha(25),
            floatingLabelBehavior: FloatingLabelBehavior.never,
          ),
          style: const TextStyle(color: Colors.white, fontSize: 14),
        ),
      ],
    );
  }
}

// ── Notifications / settings card ─────────────────────────────────────────────

class _NotificationsCard extends StatelessWidget {
  final bool pushNotifications;
  final bool pdfReport;
  final bool emailVet;
  final bool autoReconnect;
  final ValueChanged<bool> onPushChanged;
  final ValueChanged<bool> onPdfChanged;
  final ValueChanged<bool> onEmailChanged;
  final ValueChanged<bool> onAutoReconnectChanged;

  const _NotificationsCard({
    required this.pushNotifications,
    required this.pdfReport,
    required this.emailVet,
    required this.autoReconnect,
    required this.onPushChanged,
    required this.onPdfChanged,
    required this.onEmailChanged,
    required this.onAutoReconnectChanged,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: AppColors.gradientCardDecoration(
          gradient: AppColors.cardGradientLight),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Padding(
            padding: EdgeInsets.fromLTRB(16, 14, 16, 8),
            child: Row(
              children: [
                Icon(Icons.tune_rounded, color: Colors.white, size: 16),
                SizedBox(width: 8),
                Text('Settings',
                    style: TextStyle(
                        color: Colors.white, fontWeight: FontWeight.bold)),
              ],
            ),
          ),
          _SettingRow(
            icon: Icons.notifications_rounded,
            title: 'Push Notifications',
            subtitle: 'Real-time disease alerts',
            value: pushNotifications,
            onChanged: onPushChanged,
            color: Colors.white,
          ),
          Divider(
              color: Colors.white.withAlpha(80), height: 1, indent: 16),
          _SettingRow(
            icon: Icons.picture_as_pdf_rounded,
            title: 'Auto PDF Report',
            subtitle: 'Generate daily report',
            value: pdfReport,
            onChanged: onPdfChanged,
            color: Colors.white,
          ),
          Divider(
              color: Colors.white.withAlpha(80), height: 1, indent: 16),
          _SettingRow(
            icon: Icons.email_rounded,
            title: 'Veterinary Alert',
            subtitle: 'Email on severe disease detection',
            value: emailVet,
            onChanged: onEmailChanged,
            color: Colors.white,
          ),
          Divider(
              color: Colors.white.withAlpha(80), height: 1, indent: 16),
          _SettingRow(
            icon: Icons.autorenew_rounded,
            title: 'Auto-reconnect',
            subtitle: 'Automatic ROS2 reconnection',
            value: autoReconnect,
            onChanged: onAutoReconnectChanged,
            color: Colors.white,
            isLast: true,
          ),
        ],
      ),
    );
  }
}

class _SettingRow extends StatelessWidget {
  final IconData icon;
  final String title;
  final String subtitle;
  final bool value;
  final ValueChanged<bool> onChanged;
  final Color color;
  final bool isLast;

  const _SettingRow({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.value,
    required this.onChanged,
    required this.color,
    this.isLast = false,
  });

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
      child: Row(
        children: [
          Container(
            width: 36,
            height: 36,
            decoration: BoxDecoration(
              color: Colors.white.withAlpha(40),
              borderRadius: BorderRadius.circular(8),
            ),
            child: Icon(icon, color: color, size: 18),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title,
                    style: const TextStyle(
                        color: Colors.white,
                        fontWeight: FontWeight.w600)),
                Text(subtitle,
                    style: TextStyle(
                        color: Colors.white.withAlpha(220),
                        fontSize: 11)),
              ],
            ),
          ),
          Switch(value: value, onChanged: onChanged),
        ],
      ),
    );
  }
}

// ── About card ────────────────────────────────────────────────────────────────

class _AboutCard extends StatelessWidget {
  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: AppColors.gradientCardDecoration(
          gradient: AppColors.cardGradientDark),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Row(
            children: [
              Icon(Icons.info_outline_rounded,
                  color: Colors.white, size: 16),
              SizedBox(width: 8),
              Text('About',
                  style: TextStyle(
                      color: Colors.white, fontWeight: FontWeight.bold)),
            ],
          ),
          const SizedBox(height: 12),
          _AboutRow(label: 'Application', value: 'PoulBot Monitor'),
          _AboutRow(label: 'Version',     value: '1.0.0'),
          _AboutRow(label: 'Robot',       value: 'ROS2 Humble'),
          _AboutRow(label: 'IA',          value: 'YOLOv8s Classification'),
          _AboutRow(label: 'Protocol',    value: 'rosbridge v2.0'),
          const SizedBox(height: 12),
          Divider(color: Colors.white.withAlpha(80), height: 1),
          const SizedBox(height: 10),
          Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(Icons.agriculture_rounded,
                  color: Colors.white.withAlpha(220), size: 14),
              const SizedBox(width: 6),
              Text(
                'Poultry Monitoring System',
                style: TextStyle(
                    color: Colors.white.withAlpha(220), fontSize: 11),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _AboutRow extends StatelessWidget {
  final String label;
  final String value;
  const _AboutRow({required this.label, required this.value});

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        children: [
          SizedBox(
            width: 110,
            child: Text(label,
                style: TextStyle(
                    color: Colors.white.withAlpha(220), fontSize: 12)),
          ),
          Text(value,
              style: const TextStyle(
                  color: Colors.white,
                  fontSize: 12,
                  fontWeight: FontWeight.bold)),
        ],
      ),
    );
  }
}
