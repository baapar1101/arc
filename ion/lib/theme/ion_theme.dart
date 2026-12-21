import 'package:ion/theme/app_fonts.dart';
import 'package:material_ui/material_ui.dart';

const TextHeightBehavior ionTextHeight = TextHeightBehavior(
  applyHeightToFirstAscent: true,
  applyHeightToLastDescent: true,
  leadingDistribution: TextLeadingDistribution.even,
);

TextStyle ionText({
  double size = 15,
  FontWeight weight = FontWeight.w500,
  Color? color,
  double height = 1.7,
}) {
  return TextStyle(
    fontFamily: appFontFamily,
    fontSize: size,
    height: height,
    fontWeight: weight,
    color: color,
    leadingDistribution: TextLeadingDistribution.even,
  );
}

ThemeData ionTheme(Brightness brightness) {
  final dark = brightness == Brightness.dark;
  final scheme =
      ColorScheme.fromSeed(
        seedColor: const Color(0xFF2F6BFF),
        brightness: brightness,
      ).copyWith(
        primary: dark ? const Color(0xFFF4F4F4) : const Color(0xFF111111),
        onPrimary: dark ? const Color(0xFF111111) : const Color(0xFFFFFFFF),
        surface: dark ? const Color(0xFF1A1A1A) : const Color(0xFFFCFCFC),
        onSurface: dark ? const Color(0xFFF4F4F4) : const Color(0xFF111111),
        onSurfaceVariant: dark
            ? const Color(0xFFB7B7C3)
            : const Color(0xFF6E6E80),
        outline: dark ? const Color(0xFF3A3A3A) : const Color(0xFFE4E4E4),
        surfaceBright: dark ? const Color(0xFF2C2C2C) : const Color(0xFFFFFFFF),
        surfaceContainerLowest: dark
            ? const Color(0xFF101010)
            : const Color(0xFFFFFFFF),
        surfaceContainerLow: dark
            ? const Color(0xFF141414)
            : const Color(0xFFF5F5F5),
        surfaceContainer: dark
            ? const Color(0xFF1E1E1E)
            : const Color(0xFFF7F7F7),
        surfaceContainerHigh: dark
            ? const Color(0xFF242424)
            : const Color(0xFFF3F3F4),
        surfaceContainerHighest: dark
            ? const Color(0xFF242424)
            : const Color(0xFFF3F3F4),
        error: const Color(0xFFD92D20),
        onError: const Color(0xFFFFFFFF),
        errorContainer: dark
            ? const Color(0xFF3F1D1D)
            : const Color(0xFFFFF1F1),
        onErrorContainer: dark
            ? const Color(0xFFFFB4AB)
            : const Color(0xFFB42318),
      );
  final label = ionText(size: 15, weight: FontWeight.w600, height: 1.8);
  final buttonShape = RoundedRectangleBorder(
    borderRadius: BorderRadius.circular(16),
  );
  ButtonStyle buttonStyle(Color background, Color foreground) {
    return ButtonStyle(
      backgroundColor: WidgetStatePropertyAll(background),
      foregroundColor: WidgetStatePropertyAll(foreground),
      overlayColor: WidgetStatePropertyAll(foreground.withValues(alpha: 0.08)),
      padding: const WidgetStatePropertyAll(
        EdgeInsets.symmetric(horizontal: 20, vertical: 14),
      ),
      minimumSize: const WidgetStatePropertyAll(Size(48, 56)),
      tapTargetSize: MaterialTapTargetSize.padded,
      textStyle: WidgetStatePropertyAll(label),
      shape: WidgetStatePropertyAll(buttonShape),
    );
  }

  return ThemeData(
    useMaterial3: true,
    brightness: brightness,
    fontFamily: appFontFamily,
    colorScheme: scheme,
    scaffoldBackgroundColor: scheme.surface,
    dialogTheme: DialogThemeData(backgroundColor: scheme.surfaceBright),
    drawerTheme: DrawerThemeData(backgroundColor: scheme.surfaceContainerLow),
    textTheme: TextTheme(
      headlineMedium: ionText(size: 32, weight: FontWeight.w600, height: 1.45),
      titleMedium: ionText(size: 16, weight: FontWeight.w600, height: 1.6),
      bodyMedium: ionText(size: 15, height: 1.7),
      bodySmall: ionText(size: 13, height: 1.7),
      labelLarge: label,
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: buttonStyle(scheme.primary, scheme.onPrimary),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: buttonStyle(Colors.transparent, scheme.onSurface).copyWith(
        side: WidgetStatePropertyAll(BorderSide(color: scheme.outline)),
      ),
    ),
    textButtonTheme: TextButtonThemeData(
      style: TextButton.styleFrom(
        foregroundColor: scheme.onSurface,
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
        minimumSize: const Size(48, 48),
        tapTargetSize: MaterialTapTargetSize.padded,
        textStyle: ionText(size: 14, weight: FontWeight.w600, height: 1.7),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: scheme.surfaceBright,
      contentPadding: const EdgeInsets.symmetric(horizontal: 18, vertical: 18),
      hintStyle: ionText(size: 15, color: scheme.onSurfaceVariant, height: 1.7),
      border: _fieldBorder(scheme.outline),
      enabledBorder: _fieldBorder(scheme.outline),
      focusedBorder: _fieldBorder(scheme.onSurface, width: 1.4),
    ),
  );
}

/// کارت، جعبهٔ گفتگو و گزینهٔ انتخاب‌شده: روشن‌تر از زمینه در هر دو تم.
Color ionRaised(ColorScheme scheme) => scheme.surfaceBright;

/// فیلد داخل جعبهٔ گفتگو و جستجو؛ حاشیه و پس‌زمینهٔ فرم را برنمی‌دارد.
InputDecoration ionBareField({String? hint, TextStyle? hintStyle}) {
  return InputDecoration(
    hintText: hint,
    hintStyle: hintStyle,
    filled: false,
    border: InputBorder.none,
    enabledBorder: InputBorder.none,
    focusedBorder: InputBorder.none,
    disabledBorder: InputBorder.none,
    errorBorder: InputBorder.none,
    focusedErrorBorder: InputBorder.none,
    contentPadding: const EdgeInsets.symmetric(vertical: 12),
  );
}

OutlineInputBorder _fieldBorder(Color color, {double width = 1}) {
  return OutlineInputBorder(
    borderRadius: BorderRadius.circular(16),
    borderSide: BorderSide(color: color, width: width),
  );
}
