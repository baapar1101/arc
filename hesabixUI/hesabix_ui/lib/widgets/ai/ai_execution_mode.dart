import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';

/// حالت‌های اجرای دستیار AI در چت کسب‌وکار.
abstract final class AIExecutionMode {
  static const analyzer = 'analyzer';
  static const supervised = 'supervised';
  static const autonomous = 'autonomous';
  static const sovereign = 'sovereign';

  static const defaultMode = analyzer;

  static const all = [analyzer, supervised, autonomous];

  static bool isValid(String? value) =>
      value != null && all.contains(value.trim().toLowerCase());

  static String normalize(String? value) {
    final v = (value ?? defaultMode).trim().toLowerCase();
    if (v == sovereign) return supervised;
    return isValid(v) ? v : defaultMode;
  }

  static String label(String mode, AppLocalizations l10n) {
    switch (normalize(mode)) {
      case supervised:
        return l10n.aiExecWithMyApproval;
      case autonomous:
        return l10n.bizInfoAutomatic;
      case sovereign:
        return l10n.aiExecSovereign;
      case analyzer:
      default:
        return l10n.aiExecAnalyst;
    }
  }

  static String description(String mode, AppLocalizations l10n) {
    switch (normalize(mode)) {
      case supervised:
        return l10n.aiExecSupervisedDescription;
      case autonomous:
        return l10n.aiExecAutonomousDescription;
      case sovereign:
        return l10n.aiExecSovereignDescription;
      case analyzer:
      default:
        return l10n.aiExecAnalyzerDescription;
    }
  }

  static IconData icon(String mode) {
    switch (normalize(mode)) {
      case supervised:
        return Icons.verified_user_outlined;
      case autonomous:
        return Icons.bolt_outlined;
      case sovereign:
        return Icons.all_inclusive_rounded;
      case analyzer:
      default:
        return Icons.analytics_outlined;
    }
  }

  static Color accentColor(BuildContext context, String mode) {
    final scheme = Theme.of(context).colorScheme;
    switch (normalize(mode)) {
      case supervised:
        return scheme.primary;
      case autonomous:
        return Colors.amber.shade700;
      case sovereign:
        return scheme.error;
      case analyzer:
      default:
        return scheme.tertiary;
    }
  }

  static bool requiresAutonomousConfirmation(String from, String to) {
    return normalize(from) != autonomous && normalize(to) == autonomous;
  }

  static bool requiresSovereignConfirmation(String from, String to) {
    return normalize(from) != sovereign && normalize(to) == sovereign;
  }

  static bool runsWithoutApproval(String mode) {
    final value = normalize(mode);
    return value == autonomous || value == sovereign;
  }
}
