import 'dart:typed_data';

import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

/// روی غیروب؛ پیش‌نمایش درون‌صفحه پشتیبانی نمی‌شود.
class ReportTemplateEmbeddedPdf extends StatelessWidget {
  final Uint8List bytes;

  const ReportTemplateEmbeddedPdf({super.key, required this.bytes});

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Text(
          appL10n().rptOnDesktopUseTheDownloadPdf,
          textAlign: TextAlign.center,
          style: Theme.of(context).textTheme.bodyMedium,
        ),
      ),
    );
  }
}
