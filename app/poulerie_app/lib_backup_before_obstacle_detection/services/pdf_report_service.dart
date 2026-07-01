import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:crypto/crypto.dart';
import 'package:file_picker/file_picker.dart';
import 'package:intl/intl.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;

import 'ros_service.dart';
import 'settings_service.dart';

class PdfReportService {
  /// Generates a PDF report and opens a "Save As" dialog.
  /// Returns the saved file path, or null if cancelled.
  static Future<String?> generateAndSave(RosService ros) async {
    final pdfBytes = await _buildPdf(ros);

    final now         = DateTime.now();
    final defaultName =
        'PoulBot_Report_${DateFormat('yyyy-MM-dd_HHmm').format(now)}.pdf';

    final savePath = await FilePicker.platform.saveFile(
      dialogTitle:        'Save PDF report',
      fileName:           defaultName,
      type:               FileType.custom,
      allowedExtensions:  ['pdf'],
      bytes:              pdfBytes,
    );

    if (savePath == null) return null;

    final file = File(savePath);
    if (!await file.exists() || (await file.length()) == 0) {
      await file.writeAsBytes(pdfBytes);
    }

    return savePath;
  }

  /// Saves the PDF directly to [path] without a Save-As dialog.
  /// Used for email attachments.
  static Future<bool> generateToPath(RosService ros, String path) async {
    try {
      final bytes = await _buildPdf(ros);
      await File(path).writeAsBytes(bytes);
      return true;
    } catch (e) {
      return false;
    }
  }

  // ── Document construction ──────────────────────────────────────────────────

  static Future<Uint8List> _buildPdf(RosService ros) async {
    final pdf = pw.Document();
    final now = DateTime.now();
    final dateFmt = DateFormat('yyyy-MM-dd HH:mm:ss');

    final anomalies       = ros.anomalies;
    final totalDetections = anomalies.length;
    final severeCount     = anomalies
        .where((a) => a.stage.toLowerCase() == 'severe')
        .length;
    final moderateCount   = anomalies
        .where((a) {
          final s = a.stage.toLowerCase();
          return s == 'modéré' || s == 'modere' || s == 'moderate';
        })
        .length;
    final mildCount       = totalDetections - severeCount - moderateCount;

    final avgHealth = ros.zoneHealth.values.isEmpty
        ? 0.0
        : ros.zoneHealth.values.reduce((a, b) => a + b) /
            ros.zoneHealth.length;

    final Map<String, List<Anomaly>> grouped = {};
    for (final a in anomalies) {
      grouped.putIfAbsent(a.disease, () => []).add(a);
    }

    // Criticality badge
    final severeRatio = totalDetections == 0 ? 0.0 : severeCount / totalDetections;
    final String critLabel;
    final PdfColor critColor;
    if (severeRatio == 0 && totalDetections == 0) {
      critLabel = 'NORMAL'; critColor = PdfColor.fromInt(0xff10b981);
    } else if (severeRatio < 0.1) {
      critLabel = 'LOW';    critColor = PdfColor.fromInt(0xff10b981);
    } else if (severeRatio < 0.3) {
      critLabel = 'MEDIUM'; critColor = PdfColor.fromInt(0xfff59e0b);
    } else {
      critLabel = 'HIGH';   critColor = PdfColor.fromInt(0xffef4444);
    }

    // Report ID + signature
    final reportId  = 'RPT-${DateFormat('yyyyMMdd-HHmmss').format(now)}';
    final sigInput  = '$reportId|${SettingsService.farmName}|${dateFmt.format(now)}|$totalDetections';
    final signature = sha256.convert(utf8.encode(sigInput)).toString().substring(0, 16).toUpperCase();

    // Palette
    final green         = PdfColor.fromInt(0xff10b981);
    final greenDark     = PdfColor.fromInt(0xff047857);
    final red           = PdfColor.fromInt(0xffef4444);
    final orange        = PdfColor.fromInt(0xfff59e0b);
    final textPrimary   = PdfColor.fromInt(0xff0f172a);
    final textSecondary = PdfColor.fromInt(0xff64748b);
    final lightGray     = PdfColor.fromInt(0xfff0fdf4);
    final border        = PdfColor.fromInt(0xffd1fae5);

    pdf.addPage(
      pw.MultiPage(
        pageFormat: PdfPageFormat.a4,
        margin:     const pw.EdgeInsets.all(32),
        header:     (ctx) => _header(dateFmt.format(now), green, greenDark),
        footer:     (ctx) => _footer(ctx, textSecondary),
        build:      (ctx) => [
          pw.SizedBox(height: 12),

          // Title row + criticality badge
          pw.Row(
            crossAxisAlignment: pw.CrossAxisAlignment.center,
            children: [
              pw.Expanded(
                child: pw.Column(
                  crossAxisAlignment: pw.CrossAxisAlignment.start,
                  children: [
                    pw.Text('Session Summary Report',
                        style: pw.TextStyle(
                            fontSize: 22,
                            fontWeight: pw.FontWeight.bold,
                            color: textPrimary)),
                    pw.Text('Generated on ${dateFmt.format(now)}',
                        style: pw.TextStyle(fontSize: 11, color: textSecondary)),
                  ],
                ),
              ),
              pw.Container(
                padding: const pw.EdgeInsets.symmetric(horizontal: 14, vertical: 6),
                decoration: pw.BoxDecoration(
                  color:        critColor,
                  borderRadius: pw.BorderRadius.circular(6),
                ),
                child: pw.Text(
                  'CRITICALITY: $critLabel',
                  style: pw.TextStyle(
                      color:      PdfColors.white,
                      fontSize:   12,
                      fontWeight: pw.FontWeight.bold),
                ),
              ),
            ],
          ),
          pw.SizedBox(height: 24),

          // Summary cards
          pw.Row(children: [
            _summaryCard('Total Detections', '$totalDetections', green),
            pw.SizedBox(width: 10),
            _summaryCard('Severe Cases', '$severeCount', red),
            pw.SizedBox(width: 10),
            _summaryCard(
              'Avg Health',
              '${avgHealth.toStringAsFixed(1)}%',
              avgHealth >= 85 ? green : (avgHealth >= 70 ? orange : red),
            ),
          ]),
          pw.SizedBox(height: 24),

          _sectionTitle('Detections by Severity', green),
          pw.SizedBox(height: 8),
          _severityRow(severeCount, moderateCount, mildCount, red, orange, green),
          pw.SizedBox(height: 24),

          _sectionTitle('Detections per Hour (last 8h)', green),
          pw.SizedBox(height: 8),
          _hourlyChart(ros.detectionsPerHour, green, border, textSecondary),
          pw.SizedBox(height: 24),

          _sectionTitle('Zone Health Status', green),
          pw.SizedBox(height: 8),
          _zoneHealthTable(ros.zoneHealth, green, orange, red, lightGray, border),
          pw.SizedBox(height: 24),

          _sectionTitle('Recommended Actions', orange),
          pw.SizedBox(height: 8),
          _recommendationsSection(ros.zoneHealth, grouped, green, orange, red, lightGray, border),
          pw.SizedBox(height: 24),

          if (grouped.isNotEmpty) ...[
            _sectionTitle('Diseases Detected (grouped)', green),
            pw.SizedBox(height: 8),
            _diseaseTable(grouped, lightGray, border),
            pw.SizedBox(height: 24),
          ],

          if (anomalies.isNotEmpty) ...[
            _sectionTitle('Recent Alerts (last 20)', green),
            pw.SizedBox(height: 8),
            _alertsTable(
                anomalies.take(20).toList(), red, orange, green, lightGray, border),
          ] else
            pw.Container(
              padding: const pw.EdgeInsets.all(16),
              decoration: pw.BoxDecoration(
                color:        lightGray,
                border:       pw.Border.all(color: border),
                borderRadius: pw.BorderRadius.circular(8),
              ),
              child: pw.Center(
                child: pw.Text(
                  'No anomalies detected during this session',
                  style: pw.TextStyle(color: textSecondary),
                ),
              ),
            ),

          pw.SizedBox(height: 32),
          _authenticityBlock(reportId, signature, dateFmt.format(now), textSecondary, border, lightGray),
        ],
      ),
    );

    return pdf.save();
  }

  // ── Header / footer ────────────────────────────────────────────────────────

  static pw.Widget _header(String date, PdfColor green, PdfColor greenDark) {
    return pw.Container(
      padding: const pw.EdgeInsets.only(bottom: 12),
      decoration: pw.BoxDecoration(
          border: pw.Border(bottom: pw.BorderSide(color: green, width: 2))),
      child: pw.Row(
        mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
        children: [
          pw.Column(
            crossAxisAlignment: pw.CrossAxisAlignment.start,
            children: [
              pw.Text('PoulBot Monitor',
                  style: pw.TextStyle(
                      fontSize: 18,
                      fontWeight: pw.FontWeight.bold,
                      color: greenDark)),
              pw.Text('Poultry Monitoring System',
                  style: pw.TextStyle(
                      fontSize: 9,
                      color: PdfColor.fromInt(0xff64748b))),
              pw.Text(SettingsService.farmName,
                  style: pw.TextStyle(
                      fontSize: 9,
                      fontWeight: pw.FontWeight.bold,
                      color: greenDark)),
            ],
          ),
          pw.Text('Report',
              style: pw.TextStyle(
                  fontSize: 14,
                  fontWeight: pw.FontWeight.bold,
                  color: green)),
        ],
      ),
    );
  }

  static pw.Widget _footer(pw.Context ctx, PdfColor textSecondary) {
    final hasVet = SettingsService.vetName.isNotEmpty &&
        SettingsService.vetName != 'Dr. Veterinarian';
    return pw.Container(
      margin: const pw.EdgeInsets.only(top: 10),
      decoration: pw.BoxDecoration(
          border: pw.Border(top: pw.BorderSide(color: PdfColor.fromInt(0xffd1fae5), width: 1))),
      padding: const pw.EdgeInsets.only(top: 6),
      child: pw.Row(
        mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
        children: [
          pw.Text(
            hasVet
                ? 'Emergency: ${SettingsService.vetName} — ${SettingsService.vetPhone}'
                : 'PoulBot Monitor — Poultry Health Report',
            style: pw.TextStyle(fontSize: 8, color: textSecondary),
          ),
          pw.Text(
            'Page ${ctx.pageNumber} / ${ctx.pagesCount}',
            style: pw.TextStyle(fontSize: 8, color: textSecondary),
          ),
        ],
      ),
    );
  }

  // ── Recommendations ────────────────────────────────────────────────────────

  static pw.Widget _recommendationsSection(
    Map<String, double> zoneHealth,
    Map<String, List<Anomaly>> grouped,
    PdfColor green, PdfColor orange, PdfColor red,
    PdfColor lightGray, PdfColor border,
  ) {
    final List<_Rec> recs = [];

    for (final e in zoneHealth.entries) {
      if (e.value < 70) {
        recs.add(_Rec('URGENT', 'Zone ${e.key} is critical (${e.value.toStringAsFixed(0)}%). Isolate flock and call veterinarian immediately.', red));
      } else if (e.value < 85) {
        recs.add(_Rec('MONITOR', 'Zone ${e.key} health is below optimal (${e.value.toStringAsFixed(0)}%). Increase inspection frequency.', orange));
      }
    }

    for (final e in grouped.entries) {
      final disease = e.key;
      final count   = e.value.length;
      final severeInGroup = e.value.where((a) => a.stage.toLowerCase() == 'severe').length;
      if (severeInGroup > 0) {
        recs.add(_Rec('URGENT', '$severeInGroup severe case(s) of $disease detected. Immediate veterinary intervention required.', red));
      } else if (count >= 3) {
        recs.add(_Rec('REVIEW', '$count cases of $disease detected. Consider targeted treatment and environmental review.', orange));
      }
    }

    if (recs.isEmpty) {
      recs.add(_Rec('OK', 'All zones are within acceptable health parameters. Continue routine monitoring.', green));
    }

    return pw.Table(
      border:       pw.TableBorder.all(color: border),
      columnWidths: const {
        0: pw.FixedColumnWidth(70),
        1: pw.FlexColumnWidth(1),
      },
      children: [
        pw.TableRow(
          decoration: pw.BoxDecoration(color: lightGray),
          children:   [_th('Priority'), _th('Action')],
        ),
        ...recs.map((r) => pw.TableRow(children: [
          pw.Padding(
            padding: const pw.EdgeInsets.all(6),
            child: pw.Text(r.priority,
                style: pw.TextStyle(
                    fontSize: 10,
                    fontWeight: pw.FontWeight.bold,
                    color: r.color)),
          ),
          _td(r.action),
        ])),
      ],
    );
  }

  // ── Authenticity block ─────────────────────────────────────────────────────

  static pw.Widget _authenticityBlock(
    String reportId, String signature, String dateStr,
    PdfColor textSecondary, PdfColor border, PdfColor lightGray,
  ) {
    return pw.Container(
      padding: const pw.EdgeInsets.all(12),
      decoration: pw.BoxDecoration(
        color:        lightGray,
        border:       pw.Border.all(color: border),
        borderRadius: pw.BorderRadius.circular(6),
      ),
      child: pw.Column(
        crossAxisAlignment: pw.CrossAxisAlignment.start,
        children: [
          pw.Text('Report Authenticity',
              style: pw.TextStyle(
                  fontSize: 10,
                  fontWeight: pw.FontWeight.bold,
                  color: textSecondary)),
          pw.SizedBox(height: 6),
          pw.Row(children: [
            pw.Expanded(child: _authLine('Report ID', reportId, textSecondary)),
            pw.SizedBox(width: 12),
            pw.Expanded(child: _authLine('Generated', dateStr, textSecondary)),
          ]),
          pw.SizedBox(height: 4),
          pw.Row(children: [
            pw.Expanded(child: _authLine('Farm', SettingsService.farmName, textSecondary)),
            pw.SizedBox(width: 12),
            pw.Expanded(child: _authLine('SHA-256 (16)', signature, textSecondary)),
          ]),
        ],
      ),
    );
  }

  static pw.Widget _authLine(String label, String value, PdfColor color) {
    return pw.RichText(
      text: pw.TextSpan(children: [
        pw.TextSpan(
            text: '$label: ',
            style: pw.TextStyle(fontSize: 9, color: color)),
        pw.TextSpan(
            text: value,
            style: pw.TextStyle(
                fontSize: 9,
                fontWeight: pw.FontWeight.bold,
                color: color)),
      ]),
    );
  }

  // ── Section helpers ────────────────────────────────────────────────────────

  static pw.Widget _summaryCard(String label, String value, PdfColor color) {
    return pw.Expanded(
      child: pw.Container(
        padding: const pw.EdgeInsets.all(14),
        decoration: pw.BoxDecoration(
          color:        PdfColor.fromInt(0xfff0fdf4),
          border:       pw.Border.all(color: color, width: 1.5),
          borderRadius: pw.BorderRadius.circular(8),
        ),
        child: pw.Column(children: [
          pw.Text(value,
              style: pw.TextStyle(
                  fontSize: 24,
                  fontWeight: pw.FontWeight.bold,
                  color: color)),
          pw.SizedBox(height: 4),
          pw.Text(label,
              style: pw.TextStyle(
                  fontSize: 10,
                  color: PdfColor.fromInt(0xff64748b))),
        ]),
      ),
    );
  }

  static pw.Widget _sectionTitle(String title, PdfColor color) {
    return pw.Container(
      padding: const pw.EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: pw.BoxDecoration(
        color:        color,
        borderRadius: pw.BorderRadius.circular(6),
      ),
      child: pw.Text(title,
          style: pw.TextStyle(
              color:      PdfColors.white,
              fontSize:   12,
              fontWeight: pw.FontWeight.bold)),
    );
  }

  static pw.Widget _severityRow(int severe, int moderate, int mild,
      PdfColor red, PdfColor orange, PdfColor green) {
    final total = severe + moderate + mild;
    return pw.Row(children: [
      _severityPill('Severe',   severe,   total, red),
      pw.SizedBox(width: 8),
      _severityPill('Moderate', moderate, total, orange),
      pw.SizedBox(width: 8),
      _severityPill('Mild',     mild,     total, green),
    ]);
  }

  static pw.Widget _severityPill(
      String label, int count, int total, PdfColor color) {
    final pct = total == 0 ? 0.0 : count / total * 100;
    return pw.Expanded(
      child: pw.Container(
        padding: const pw.EdgeInsets.symmetric(horizontal: 12, vertical: 10),
        decoration: pw.BoxDecoration(
          border:       pw.Border.all(color: color),
          borderRadius: pw.BorderRadius.circular(6),
        ),
        child: pw.Row(
          mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
          children: [
            pw.Text(label,
                style: pw.TextStyle(fontSize: 11, color: color)),
            pw.Text('$count (${pct.toStringAsFixed(0)}%)',
                style: pw.TextStyle(
                    fontSize: 11,
                    fontWeight: pw.FontWeight.bold,
                    color: color)),
          ],
        ),
      ),
    );
  }

  static pw.Widget _hourlyChart(List<int> values, PdfColor green,
      PdfColor border, PdfColor textSecondary) {
    final maxVal =
        values.isEmpty ? 1 : values.reduce((a, b) => a > b ? a : b);
    final now = DateTime.now();

    return pw.Container(
      height:  120,
      padding: const pw.EdgeInsets.all(10),
      decoration: pw.BoxDecoration(
        border:       pw.Border.all(color: border),
        borderRadius: pw.BorderRadius.circular(6),
      ),
      child: pw.Row(
        crossAxisAlignment: pw.CrossAxisAlignment.end,
        children: List.generate(values.length, (i) {
          final val       = values[i];
          final ratio     = maxVal > 0 ? val / maxVal : 0.0;
          final barHeight = 80 * ratio + 4;
          final hour =
              now.subtract(Duration(hours: values.length - 1 - i));
          return pw.Expanded(
            child: pw.Padding(
              padding: const pw.EdgeInsets.symmetric(horizontal: 3),
              child: pw.Column(
                mainAxisAlignment: pw.MainAxisAlignment.end,
                children: [
                  pw.Text('$val',
                      style: pw.TextStyle(
                          fontSize: 9,
                          fontWeight: pw.FontWeight.bold,
                          color: green)),
                  pw.SizedBox(height: 2),
                  pw.Container(
                    width:  double.infinity,
                    height: barHeight,
                    decoration: pw.BoxDecoration(
                      color:        green,
                      borderRadius: const pw.BorderRadius.vertical(
                          top: pw.Radius.circular(3)),
                    ),
                  ),
                  pw.SizedBox(height: 4),
                  pw.Text('${hour.hour}h',
                      style: pw.TextStyle(
                          fontSize: 8, color: textSecondary)),
                ],
              ),
            ),
          );
        }),
      ),
    );
  }

  static pw.Widget _zoneHealthTable(Map<String, double> zones,
      PdfColor green, PdfColor orange, PdfColor red,
      PdfColor lightGray, PdfColor border) {
    PdfColor colorFor(double v) =>
        v >= 85 ? green : (v >= 70 ? orange : red);
    String labelFor(double v) =>
        v >= 85 ? 'Good' : (v >= 70 ? 'Average' : 'Critical');

    return pw.Table(
      border:       pw.TableBorder.all(color: border),
      columnWidths: const {
        0: pw.FlexColumnWidth(1),
        1: pw.FlexColumnWidth(1),
        2: pw.FlexColumnWidth(1),
      },
      children: [
        pw.TableRow(
          decoration: pw.BoxDecoration(color: lightGray),
          children:   [_th('Zone'), _th('Health %'), _th('Status')],
        ),
        ...zones.entries.map((e) => pw.TableRow(children: [
              _td(e.key),
              _td('${e.value.toStringAsFixed(1)}%',
                  color: colorFor(e.value), bold: true),
              _td(labelFor(e.value), color: colorFor(e.value)),
            ])),
      ],
    );
  }

  static pw.Widget _diseaseTable(Map<String, List<Anomaly>> grouped,
      PdfColor lightGray, PdfColor border) {
    return pw.Table(
      border:       pw.TableBorder.all(color: border),
      columnWidths: const {
        0: pw.FlexColumnWidth(2),
        1: pw.FlexColumnWidth(1),
        2: pw.FlexColumnWidth(1),
      },
      children: [
        pw.TableRow(
          decoration: pw.BoxDecoration(color: lightGray),
          children:   [_th('Disease'), _th('Cases'), _th('Avg Confidence')],
        ),
        ...grouped.entries.map((e) {
          final avg = e.value
                  .map((a) => a.confidence)
                  .reduce((x, y) => x + y) /
              e.value.length;
          return pw.TableRow(children: [
            _td(e.key, bold: true),
            _td('${e.value.length}'),
            _td('${(avg * 100).toStringAsFixed(1)}%'),
          ]);
        }),
      ],
    );
  }

  static pw.Widget _alertsTable(
      List<Anomaly> anomalies,
      PdfColor red, PdfColor orange, PdfColor green,
      PdfColor lightGray, PdfColor border) {
    PdfColor stageColor(String s) {
      final lower = s.toLowerCase();
      if (lower == 'severe') return red;
      if (lower.startsWith('mod')) return orange;
      return green;
    }

    final timeFmt = DateFormat('HH:mm:ss');

    return pw.Table(
      border:       pw.TableBorder.all(color: border),
      columnWidths: const {
        0: pw.FlexColumnWidth(1.2),
        1: pw.FlexColumnWidth(2),
        2: pw.FlexColumnWidth(1.2),
        3: pw.FlexColumnWidth(1),
      },
      children: [
        pw.TableRow(
          decoration: pw.BoxDecoration(color: lightGray),
          children:   [_th('Time'), _th('Disease'), _th('Stage'), _th('Conf.')],
        ),
        ...anomalies.map((a) => pw.TableRow(children: [
              _td(timeFmt.format(a.timestamp)),
              _td(a.disease),
              _td(a.stage, color: stageColor(a.stage)),
              _td('${(a.confidence * 100).toStringAsFixed(0)}%', bold: true),
            ])),
      ],
    );
  }

  // ── Table cell helpers ─────────────────────────────────────────────────────

  static pw.Widget _th(String text) => pw.Padding(
        padding: const pw.EdgeInsets.all(6),
        child: pw.Text(text,
            style: pw.TextStyle(
                fontSize: 10, fontWeight: pw.FontWeight.bold)),
      );

  static pw.Widget _td(String text, {PdfColor? color, bool bold = false}) {
    return pw.Padding(
      padding: const pw.EdgeInsets.all(6),
      child: pw.Text(
        text,
        style: pw.TextStyle(
          fontSize:   10,
          color:      color ?? PdfColor.fromInt(0xff0f172a),
          fontWeight: bold ? pw.FontWeight.bold : pw.FontWeight.normal,
        ),
      ),
    );
  }
}

class _Rec {
  final String priority;
  final String action;
  final PdfColor color;
  const _Rec(this.priority, this.action, this.color);
}
