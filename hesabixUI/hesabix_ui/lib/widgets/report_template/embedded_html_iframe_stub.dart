import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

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
      child: Text(appL10n().rptHtmlPreviewIsOnlyAvailableOn),
    );
  }
}
