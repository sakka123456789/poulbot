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

  /// Transparent card with white border.
  static final cardDecoration = BoxDecoration(
    color: Colors.transparent,
    borderRadius: const BorderRadius.all(Radius.circular(16)),
    border: Border.all(color: Colors.white.withAlpha(180), width: 1.2),
  );

  // ── Gradient card variants (kept for reference, unused visually) ────────────

  static const cardGradientLight = LinearGradient(
    colors: [Color(0xff6ee7b7), Color(0xff34d399)],
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
  );

  static const cardGradientMedium = LinearGradient(
    colors: [Color(0xff34d399), Color(0xff10b981)],
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
  );

  static const cardGradientDark = LinearGradient(
    colors: [Color(0xff10b981), Color(0xff047857)],
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
  );

  /// Transparent card with white border (replaces gradient variant).
  static BoxDecoration gradientCardDecoration({LinearGradient? gradient}) =>
      BoxDecoration(
        color: Colors.transparent,
        borderRadius: const BorderRadius.all(Radius.circular(16)),
        border: Border.all(color: Colors.white.withAlpha(180), width: 1.2),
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
    brightness: Brightness.dark,
    scaffoldBackgroundColor: Colors.transparent,
    colorScheme: const ColorScheme.dark(
      primary: AppColors.accent,
      surface: Colors.transparent,
      onPrimary: Colors.white,
      onSurface: Colors.white,
    ),
    cardTheme: CardThemeData(
      color: Colors.transparent,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: BorderSide(color: Colors.white.withAlpha(180), width: 1.2),
      ),
    ),
    appBarTheme: const AppBarTheme(
      backgroundColor: Colors.transparent,
      foregroundColor: Colors.white,
      elevation: 0,
      scrolledUnderElevation: 0,
      centerTitle: false,
    ),
    textTheme: const TextTheme(
      bodyLarge:   TextStyle(color: Colors.white),
      bodyMedium:  TextStyle(color: Colors.white),
      bodySmall:   TextStyle(color: Colors.white70),
      titleLarge:  TextStyle(color: Colors.white, fontWeight: FontWeight.bold),
      titleMedium: TextStyle(color: Colors.white, fontWeight: FontWeight.w600),
    ),
    dividerTheme: DividerThemeData(color: Colors.white.withAlpha(80)),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: Colors.white.withAlpha(30),
      border: OutlineInputBorder(
        borderSide: BorderSide(color: Colors.white.withAlpha(150)),
        borderRadius: BorderRadius.circular(12),
      ),
      enabledBorder: OutlineInputBorder(
        borderSide: BorderSide(color: Colors.white.withAlpha(150)),
        borderRadius: BorderRadius.circular(12),
      ),
      focusedBorder: OutlineInputBorder(
        borderSide: const BorderSide(color: Colors.white, width: 1.5),
        borderRadius: BorderRadius.circular(12),
      ),
      labelStyle: const TextStyle(color: Colors.white70),
      hintStyle:  const TextStyle(color: Colors.white54),
    ),
    switchTheme: SwitchThemeData(
      thumbColor: WidgetStateProperty.resolveWith((s) =>
          s.contains(WidgetState.selected) ? AppColors.accent : Colors.white54),
      trackColor: WidgetStateProperty.resolveWith((s) =>
          s.contains(WidgetState.selected)
              ? AppColors.accent.withAlpha(100)
              : Colors.white24),
    ),
    snackBarTheme: const SnackBarThemeData(
      behavior: SnackBarBehavior.floating,
      backgroundColor: Color(0xff1e293b),
      contentTextStyle: TextStyle(color: Colors.white),
    ),
  );
}
