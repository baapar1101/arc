import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';

class ReportTemplateEmbeddedHtml extends StatelessWidget {
  final String html;
  final Map<String, dynamic>? previewMarginsMm;

  const ReportTemplateEmbeddedHtml({
    super.key,
    required this.html,
    this.previewMarginsMm,
  });

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Text(AppLocalizations.of(context).rptHtmlPreviewIsOnlyAvailableOn),
    );
  }
}
