import 'package:flutter/material.dart';

/// Wraps any screen body with the farm background image + dark overlay.
/// Usage:
///   Scaffold(
///     body: AppBackground(child: YourContent()),
///   )
class AppBackground extends StatelessWidget {
  final Widget child;
  final double overlayOpacity;

  const AppBackground({
    super.key,
    required this.child,
    this.overlayOpacity = 0.30,
  });

  @override
  Widget build(BuildContext context) {
    return Stack(
      fit: StackFit.expand,
      children: [
        // ── Background image ────────────────────────────────────────
        Image.asset(
          'assets/images/aaa111.png',
          fit: BoxFit.cover,
          errorBuilder: (context2, err, stack) => Container(color: const Color(0xff0d1f0d)),
        ),

        // ── Dark overlay for readability ────────────────────────────
        Container(
          decoration: BoxDecoration(
            gradient: LinearGradient(
              begin: Alignment.topCenter,
              end: Alignment.bottomCenter,
              colors: [
                Colors.black.withAlpha((overlayOpacity * 255 * 0.9).toInt()),
                Colors.black.withAlpha((overlayOpacity * 255).toInt()),
              ],
            ),
          ),
        ),

        // ── Screen content ──────────────────────────────────────────
        child,
      ],
    );
  }
}
