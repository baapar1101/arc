import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/core/calendar_controller.dart';
import 'package:hesabix_ui/core/date_utils.dart' as date_utils;
import 'package:hesabix_ui/models/support_models.dart';

class TicketEventTimeline extends StatelessWidget {
  final List<SupportTicketEvent> events;
  final CalendarController? calendarController;
  final bool initiallyExpanded;

  const TicketEventTimeline({
    super.key,
    required this.events,
    this.calendarController,
    this.initiallyExpanded = false,
  });

  String _labelFor(SupportTicketEvent event) {
    switch (event.eventType) {
      case 'status_changed':
        return appL10n().changeStatus;
      case 'priority_changed':
        return appL10n().tktEvPriorityChange;
      case 'assigned':
        return appL10n().tktEvOperatorAssignment;
      case 'closed':
        return appL10n().tktEvClosed;
      case 'reopened':
        return appL10n().tktEvReopened;
      case 'business_grant.requested':
        return appL10n().tktEvBusinessGrantRequested;
      case 'business_grant.approved':
        return appL10n().tktEvBusinessGrantApproved;
      case 'business_grant.denied':
        return appL10n().tktEvBusinessGrantDenied;
      case 'business_grant.revoked':
        return appL10n().tktEvBusinessGrantRevoked;
      default:
        return event.eventType;
    }
  }

  IconData _iconFor(String type) {
    switch (type) {
      case 'assigned':
        return Icons.person_add_alt_1;
      case 'closed':
        return Icons.lock;
      case 'reopened':
        return Icons.lock_open;
      case 'priority_changed':
        return Icons.flag;
      default:
        return Icons.history;
    }
  }

  @override
  Widget build(BuildContext context) {
    if (events.isEmpty) {
      return const SizedBox.shrink();
    }

    final theme = Theme.of(context);
    final isJalali = calendarController?.isJalali ?? true;

    return ExpansionTile(
      initiallyExpanded: initiallyExpanded,
      leading: Icon(Icons.timeline, color: theme.colorScheme.primary),
      title: Text(appL10n().tktEvEventHistoryP0('${events.length}')),
      children: events
          .map(
            (event) => ListTile(
              dense: true,
              leading: Icon(_iconFor(event.eventType), size: 18),
              title: Text(_labelFor(event)),
              subtitle: Text(
                date_utils.HesabixDateUtils.formatDateTime(
                  event.createdAt.isUtc ? event.createdAt.toLocal() : event.createdAt,
                  isJalali,
                ),
                style: theme.textTheme.bodySmall,
              ),
            ),
          )
          .toList(),
    );
  }
}
