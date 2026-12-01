import '../l10n/app_localizations.dart';

/// Field-name helper for workflow node config (labels live in ARB).
extension WorkflowLocalizations on AppLocalizations {
  String formatFieldName(String fieldKey) {
    return fieldKey
        .replaceAll('_', ' ')
        .split(' ')
        .map((word) => word.isEmpty ? '' : word[0].toUpperCase() + word.substring(1))
        .join(' ');
  }
}
