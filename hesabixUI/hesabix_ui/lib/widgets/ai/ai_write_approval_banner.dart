import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/widgets/ai/ai_chat_design.dart';

/// بنر تأیید عملیات نوشتنی پیشنهادی توسط دستیار AI.
class AIWriteApprovalBanner extends StatelessWidget {
  final List<Map<String, dynamic>> pendingOps;
  final bool loading;
  final bool canConfirm;
  final String? blockedReason;
  final VoidCallback onConfirm;
  final VoidCallback onDismiss;
  final bool inline;

  const AIWriteApprovalBanner({
    super.key,
    required this.pendingOps,
    required this.loading,
    this.canConfirm = true,
    this.blockedReason,
    required this.onConfirm,
    required this.onDismiss,
    this.inline = false,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final isDark = theme.brightness == Brightness.dark;

    final accent = scheme.primary;
    final surface = isDark ? scheme.surfaceContainerHigh : scheme.surface;

    if (inline) {
      return Padding(
        padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: AIChatDesign.contentMaxWidth),
            child: Material(
              color: surface,
              borderRadius: BorderRadius.circular(16),
              child: Container(
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(16),
                  border: Border.all(
                    color: accent.withValues(alpha: 0.28),
                  ),
                ),
                child: _buildContent(
                  context,
                  theme: theme,
                  scheme: scheme,
                  accent: accent,
                  compact: true,
                ),
              ),
            ),
          ),
        ),
      );
    }

    final borderGradient = LinearGradient(
      colors: [
        accent.withValues(alpha: 0.55),
        scheme.tertiary.withValues(alpha: 0.45),
      ],
    );

    return Container(
      margin: const EdgeInsets.fromLTRB(16, 4, 16, 10),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(AIChatDesign.cardRadius),
        gradient: borderGradient,
        boxShadow: [
          BoxShadow(
            color: accent.withValues(alpha: isDark ? 0.18 : 0.12),
            blurRadius: 24,
            offset: const Offset(0, 10),
          ),
        ],
      ),
      child: Container(
        margin: const EdgeInsets.all(1.2),
        decoration: BoxDecoration(
          color: surface,
          borderRadius: BorderRadius.circular(AIChatDesign.cardRadius - 1),
        ),
        child: _buildContent(
          context,
          theme: theme,
          scheme: scheme,
          accent: accent,
          compact: false,
        ),
      ),
    );
  }

  Widget _buildContent(
    BuildContext context, {
    required ThemeData theme,
    required ColorScheme scheme,
    required Color accent,
    required bool compact,
  }) {
    final l10n = AppLocalizations.of(context);
    return Semantics(
      container: true,
      liveRegion: true,
      label: l10n.aiChatApprovalBannerLabel,
      child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Padding(
          padding: EdgeInsets.fromLTRB(
            compact ? 14 : 18,
            compact ? 12 : 16,
            compact ? 14 : 18,
            compact ? 8 : 12,
          ),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (!compact)
                Container(
                  width: 44,
                  height: 44,
                  decoration: BoxDecoration(
                    gradient: LinearGradient(
                      begin: Alignment.topLeft,
                      end: Alignment.bottomRight,
                      colors: [
                        accent.withValues(alpha: 0.18),
                        scheme.tertiary.withValues(alpha: 0.14),
                      ],
                    ),
                    borderRadius: BorderRadius.circular(14),
                  ),
                  child: Icon(
                    Icons.verified_user_rounded,
                    color: accent,
                    size: 24,
                  ),
                )
              else
                Icon(Icons.verified_user_outlined, color: accent, size: 20),
              SizedBox(width: compact ? 8 : 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      l10n.aiChatApprovalTitle,
                      style: theme.textTheme.titleSmall?.copyWith(
                        fontWeight: FontWeight.w700,
                        color: scheme.onSurface,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      pendingOps.length <= 1
                          ? l10n.aiChatApprovalBodySingle
                          : l10n.aiChatApprovalBodyMultiple(pendingOps.length),
                      style: theme.textTheme.bodySmall?.copyWith(
                        color: scheme.onSurfaceVariant,
                        height: 1.4,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
            if (!canConfirm && blockedReason != null) ...[
              Padding(
                padding: const EdgeInsets.fromLTRB(18, 0, 18, 10),
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                  decoration: BoxDecoration(
                    color: scheme.errorContainer.withValues(alpha: 0.35),
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Icon(Icons.info_outline_rounded,
                          size: 18, color: scheme.error),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          blockedReason!,
                          style: theme.textTheme.bodySmall?.copyWith(
                            color: scheme.onErrorContainer,
                            height: 1.45,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ],
            if (pendingOps.isNotEmpty)
              ...pendingOps.map(
                (op) => Padding(
                  padding: const EdgeInsets.fromLTRB(14, 0, 14, 8),
                  child: WriteApprovalOpCard(op: op),
                ),
              )
            else if (canConfirm)
              Padding(
                padding: const EdgeInsets.fromLTRB(18, 0, 18, 8),
                child: _SecurityNote(scheme: scheme, theme: theme),
              ),
            Padding(
              padding: const EdgeInsets.fromLTRB(14, 4, 14, 14),
              child: Row(
                children: [
                  Expanded(
                    child: OutlinedButton(
                      onPressed: loading ? null : onDismiss,
                      style: OutlinedButton.styleFrom(
                        padding: const EdgeInsets.symmetric(vertical: 12),
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(14),
                        ),
                        side: BorderSide(
                          color: scheme.outlineVariant.withValues(alpha: 0.7),
                        ),
                      ),
                      child: Text(
                        l10n.aiChatApprovalDismiss,
                        style: TextStyle(
                          color: scheme.onSurfaceVariant,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    flex: 2,
                    child: FilledButton.icon(
                      onPressed: (loading || !canConfirm) ? null : onConfirm,
                      icon: loading
                          ? SizedBox(
                              width: 18,
                              height: 18,
                              child: CircularProgressIndicator(
                                strokeWidth: 2,
                                color: scheme.onPrimary,
                              ),
                            )
                          : const Icon(Icons.check_circle_outline_rounded, size: 20),
                      label: Text(
                        loading
                            ? l10n.aiChatApprovalSending
                            : l10n.aiChatApprovalConfirm,
                        style: const TextStyle(fontWeight: FontWeight.w700),
                      ),
                      style: FilledButton.styleFrom(
                        padding: const EdgeInsets.symmetric(vertical: 12),
                        backgroundColor: accent,
                        foregroundColor: scheme.onPrimary,
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(14),
                        ),
                        elevation: 0,
                      ),
                    ),
                  ),
                ],
              ),
            ),
            if (pendingOps.isNotEmpty)
              Padding(
                padding: EdgeInsets.fromLTRB(
                  compact ? 14 : 18,
                  0,
                  compact ? 14 : 18,
                  compact ? 10 : 14,
                ),
                child: _SecurityNote(scheme: scheme, theme: theme),
              ),
      ],
    ),
    );
  }
}

class _SecurityNote extends StatelessWidget {
  final ColorScheme scheme;
  final ThemeData theme;

  const _SecurityNote({required this.scheme, required this.theme});

  @override
  Widget build(BuildContext context) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(
          Icons.lock_outline_rounded,
          size: 14,
          color: scheme.outline,
        ),
        const SizedBox(width: 6),
        Expanded(
          child: Text(
            AppLocalizations.of(context).aiChatApprovalSecurityNote,
            style: theme.textTheme.labelSmall?.copyWith(
              color: scheme.onSurfaceVariant.withValues(alpha: 0.85),
              height: 1.4,
            ),
          ),
        ),
      ],
    );
  }
}

/// کارت نمایش یک عملیات در انتظار تأیید.
class WriteApprovalOpCard extends StatefulWidget {
  final Map<String, dynamic> op;

  const WriteApprovalOpCard({super.key, required this.op});

  @override
  State<WriteApprovalOpCard> createState() => _WriteApprovalOpCardState();
}

class _WriteApprovalOpCardState extends State<WriteApprovalOpCard> {
  bool _expanded = false;

  static const _hiddenKeys = {'error', 'status', 'message'};

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final label = widget.op['label'] as String? ??
        widget.op['function'] as String? ??
        AppLocalizations.of(context).reportTemplateRowActions;
    final rawArgs = widget.op['arguments'];
    final args = rawArgs is Map<String, dynamic>
        ? Map<String, dynamic>.from(rawArgs)
        : rawArgs is Map
            ? Map<String, dynamic>.from(rawArgs)
            : <String, dynamic>{};
    final displayArgs = Map<String, dynamic>.from(args)
      ..removeWhere((k, v) => _hiddenKeys.contains(k) || v == null || '$v'.isEmpty);
    final previewEntries = displayArgs.entries.take(3).toList();
    final hasMore = displayArgs.length > 3;

    return Material(
      color: scheme.surfaceContainerLowest.withValues(
        alpha: theme.brightness == Brightness.dark ? 0.5 : 0.85,
      ),
      borderRadius: BorderRadius.circular(14),
      child: InkWell(
        onTap: displayArgs.isEmpty ? null : () => setState(() => _expanded = !_expanded),
        borderRadius: BorderRadius.circular(14),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(12, 10, 12, 10),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                children: [
                  Container(
                    padding: const EdgeInsets.all(6),
                    decoration: BoxDecoration(
                      color: scheme.primary.withValues(alpha: 0.1),
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Icon(
                      Icons.edit_note_rounded,
                      size: 18,
                      color: scheme.primary,
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      label,
                      style: theme.textTheme.bodyMedium?.copyWith(
                        fontWeight: FontWeight.w700,
                        color: scheme.onSurface,
                      ),
                    ),
                  ),
                  if (displayArgs.isNotEmpty)
                    Icon(
                      _expanded ? Icons.expand_less_rounded : Icons.expand_more_rounded,
                      size: 20,
                      color: scheme.outline,
                    ),
                ],
              ),
              if (!_expanded && previewEntries.isNotEmpty) ...[
                const SizedBox(height: 8),
                ...previewEntries.map(
                  (e) => Padding(
                    padding: const EdgeInsets.only(top: 2),
                    child: Text(
                      '${_formatArgKey(e.key)}: ${_formatArgValue(e.value)}',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: theme.textTheme.labelSmall?.copyWith(
                        color: scheme.onSurfaceVariant,
                      ),
                    ),
                  ),
                ),
                if (hasMore)
                  Padding(
                    padding: const EdgeInsets.only(top: 4),
                    child: Text(
                      AppLocalizations.of(context).aiWrtAndP0MoreFields('${displayArgs.length - 3}'),
                      style: theme.textTheme.labelSmall?.copyWith(
                        color: scheme.primary,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
              ],
              if (_expanded && displayArgs.isNotEmpty) ...[
                const SizedBox(height: 10),
                const Divider(height: 1),
                const SizedBox(height: 8),
                ...displayArgs.entries.map(
                  (e) => Padding(
                    padding: const EdgeInsets.only(bottom: 6),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        SizedBox(
                          width: 88,
                          child: Text(
                            _formatArgKey(e.key),
                            style: theme.textTheme.labelSmall?.copyWith(
                              color: scheme.onSurfaceVariant,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                        ),
                        Expanded(
                          child: Text(
                            _formatArgValue(e.value),
                            style: theme.textTheme.bodySmall?.copyWith(
                              color: scheme.onSurface,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }

  String _formatArgKey(String key) {
    const labels = {
      'name': AppLocalizations.of(context).firstName,
      'type': AppLocalizations.of(context).categoryType,
      'amount': AppLocalizations.of(context).loanFacilityAmount,
      'total': AppLocalizations.of(context).woocommerceStatsTotalLabel,
      'description': AppLocalizations.of(context).reportTemplateFieldDescription,
      'date': AppLocalizations.of(context).dateLabel,
      'person_id': AppLocalizations.of(context).procPersonId,
      'product_id': AppLocalizations.of(context).productId,
    };
    return labels[key] ?? key.replaceAll('_', ' ');
  }

  String _formatArgValue(dynamic value) {
    if (value is Map || value is List) {
      return value.toString();
    }
    return value.toString();
  }
}
