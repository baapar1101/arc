import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

/// Unread indicator dot for ticket list rows.
class SupportUnreadBadge extends StatelessWidget {
  final bool show;
  final double size;

  const SupportUnreadBadge({super.key, required this.show, this.size = 8});

  @override
  Widget build(BuildContext context) {
    if (!show) return const SizedBox.shrink();
    return Semantics(
      label: appL10n().supportTabUnread,
      child: Container(
        width: size,
        height: size,
        margin: const EdgeInsetsDirectional.only(start: 6),
        decoration: BoxDecoration(
          color: Theme.of(context).colorScheme.primary,
          shape: BoxShape.circle,
        ),
      ),
    );
  }
}
