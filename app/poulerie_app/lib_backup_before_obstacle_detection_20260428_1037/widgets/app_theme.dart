import 'package:flutter/material.dart';

// ── Design tokens ──────────────────────────────────────────────────────────────

class AppColors {
  static const background    = Color(0xfff0fdf4);
  static const card          = Color(0xffffffff);
  static const accent        = Color(0xff10b981);
  static const accentDark    = Color(0xff059669);
  static const textPrimary   = Color(0xff1e293b);
  static const textSecondary = Color(0xff64748b);
  static const alertRed      = Color(0xffef4444);
  static const alertOrange   = Color(0xfff59e0b);
  static const border        = Color(0xffd1fae5);

  /// 3-stop gradient for a richer green header.
  static const headerGradient = LinearGradient(
    colors: [Color(0xff34d399), Color(0xff10b981), Color(0xff047857)],
    stops: [0.0, 0.55, 1.0],
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
  );

  /// Standard white card with green border + soft shadow.
  static final cardDecoration = BoxDecoration(
    color: card,
    borderRadius: const BorderRadius.all(Radius.circular(16)),
    border: Border.all(color: const Color(0xffd1fae5)),
    boxShadow: const [
      BoxShadow(
        color: Color(0x1410b981),
        blurRadius: 12,
        offset: Offset(0, 3),
      ),
    ],
  );

  // ── Gradient card variants ──────────────────────────────────────────────────

  /// Lightest green – accent / info cards.
  static const cardGradientLight = LinearGradient(
    colors: [Color(0xff6ee7b7), Color(0xff34d399)],
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
  );

  /// Medium green – secondary cards.
  static const cardGradientMedium = LinearGradient(
    colors: [Color(0xff34d399), Color(0xff10b981)],
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
  );

  /// Darkest green – primary / header cards.
  static const cardGradientDark = LinearGradient(
    colors: [Color(0xff10b981), Color(0xff047857)],
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
  );

  /// Returns a BoxDecoration with a green gradient background.
  /// Use [gradient] to choose intensity; defaults to [cardGradientMedium].
  static BoxDecoration gradientCardDecoration({LinearGradient? gradient}) =>
      BoxDecoration(
        gradient: gradient ?? cardGradientMedium,
        borderRadius: const BorderRadius.all(Radius.circular(16)),
        boxShadow: const [
          BoxShadow(
            color: Color(0x3310b981),
            blurRadius: 14,
            offset: Offset(0, 4),
          ),
        ],
      );
}

// ── Gradient AppBar factory ────────────────────────────────────────────────────

AppBar gradientAppBar({
  Widget? titleWidget,
  String? title,
  List<Widget>? actions,
}) {
  return AppBar(
    backgroundColor: Colors.transparent,
    foregroundColor: Colors.white,
    elevation: 0,
    scrolledUnderElevation: 0,
    titleSpacing: 16,
    iconTheme: const IconThemeData(color: Colors.white),
    title: titleWidget ??
        Text(
          title ?? '',
          style: const TextStyle(
            color: Colors.white,
            fontWeight: FontWeight.bold,
            fontSize: 18,
          ),
        ),
    actions: actions,
    flexibleSpace: Container(
      decoration: const BoxDecoration(
        gradient: AppColors.headerGradient,
        boxShadow: [
          BoxShadow(
            color: Color(0x2010b981),
            blurRadius: 8,
            offset: Offset(0, 4),
          ),
        ],
      ),
    ),
  );
}

// ── Centralised ThemeData ──────────────────────────────────────────────────────

ThemeData buildAppTheme() {
  return ThemeData(
    useMaterial3: true,
    brightness: Brightness.light,
    scaffoldBackgroundColor: AppColors.background,
    colorScheme: const ColorScheme.light(
      primary: AppColors.accent,
      surface: AppColors.card,
      onPrimary: Colors.white,
      onSurface: AppColors.textPrimary,
    ),
    cardTheme: const CardThemeData(
      color: AppColors.card,
      elevation: 0,
      margin: EdgeInsets.zero,
    ),
    appBarTheme: const AppBarTheme(
      backgroundColor: Colors.transparent,
      foregroundColor: Colors.white,
      elevation: 0,
      scrolledUnderElevation: 0,
      centerTitle: false,
    ),
    textTheme: const TextTheme(
      bodyLarge:   TextStyle(color: AppColors.textPrimary),
      bodyMedium:  TextStyle(color: AppColors.textPrimary),
      bodySmall:   TextStyle(color: AppColors.textSecondary),
      titleLarge:  TextStyle(color: AppColors.textPrimary,  fontWeight: FontWeight.bold),
      titleMedium: TextStyle(color: AppColors.textPrimary,  fontWeight: FontWeight.w600),
    ),
    dividerTheme: const DividerThemeData(color: AppColors.border),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: AppColors.background,
      border: OutlineInputBorder(
        borderSide: const BorderSide(color: AppColors.border),
        borderRadius: BorderRadius.circular(12),
      ),
      enabledBorder: OutlineInputBorder(
        borderSide: const BorderSide(color: AppColors.border),
        borderRadius: BorderRadius.circular(12),
      ),
      focusedBorder: OutlineInputBorder(
        borderSide: const BorderSide(color: AppColors.accent, width: 1.5),
        borderRadius: BorderRadius.circular(12),
      ),
      labelStyle: const TextStyle(color: AppColors.textSecondary),
      hintStyle:  const TextStyle(color: AppColors.textSecondary),
    ),
    switchTheme: SwitchThemeData(
      thumbColor: WidgetStateProperty.resolveWith((s) =>
          s.contains(WidgetState.selected) ? AppColors.accent : AppColors.textSecondary),
      trackColor: WidgetStateProperty.resolveWith((s) =>
          s.contains(WidgetState.selected)
              ? AppColors.accent.withAlpha(100)
              : AppColors.border),
    ),
    snackBarTheme: const SnackBarThemeData(
      behavior: SnackBarBehavior.floating,
      backgroundColor: AppColors.card,
      contentTextStyle: TextStyle(color: AppColors.textPrimary),
    ),
  );
}
