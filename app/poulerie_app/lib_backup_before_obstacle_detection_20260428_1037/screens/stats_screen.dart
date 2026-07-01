import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../main.dart';
import '../services/ros_service.dart';
import '../services/pdf_report_service.dart';
import '../services/email_service.dart';
import '../services/settings_service.dart';

class StatsScreen extends StatelessWidget {
  const StatsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: gradientAppBar(
        title: 'Statistics',
        actions: [
          TextButton.icon(
            onPressed: () async {
              final ros = context.read<RosService>();
              if (!context.mounted) return;
              showDialog(
                context: context,
                barrierDismissible: false,
                builder: (_) => const Center(
                  child: CircularProgressIndicator(
                    valueColor: AlwaysStoppedAnimation(Colors.white),
                  ),
                ),
              );
              try {
                final path = await PdfReportService.generateAndSave(ros);
                if (!context.mounted) return;
                Navigator.of(context).pop();
                if (path != null) {
                  ScaffoldMessenger.of(context).showSnackBar(
                    SnackBar(
                      content: Row(
                        children: [
                          const Icon(Icons.check_circle_rounded,
                              color: Colors.white),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Text(
                              'PDF saved: ${path.split('/').last}',
                              style: const TextStyle(color: Colors.white),
                            ),
                          ),
                        ],
                      ),
                      backgroundColor: const Color(0xff10b981),
                      behavior: SnackBarBehavior.floating,
                      margin: const EdgeInsets.all(16),
                      shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(12)),
                    ),
                  );
                }
              } catch (e) {
                if (!context.mounted) return;
                Navigator.of(context).pop();
                ScaffoldMessenger.of(context).showSnackBar(
                  SnackBar(
                    content: Text('Error generating PDF: $e',
                        style: const TextStyle(color: Colors.white)),
                    backgroundColor: const Color(0xffef4444),
                    behavior: SnackBarBehavior.floating,
                    margin: const EdgeInsets.all(16),
                  ),
                );
              }
            },
            icon: const Icon(Icons.picture_as_pdf_rounded,
                color: Colors.white, size: 16),
            label: const Text('PDF Report',
                style: TextStyle(color: Colors.white, fontSize: 12)),
          ),
          Padding(
            padding: const EdgeInsets.only(right: 12),
            child: TextButton.icon(
              onPressed: () async {
                final ros = context.read<RosService>();
                if (SettingsService.vetEmail.isEmpty &&
                    SettingsService.clientEmail.isEmpty) {
                  ScaffoldMessenger.of(context).showSnackBar(
                    SnackBar(
                      content: const Text(
                          'Please configure email recipients in Settings first'),
                      backgroundColor: const Color(0xfff59e0b),
                      behavior: SnackBarBehavior.floating,
                      margin: const EdgeInsets.all(16),
                      action: SnackBarAction(
                        label: 'SETTINGS',
                        textColor: Colors.white,
                        onPressed: () {},
                      ),
                    ),
                  );
                  return;
                }
                if (!context.mounted) return;
                showDialog(
                  context: context,
                  barrierDismissible: false,
                  builder: (_) => const Center(
                    child: CircularProgressIndicator(
                      valueColor: AlwaysStoppedAnimation(Colors.white),
                    ),
                  ),
                );
                try {
                  final pdfPath = EmailService.getPdfTempPath();
                  final success = await EmailService.sendDailyReport(ros);
                  if (!context.mounted) return;
                  Navigator.of(context).pop();
                  if (success) {
                    ScaffoldMessenger.of(context).showSnackBar(
                      SnackBar(
                        content: Column(
                          mainAxisSize: MainAxisSize.min,
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text('Email ready to send',
                                style: TextStyle(
                                    color: Colors.white,
                                    fontWeight: FontWeight.bold)),
                            const SizedBox(height: 4),
                            Text(
                              'PDF at: $pdfPath\n(attach it manually to the email)',
                              style: const TextStyle(
                                  color: Colors.white, fontSize: 11),
                            ),
                          ],
                        ),
                        backgroundColor: const Color(0xff10b981),
                        behavior: SnackBarBehavior.floating,
                        margin: const EdgeInsets.all(16),
                        duration: const Duration(seconds: 6),
                        shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(12)),
                      ),
                    );
                  } else {
                    ScaffoldMessenger.of(context).showSnackBar(
                      const SnackBar(
                        content: Text('Failed to open mail client',
                            style: TextStyle(color: Colors.white)),
                        backgroundColor: Color(0xffef4444),
                        behavior: SnackBarBehavior.floating,
                      ),
                    );
                  }
                } catch (e) {
                  if (!context.mounted) return;
                  Navigator.of(context).pop();
                  ScaffoldMessenger.of(context).showSnackBar(
                    SnackBar(
                      content: Text('Error: $e',
                          style: const TextStyle(color: Colors.white)),
                      backgroundColor: const Color(0xffef4444),
                    ),
                  );
                }
              },
              icon: const Icon(Icons.email_outlined,
                  color: Colors.white, size: 16),
              label: const Text('Send Email',
                  style: TextStyle(color: Colors.white, fontSize: 12)),
            ),
          ),
        ],
      ),
      body: Consumer<RosService>(
        builder: (context, ros, _) {
          return SingleChildScrollView(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                _SummaryRow(ros: ros),
                const SizedBox(height: 16),
                _BarChartCard(detectionsPerHour: ros.detectionsPerHour),
                const SizedBox(height: 16),
                _ZoneHealthCard(zoneHealth: ros.zoneHealth),
                const SizedBox(height: 16),
                _DiseaseListCard(anomalies: ros.anomalies),
              ],
            ),
          );
        },
      ),
    );
  }
}

class _SummaryRow extends StatelessWidget {
  final RosService ros;
  const _SummaryRow({required this.ros});

  @override
  Widget build(BuildContext context) {
    final totalDetections = ros.anomalies.length;
    final severeCount = ros.anomalies.where((a) => a.stage.toLowerCase() == 'severe').length;
    final avgHealth = ros.zoneHealth.values.isEmpty
        ? 0.0
        : ros.zoneHealth.values.reduce((a, b) => a + b) / ros.zoneHealth.length;

    return Row(
      children: [
        Expanded(child: _SummaryCard(
          label: 'Detections',
          value: '$totalDetections',
          icon: Icons.warning_rounded,
          iconColor: Colors.white,
          gradient: AppColors.cardGradientLight,
        )),
        const SizedBox(width: 8),
        Expanded(child: _SummaryCard(
          label: 'Severe',
          value: '$severeCount',
          icon: Icons.dangerous_rounded,
          iconColor: Colors.white,
          gradient: AppColors.cardGradientDark,
        )),
        const SizedBox(width: 8),
        Expanded(child: _SummaryCard(
          label: 'Avg Health',
          value: '${avgHealth.toStringAsFixed(0)}%',
          icon: Icons.favorite_rounded,
          iconColor: Colors.white,
          gradient: AppColors.cardGradientMedium,
        )),
      ],
    );
  }
}

class _SummaryCard extends StatelessWidget {
  final String label;
  final String value;
  final IconData icon;
  final Color iconColor;
  final LinearGradient gradient;

  const _SummaryCard({
    required this.label,
    required this.value,
    required this.icon,
    required this.iconColor,
    required this.gradient,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: AppColors.gradientCardDecoration(gradient: gradient),
      child: Column(
        children: [
          Container(
            width: 40,
            height: 40,
            decoration: BoxDecoration(
              color: Colors.white.withAlpha(60),
              shape: BoxShape.circle,
            ),
            child: Icon(icon, color: iconColor, size: 22),
          ),
          const SizedBox(height: 6),
          Text(value,
              style: const TextStyle(
                  color: Colors.white,
                  fontSize: 22,
                  fontWeight: FontWeight.bold)),
          const SizedBox(height: 2),
          Text(label,
              style: TextStyle(
                  color: Colors.white.withAlpha(220), fontSize: 10),
              textAlign: TextAlign.center),
        ],
      ),
    );
  }
}

class _BarChartCard extends StatelessWidget {
  final List<int> detectionsPerHour;
  const _BarChartCard({required this.detectionsPerHour});

  @override
  Widget build(BuildContext context) {
    final maxVal = detectionsPerHour.isEmpty ? 1 : detectionsPerHour.reduce((a, b) => a > b ? a : b);
    final now = DateTime.now();

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: AppColors.gradientCardDecoration(
          gradient: AppColors.cardGradientMedium),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Row(
            children: [
              Icon(Icons.bar_chart_rounded, color: Colors.white, size: 16),
              SizedBox(width: 8),
              Text('Detections per Hour',
                  style: TextStyle(
                      color: Colors.white, fontWeight: FontWeight.bold)),
            ],
          ),
          const SizedBox(height: 16),
          SizedBox(
            height: 120,
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: List.generate(detectionsPerHour.length, (i) {
                final val = detectionsPerHour[i];
                final barHeight = maxVal > 0 ? val / maxVal : 0.0;
                final hour = now.subtract(Duration(hours: detectionsPerHour.length - 1 - i));
                return Expanded(
                  child: Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 3),
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.end,
                      children: [
                        Text(
                          '$val',
                          style: const TextStyle(
                              color: Colors.white,
                              fontSize: 10,
                              fontWeight: FontWeight.bold),
                        ),
                        const SizedBox(height: 2),
                        AnimatedContainer(
                          duration: const Duration(milliseconds: 600),
                          curve: Curves.easeOut,
                          height: 80 * barHeight + 4,
                          decoration: const BoxDecoration(
                            color: Colors.white,
                            borderRadius: BorderRadius.vertical(
                                top: Radius.circular(4)),
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          '${hour.hour}h',
                          style: TextStyle(
                              color: Colors.white.withAlpha(220),
                              fontSize: 9),
                        ),
                      ],
                    ),
                  ),
                );
              }),
            ),
          ),
        ],
      ),
    );
  }
}

class _ZoneHealthCard extends StatelessWidget {
  final Map<String, double> zoneHealth;
  const _ZoneHealthCard({required this.zoneHealth});

  Color _healthColor(double h) {
    if (h >= 85) return AppColors.accent;
    if (h >= 70) return AppColors.alertOrange;
    return AppColors.alertRed;
  }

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
              Icon(Icons.grid_view_rounded, color: Colors.white, size: 16),
              SizedBox(width: 8),
              Text('Zone Health',
                  style: TextStyle(
                      color: Colors.white, fontWeight: FontWeight.bold)),
            ],
          ),
          const SizedBox(height: 14),
          ...zoneHealth.entries.map((e) {
            final color = _healthColor(e.value);
            return Padding(
              padding: const EdgeInsets.only(bottom: 12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Text(e.key,
                          style: const TextStyle(
                              color: Colors.white,
                              fontWeight: FontWeight.bold)),
                      const Spacer(),
                      Text(
                        '${e.value.toStringAsFixed(1)}%',
                        style: const TextStyle(
                            color: Colors.white,
                            fontWeight: FontWeight.bold),
                      ),
                      const SizedBox(width: 8),
                      Container(
                        padding: const EdgeInsets.symmetric(
                            horizontal: 6, vertical: 2),
                        decoration: BoxDecoration(
                          color: Colors.white.withAlpha(60),
                          borderRadius: BorderRadius.circular(4),
                        ),
                        child: Text(
                          e.value >= 85
                              ? 'Good'
                              : e.value >= 70
                                  ? 'Average'
                                  : 'Critical',
                          style: TextStyle(
                              color: color,
                              fontSize: 10,
                              fontWeight: FontWeight.bold),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 6),
                  ClipRRect(
                    borderRadius: BorderRadius.circular(4),
                    child: LinearProgressIndicator(
                      value: e.value / 100,
                      backgroundColor: Colors.white.withAlpha(80),
                      valueColor: AlwaysStoppedAnimation(color),
                      minHeight: 8,
                    ),
                  ),
                ],
              ),
            );
          }),
        ],
      ),
    );
  }
}

class _DiseaseListCard extends StatelessWidget {
  final List<Anomaly> anomalies;
  const _DiseaseListCard({required this.anomalies});

  @override
  Widget build(BuildContext context) {
    // Group by disease
    final Map<String, List<Anomaly>> grouped = {};
    for (final a in anomalies) {
      grouped.putIfAbsent(a.disease, () => []).add(a);
    }

    return Container(
      decoration: AppColors.gradientCardDecoration(
          gradient: AppColors.cardGradientMedium),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Padding(
            padding: EdgeInsets.fromLTRB(16, 14, 16, 0),
            child: Row(
              children: [
                Icon(Icons.coronavirus_rounded,
                    color: Colors.white, size: 16),
                SizedBox(width: 8),
                Text('Detected Diseases',
                    style: TextStyle(
                        color: Colors.white, fontWeight: FontWeight.bold)),
              ],
            ),
          ),
          const SizedBox(height: 8),
          if (grouped.isEmpty)
            Padding(
              padding: const EdgeInsets.all(16),
              child: Center(
                child: Text('No diseases detected',
                    style:
                        TextStyle(color: Colors.white.withAlpha(220))),
              ),
            )
          else
            ...grouped.entries.toList().asMap().entries.map((entry) {
              final i = entry.key;
              final e = entry.value;
              final avgConf = e.value.isEmpty
                  ? 0.0
                  : e.value.fold(0.0, (sum, a) => sum + a.confidence) /
                      e.value.length;
              final latestStage = e.value.first.stage;
              final isLast = i == grouped.length - 1;

              Color stageColor = AppColors.accent;
              if (latestStage.toLowerCase() == 'severe') {
                stageColor = AppColors.alertRed;
              }
              if (latestStage.toLowerCase().startsWith('mod')) {
                stageColor = AppColors.alertOrange;
              }

              return Column(
                children: [
                  ListTile(
                    contentPadding: const EdgeInsets.symmetric(
                        horizontal: 16, vertical: 4),
                    leading: Container(
                      width: 40,
                      height: 40,
                      decoration: BoxDecoration(
                        color: Colors.white.withAlpha(60),
                        borderRadius: BorderRadius.circular(8),
                      ),
                      child: Icon(Icons.bug_report_rounded,
                          color: Colors.white, size: 20),
                    ),
                    title: Text(e.key,
                        style: const TextStyle(
                            color: Colors.white,
                            fontWeight: FontWeight.bold)),
                    subtitle: Row(
                      children: [
                        Container(
                          margin: const EdgeInsets.only(top: 4),
                          padding: const EdgeInsets.symmetric(
                              horizontal: 4, vertical: 2),
                          decoration: BoxDecoration(
                            color: Colors.white.withAlpha(60),
                            borderRadius: BorderRadius.circular(4),
                          ),
                          child: Text(latestStage,
                              style: TextStyle(
                                  color: stageColor, fontSize: 9)),
                        ),
                        const SizedBox(width: 8),
                        Text('${e.value.length} cases',
                            style: TextStyle(
                                color: Colors.white.withAlpha(220),
                                fontSize: 11)),
                      ],
                    ),
                    trailing: Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      crossAxisAlignment: CrossAxisAlignment.end,
                      children: [
                        Text(
                          '${(avgConf * 100).toStringAsFixed(0)}%',
                          style: const TextStyle(
                              color: Colors.white,
                              fontWeight: FontWeight.bold,
                              fontSize: 16),
                        ),
                        Text('avg.',
                            style: TextStyle(
                                color: Colors.white.withAlpha(220),
                                fontSize: 10)),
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
            }),
        ],
      ),
    );
  }
}
