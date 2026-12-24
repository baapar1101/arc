import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/models/support_models.dart';
import 'package:hesabix_ui/core/calendar_controller.dart';
import 'package:hesabix_ui/core/date_utils.dart' as date_utils;
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'ticket_status_chip.dart';
import 'priority_indicator.dart';
import 'sla_indicator.dart';
import 'support_unread_badge.dart';

class TicketCard extends StatelessWidget {
  final SupportTicket ticket;
  final CalendarController? calendarController;
  final VoidCallback? onTap;
  final bool showUserInfo;

  const TicketCard({
    super.key,
    required this.ticket,
    this.calendarController,
    this.onTap,
    this.showUserInfo = false,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    
    return Container(
      margin: const EdgeInsets.symmetric(vertical: 6, horizontal: 8),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(12),
        boxShadow: [
          BoxShadow(
            color: theme.colorScheme.shadow.withValues(alpha: 0.08),
            blurRadius: 8,
            offset: const Offset(0, 2),
          ),
        ],
      ),
      child: Material(
        color: theme.colorScheme.surface,
        borderRadius: BorderRadius.circular(12),
        child: InkWell(
          onTap: onTap,
          borderRadius: BorderRadius.circular(12),
          child: Container(
            padding: const EdgeInsets.all(20),
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(12),
              border: Border.all(
                color: theme.colorScheme.outline.withValues(alpha: 0.1),
                width: 1,
              ),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // Header with title and status
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        ticket.title,
                        style: theme.textTheme.titleLarge?.copyWith(
                          fontWeight: ticket.isUnreadForUser ? FontWeight.w800 : FontWeight.w700,
                          color: theme.colorScheme.onSurface,
                        ),
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                    SupportUnreadBadge(show: ticket.isUnreadForUser),
                    const SizedBox(width: 12),
                    if (ticket.status != null) TicketStatusChip(status: ticket.status!),
                  ],
                ),
                
                if (ticket.lastMessagePreview.trim().isNotEmpty ||
                    ticket.description.trim().isNotEmpty) ...[
                  const SizedBox(height: 12),
                  Text(
                    ticket.lastMessagePreview.trim().isNotEmpty
                        ? ticket.lastMessagePreview
                        : ticket.description,
                    style: theme.textTheme.bodyMedium?.copyWith(
                      color: theme.colorScheme.onSurface.withValues(alpha: 0.8),
                      height: 1.4,
                      fontWeight: ticket.isUnreadForUser ? FontWeight.w600 : FontWeight.w400,
                    ),
                    maxLines: 3,
                    overflow: TextOverflow.ellipsis,
                  ),
                ],
                const SizedBox(height: 16),
                // Tags and metadata row
                Row(
                  children: [
                    if (ticket.category != null) ...[
                      _buildInfoChip(
                        context,
                        Icons.category_outlined,
                        ticket.category!.name,
                        theme.colorScheme.primary,
                      ),
                      const SizedBox(width: 8),
                    ],
                    if (ticket.priority != null) ...[
                      PriorityIndicator(
                        priority: ticket.priority!,
                        isSmall: true,
                      ),
                      const SizedBox(width: 8),
                    ],
                    if (showUserInfo && !ticket.isClosedFinal) ...[
                      SlaIndicator(slaStatus: ticket.slaStatus),
                      const SizedBox(width: 8),
                    ],
                    const Spacer(),
                    _buildTimeChip(context, ticket.createdAt),
                  ],
                ),
                
                if (showUserInfo && ticket.user != null) ...[
                  const SizedBox(height: 12),
                  _buildUserInfo(context, ticket),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildTimeChip(BuildContext context, DateTime dateTime) {
    final theme = Theme.of(context);
    final l10n = appL10n();
    
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
      decoration: BoxDecoration(
        color: theme.colorScheme.surfaceContainerHighest.withValues(alpha: 0.5),
        borderRadius: BorderRadius.circular(8),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(
            Icons.access_time,
            size: 12,
            color: theme.colorScheme.onSurfaceVariant.withValues(alpha: 0.7),
          ),
          const SizedBox(width: 4),
          Text(
            _formatDate(dateTime, l10n),
            style: theme.textTheme.bodySmall?.copyWith(
              color: theme.colorScheme.onSurfaceVariant.withValues(alpha: 0.8),
              fontWeight: FontWeight.w500,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildUserInfo(BuildContext context, SupportTicket ticket) {
    final theme = Theme.of(context);
    final l10n = appL10n();
    
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: theme.colorScheme.surfaceContainerHighest.withValues(alpha: 0.3),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Row(
        children: [
          CircleAvatar(
            radius: 16,
            backgroundColor: theme.colorScheme.primary.withValues(alpha: 0.1),
            child: Icon(
              Icons.person,
              size: 16,
              color: theme.colorScheme.primary,
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  l10n.createdBy,
                  style: theme.textTheme.bodySmall?.copyWith(
                    color: theme.colorScheme.onSurfaceVariant.withValues(alpha: 0.7),
                    fontWeight: FontWeight.w500,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  ticket.user!.displayName,
                  style: theme.textTheme.bodyMedium?.copyWith(
                    color: theme.colorScheme.onSurface,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ],
            ),
          ),
          if (ticket.assignedOperator != null) ...[
            const SizedBox(width: 12),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
              decoration: BoxDecoration(
                color: theme.colorScheme.secondary.withValues(alpha: 0.1),
                borderRadius: BorderRadius.circular(8),
              ),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(
                    Icons.support_agent,
                    size: 12,
                    color: theme.colorScheme.secondary,
                  ),
                  const SizedBox(width: 4),
                  Text(
                    ticket.assignedOperator!.displayName,
                    style: theme.textTheme.bodySmall?.copyWith(
                      color: theme.colorScheme.secondary,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildInfoChip(
    BuildContext context,
    IconData icon,
    String text,
    Color color,
  ) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.1),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(
          color: color.withValues(alpha: 0.2),
          width: 1,
        ),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(
            icon,
            size: 14,
            color: color,
          ),
          const SizedBox(width: 6),
          Text(
            text,
            style: TextStyle(
              fontSize: 12,
              color: color,
              fontWeight: FontWeight.w600,
            ),
          ),
        ],
      ),
    );
  }

  String _formatDate(DateTime dateTime, AppLocalizations l10n) {
    // Ensure dateTime is in local timezone
    final localDateTime = dateTime.isUtc ? dateTime.toLocal() : dateTime;
    final now = DateTime.now();
    final difference = now.difference(localDateTime);

    // If the difference is negative (future time), show just now
    if (difference.isNegative) {
      return l10n.justNow;
    }

    // For recent tickets (less than 24 hours), show relative time
    if (difference.inDays == 0) {
      if (difference.inHours > 0) {
        return l10n.hoursAgo(difference.inHours.toString());
      } else if (difference.inMinutes > 0) {
        return l10n.minutesAgo(difference.inMinutes.toString());
      } else if (difference.inSeconds > 10) {
        return l10n.justNow;
      } else {
        return l10n.justNow;
      }
    }

    // For older tickets, show full date
    final isJalali = calendarController?.isJalali ?? true;
    return date_utils.HesabixDateUtils.formatForDisplay(localDateTime, isJalali);
  }
}
