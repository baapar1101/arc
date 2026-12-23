import 'package:flutter/widgets.dart';

import '../../l10n/app_localizations.dart';

class StudioHtmlFrame extends StatelessWidget {
  const StudioHtmlFrame({
    super.key,
    required this.html,
    required this.title,
    required this.viewport,
    required this.scale,
    required this.interactive,
    required this.revision,
    required this.selected,
    required this.onEdit,
    this.readOnlyScroll = false,
  });

  final String html, title;
  final Size viewport;
  final double scale;
  final bool interactive;
  final bool readOnlyScroll;
  final String revision;
  final int? selected;
  final ValueChanged<Map<String, dynamic>> onEdit;

  @override
  Widget build(BuildContext context) => Center(
    child: Text(AppLocalizations.of(context).rptHtmlPreviewIsOnlyAvailableOn),
  );
}
