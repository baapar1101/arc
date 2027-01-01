import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

import 'ai_chat_design.dart';

/// نوار ظرفیت context گفت‌وگو (تخمینی از سرور).
class AIChatContextBar extends StatelessWidget {
  final double? usageRatio;
  final double? usagePercent;
  final bool historySummarized;
  final int? billedInputTokens;
  final double? cacheHitRatio;

  const AIChatContextBar({
    super.key,
    this.usageRatio,
    this.usagePercent,
    this.historySummarized = false,
    this.billedInputTokens,
    this.cacheHitRatio,
  });

  @override
  Widget build(BuildContext context) {
    final ratio = usageRatio;
    final hasBilling = cacheHitRatio != null || billedInputTokens != null;
    if ((ratio == null || ratio <= 0) && !hasBilling) {
      return const SizedBox.shrink();
    }
    if (!hasBilling &&
        !historySummarized &&
        (ratio ?? 0) < AIChatDesign.contextBarMinRatio) {
      return const SizedBox.shrink();
    }

    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final pct = usagePercent ?? ((ratio ?? 0) * 100);
    final clamped = (ratio ?? 0).clamp(0.0, 1.0);
    final color = clamped >= 0.9
        ? scheme.error
        : clamped >= 0.75
            ? scheme.tertiary
            : scheme.primary;

    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 0, 16, 6),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Icon(Icons.memory_outlined, size: 14, color: scheme.onSurfaceVariant),
              const SizedBox(width: 6),
              Text(
                appL10n().aiCtxConversationCapacityP0('${pct.toStringAsFixed(0)}'),
                style: theme.textTheme.labelSmall?.copyWith(
                  color: scheme.onSurfaceVariant,
                ),
              ),
              if (historySummarized) ...[
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    appL10n().aiCtxHistorySummarized,
                    style: theme.textTheme.labelSmall?.copyWith(
                      color: scheme.tertiary,
                    ),
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              ],
            ],
          ),
          if (cacheHitRatio != null || billedInputTokens != null)
            Padding(
              padding: const EdgeInsets.only(top: 2),
              child: Text(
                [
                  if (cacheHitRatio != null)
                    appL10n().aiCtxCacheHitP0(
                      (cacheHitRatio! * 100).clamp(0, 100).toStringAsFixed(0),
                    ),
                  if (billedInputTokens != null)
                    appL10n().aiCtxBilledInputP0('$billedInputTokens'),
                ].join(' · '),
                style: theme.textTheme.labelSmall?.copyWith(
                  color: scheme.onSurfaceVariant,
                ),
              ),
            ),
          if (clamped > 0) ...[
            const SizedBox(height: 4),
            ClipRRect(
              borderRadius: BorderRadius.circular(4),
              child: LinearProgressIndicator(
                value: clamped,
                minHeight: 4,
                backgroundColor: scheme.surfaceContainerHighest,
                color: color,
              ),
            ),
          ],
        ],
      ),
    );
  }
}
