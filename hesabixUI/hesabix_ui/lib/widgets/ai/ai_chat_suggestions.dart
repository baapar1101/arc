import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/config/brand_config.dart';
import 'ai_chat_design.dart';

class AIChatSuggestion {
  final String label;
  final String prompt;
  final IconData icon;

  const AIChatSuggestion({
    required this.label,
    required this.prompt,
    required this.icon,
  });

  factory AIChatSuggestion.fromApi(Map<String, dynamic> json) {
    return AIChatSuggestion(
      label: json['label'] as String? ?? '',
      prompt: json['prompt'] as String? ?? '',
      icon: _iconFromApiName(json['icon'] as String?),
    );
  }

  static IconData _iconFromApiName(String? name) {
    switch (name) {
      case 'dashboard':
        return Icons.dashboard_outlined;
      case 'receipt':
        return Icons.receipt_long_outlined;
      case 'trending_up':
        return Icons.trending_up_rounded;
      case 'people':
        return Icons.people_outline_rounded;
      case 'inventory':
        return Icons.inventory_2_outlined;
      case 'warning':
        return Icons.warning_amber_rounded;
      case 'psychology':
        return Icons.psychology_outlined;
      case 'track_changes':
        return Icons.track_changes_outlined;
      case 'menu_book':
        return Icons.menu_book_outlined;
      default:
        return Icons.auto_awesome_outlined;
    }
  }
}

/// پیشنهادهای شروع گفتگو — هم‌راستا با کلیدهای insight در API.
const List<AIChatSuggestion> kDefaultAIChatSuggestions = [
  AIChatSuggestion(
    label: AppLocalizations.of(context).aiSugTodayStatusSummary,
    prompt: AppLocalizations.of(context).aiSugUsingLiveDataAndToolsSummarize,
    icon: Icons.dashboard_outlined,
  ),
  AIChatSuggestion(
    label: AppLocalizations.of(context).aiSugStockAlert,
    prompt: AppLocalizations.of(context).aiSugListLowStockProductsWithGet,
    icon: Icons.inventory_2_outlined,
  ),
  AIChatSuggestion(
    label: AppLocalizations.of(context).aiSugInvoiceEntryGuide,
    prompt: AppLocalizations.of(context).aiSugExplainStepByStepHowTo,
    icon: Icons.receipt_long_outlined,
  ),
  AIChatSuggestion(
    label: AppLocalizations.of(context).aiSugFollowUpDebtors,
    prompt: AppLocalizations.of(context).aiSugShowTheMainDebtorsWithGet,
    icon: Icons.people_outline_rounded,
  ),
  AIChatSuggestion(
    label: AppLocalizations.of(context).aiSugProfitAndLossReport,
    prompt: AppLocalizations.of(context).aiSugReadTheCurrentPeriodPAnd,
    icon: Icons.pie_chart_outline_rounded,
  ),
  AIChatSuggestion(
    label: AppLocalizations.of(context).aiSugAccountingHelp,
    prompt: AppLocalizations.of(context).aiSugHelpMePostAJournalPick,
    icon: Icons.account_balance_outlined,
  ),
];

class AIChatSuggestionChips extends StatelessWidget {
  final List<AIChatSuggestion> suggestions;
  final ValueChanged<AIChatSuggestion> onSelected;
  final bool enabled;

  const AIChatSuggestionChips({
    super.key,
    this.suggestions = kDefaultAIChatSuggestions,
    required this.onSelected,
    this.enabled = true,
  });

  @override
  Widget build(BuildContext context) {
    final compact = AIChatDesign.isCompactWidth(context);

    return Wrap(
      alignment: compact ? WrapAlignment.start : WrapAlignment.center,
      spacing: 8,
      runSpacing: 8,
      children: [
        for (final s in suggestions)
          _SuggestionChip(
            suggestion: s,
            enabled: enabled,
            onTap: () => onSelected(
              AIChatSuggestion(
                label: s.label,
                prompt: BrandConfig.rebrand(s.prompt),
                icon: s.icon,
              ),
            ),
          ),
      ],
    );
  }
}

class _SuggestionChip extends StatefulWidget {
  final AIChatSuggestion suggestion;
  final bool enabled;
  final VoidCallback onTap;

  const _SuggestionChip({
    required this.suggestion,
    required this.enabled,
    required this.onTap,
  });

  @override
  State<_SuggestionChip> createState() => _SuggestionChipState();
}

class _SuggestionChipState extends State<_SuggestionChip> {
  bool _hovered = false;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;

    return MouseRegion(
      onEnter: (_) => setState(() => _hovered = true),
      onExit: (_) => setState(() => _hovered = false),
      child: Material(
        color: Colors.transparent,
        child: InkWell(
          onTap: widget.enabled ? widget.onTap : null,
          borderRadius: BorderRadius.circular(AIChatDesign.chipRadius),
          child: AnimatedContainer(
            duration: const Duration(milliseconds: 180),
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 9),
            decoration: AIChatDesign.chipDecoration(theme).copyWith(
              color: _hovered && widget.enabled
                  ? scheme.surfaceContainerHigh
                  : scheme.surfaceContainerHighest.withValues(alpha: 0.4),
              border: Border.all(
                color: _hovered && widget.enabled
                    ? scheme.outlineVariant.withValues(alpha: 0.5)
                    : Colors.transparent,
              ),
            ),
            child: Text(
              widget.suggestion.label,
              style: theme.textTheme.labelLarge?.copyWith(
                fontWeight: FontWeight.w500,
                color: widget.enabled
                    ? scheme.onSurface
                    : scheme.onSurfaceVariant.withValues(alpha: 0.5),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
