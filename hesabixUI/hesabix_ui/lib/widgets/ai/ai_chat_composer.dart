import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

import '../../l10n/app_localizations.dart';
import '../../models/ai_models.dart';
import '../../models/ai_voice_models.dart';
import '../../services/voice/voice_phase.dart';
import 'ai_chat_design.dart';
import 'ai_chat_enter_to_send.dart';
import 'ai_chat_execution_mode_chip.dart';
import 'ai_chat_model_chip.dart';
import 'ai_chat_voice_chip.dart';
import 'pet/ai_pet_controller.dart';
import 'voice_status_label.dart';

enum AIChatComposerPlacement { center, bottom }

/// دستورات slash برای میانبر سریع
class SlashCommand {
  final String command;
  final String description;
  final String prompt;
  final IconData icon;

  const SlashCommand({
    required this.command,
    required this.description,
    required this.prompt,
    required this.icon,
  });
}

List<SlashCommand> slashCommands() => [
  SlashCommand(
    command: appL10n().aiCompReport,
    description: appL10n().aiCompFullFinancialReport,
    prompt: appL10n().aiCompPrepareAFullFinancialReportIncluding,
    icon: Icons.bar_chart_rounded,
  ),
  SlashCommand(
    command: appL10n().aiCompInvoice,
    description: appL10n().aiCompSearchInvoices,
    prompt: appL10n().aiCompShowRecentBusinessInvoices,
    icon: Icons.receipt_long_outlined,
  ),
  SlashCommand(
    command: appL10n().aiCompStock,
    description: appL10n().aiCompWarehouseStockStatus,
    prompt: appL10n().aiCompCheckWarehouseStockAndLowStock,
    icon: Icons.inventory_2_outlined,
  ),
  SlashCommand(
    command: appL10n().aiCompCustomers,
    description: appL10n().aiCompCustomersAndDebtors,
    prompt: appL10n().aiCompShowCustomersWithTheHighestDebt,
    icon: Icons.people_outline_rounded,
  ),
  SlashCommand(
    command: appL10n().aiCompDashboard,
    description: appL10n().aiCompDashboardSummary,
    prompt: appL10n().aiCompSummarizeTheOverallBusinessStatusFor,
    icon: Icons.dashboard_outlined,
  ),
  SlashCommand(
    command: appL10n().aiCompCompare,
    description: appL10n().advancedProductionReportMonthly,
    prompt: appL10n().aiCompCompareThisMonthSSalesAnd,
    icon: Icons.compare_arrows_rounded,
  ),
  SlashCommand(
    command: appL10n().aiCompAlert,
    description: appL10n().aiCompFinancialAlerts,
    prompt: appL10n().aiCompReviewImportantFinancialAlertsAndNotes,
    icon: Icons.warning_amber_rounded,
  ),
  SlashCommand(
    command: appL10n().aiPetSlashCommand,
    description: appL10n().aiPetSlashDescription,
    prompt: '',
    icon: Icons.pets_rounded,
  ),
];

class AIChatComposer extends StatefulWidget {
  final TextEditingController controller;
  final FocusNode focusNode;
  final AIChatComposerPlacement placement;
  final bool sending;
  final bool disabled;
  final bool voiceStarting;
  final bool voiceActive;
  final VoicePhase voicePhase;
  final Map<String, dynamic>? voiceStatusEvent;
  final VoidCallback onSend;
  final VoidCallback? onMic;
  final VoidCallback? onDictate;
  final bool dictating;
  final bool dictateBusy;
  final VoidCallback? onStopVoice;
  final VoidCallback? onStopGenerating;
  final VoidCallback? onAttach;
  final VoidCallback? onCapture;
  final bool hasAttachments;
  final List<AIModelCatalogItem> availableModels;
  final String? selectedModelCode;
  final bool modelsLoading;
  final ValueChanged<String?>? onModelChanged;
  final String? modelPricingHint;
  final String executionMode;
  final ValueChanged<String>? onExecutionModeChanged;
  final String busySendMode;
  final ValueChanged<String>? onBusySendModeChanged;
  final bool webSearchEnabled;
  final ValueChanged<bool>? onWebSearchEnabledChanged;
  final List<AIVoiceModelItem> sttModels;
  final List<AIVoiceModelItem> ttsModels;
  final String? selectedSttCode;
  final String? selectedTtsCode;
  final ValueChanged<String>? onSttChanged;
  final ValueChanged<String>? onTtsChanged;
  final bool liveVoice;
  final String liveVoiceId;
  final double liveVoiceSpeed;
  final String liveVoiceLanguage;
  final String voicePartial;
  final void Function({String? voiceId, double? speed, String? language})? onLiveVoiceChanged;

  const AIChatComposer({
    super.key,
    required this.controller,
    required this.focusNode,
    required this.placement,
    required this.sending,
    required this.disabled,
    required this.voiceStarting,
    required this.voiceActive,
    this.voicePhase = VoicePhase.idle,
    this.voiceStatusEvent,
    required this.onSend,
    this.onMic,
    this.onDictate,
    this.dictating = false,
    this.dictateBusy = false,
    this.onStopVoice,
    this.onStopGenerating,
    this.onAttach,
    this.onCapture,
    this.hasAttachments = false,
    this.availableModels = const [],
    this.selectedModelCode,
    this.modelsLoading = false,
    this.onModelChanged,
    this.modelPricingHint,
    this.executionMode = 'analyzer',
    this.onExecutionModeChanged,
    this.busySendMode = 'queue',
    this.onBusySendModeChanged,
    this.webSearchEnabled = true,
    this.onWebSearchEnabledChanged,
    this.sttModels = const [],
    this.ttsModels = const [],
    this.selectedSttCode,
    this.selectedTtsCode,
    this.onSttChanged,
    this.onTtsChanged,
    this.liveVoice = false,
    this.liveVoiceId = 'helios',
    this.liveVoiceSpeed = 1.0,
    this.liveVoiceLanguage = 'fa',
    this.voicePartial = '',
    this.onLiveVoiceChanged,
  });

  @override
  State<AIChatComposer> createState() => _AIChatComposerState();
}

enum _LiveVoiceMenuPage { root, voice, speed, language }

class _AIChatComposerState extends State<AIChatComposer> {
  bool _focused = false;
  bool _hasText = false;
  List<SlashCommand> _slashSuggestions = [];
  final LayerLink _layerLink = LayerLink();
  OverlayEntry? _slashOverlay;
  bool _voiceMenuOpen = false;
  _LiveVoiceMenuPage _voiceMenuPage = _LiveVoiceMenuPage.root;

  @override
  void initState() {
    super.initState();
    widget.focusNode.addListener(_onFocus);
    widget.controller.addListener(_onTextChanged);
    _hasText = widget.controller.text.trim().isNotEmpty;
    _voiceMenuOpen = widget.voiceActive && widget.liveVoice;
  }

  @override
  void didUpdateWidget(covariant AIChatComposer oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.focusNode != widget.focusNode) {
      oldWidget.focusNode.removeListener(_onFocus);
      widget.focusNode.addListener(_onFocus);
    }
    if (oldWidget.controller != widget.controller) {
      oldWidget.controller.removeListener(_onTextChanged);
      widget.controller.addListener(_onTextChanged);
      _hasText = widget.controller.text.trim().isNotEmpty;
    }
    if (!oldWidget.voiceActive && widget.voiceActive && widget.liveVoice) {
      _voiceMenuOpen = true;
      _voiceMenuPage = _LiveVoiceMenuPage.root;
    } else if (oldWidget.voiceActive && !widget.voiceActive) {
      _voiceMenuOpen = false;
      _voiceMenuPage = _LiveVoiceMenuPage.root;
    }
  }

  @override
  void dispose() {
    _removeSlashOverlay();
    widget.focusNode.removeListener(_onFocus);
    widget.controller.removeListener(_onTextChanged);
    super.dispose();
  }

  void _onFocus() {
    final f = widget.focusNode.hasFocus;
    if (f != _focused) {
      setState(() => _focused = f);
      if (!f) _removeSlashOverlay();
    }
  }

  void _onTextChanged() {
    final text = widget.controller.text;
    final hasText = text.trim().isNotEmpty;
    if (hasText != _hasText) setState(() => _hasText = hasText);

    // تشخیص slash command
    _updateSlashSuggestions(text);
  }

  void _updateSlashSuggestions(String text) {
    if (!text.startsWith('/') || text.contains(' ')) {
      if (_slashSuggestions.isNotEmpty || _slashOverlay != null) {
        setState(() => _slashSuggestions = []);
        _removeSlashOverlay();
      }
      return;
    }

    final query = text.toLowerCase();
    final matches = slashCommands()
        .where((c) =>
            c.command.toLowerCase().startsWith(query) ||
            c.description.contains(query.replaceAll('/', '')))
        .toList();

    if (matches.isEmpty) {
      setState(() => _slashSuggestions = []);
      _removeSlashOverlay();
      return;
    }

    setState(() => _slashSuggestions = matches);
    _showSlashOverlay(matches);
  }

  void _showSlashOverlay(List<SlashCommand> commands) {
    _removeSlashOverlay();
    final overlay = Overlay.of(context);
    _slashOverlay = OverlayEntry(
      builder: (ctx) => Positioned(
        width: 300,
        child: CompositedTransformFollower(
          link: _layerLink,
          showWhenUnlinked: false,
          offset: const Offset(0, -8),
          targetAnchor: Alignment.topRight,
          followerAnchor: Alignment.bottomRight,
          child: _SlashCommandOverlay(
            commands: commands,
            onSelect: _selectSlashCommand,
          ),
        ),
      ),
    );
    overlay.insert(_slashOverlay!);
  }

  void _removeSlashOverlay() {
    _slashOverlay?.remove();
    _slashOverlay = null;
  }

  void _selectSlashCommand(SlashCommand cmd) {
    _removeSlashOverlay();
    setState(() => _slashSuggestions = []);
    if (cmd.command == appL10n().aiPetSlashCommand) {
      widget.controller.clear();
      AiPetController.active?.toggleVisible();
      return;
    }
    widget.controller.text = cmd.prompt;
    widget.controller.selection = TextSelection.collapsed(
      offset: cmd.prompt.length,
    );
  }

  bool get _canSend =>
      !widget.disabled && (_hasText || widget.hasAttachments);

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final l10n = appL10n();
    final compact = AIChatDesign.isCompactWidth(context);
    final isCenter = widget.placement == AIChatComposerPlacement.center;
    final composerHint = compact
        ? l10n.aiChatComposerHint
        : l10n.aiChatComposerHintDesktop;
    final voiceLabel = voiceStatusLabel(
      l10n,
      widget.voicePhase,
      lastVoiceStatusEvent: widget.voiceStatusEvent,
    );

    return AnimatedContainer(
      duration: AIChatDesign.layoutTransition,
      curve: Curves.easeOutCubic,
      padding: EdgeInsets.fromLTRB(
        compact ? 16 : 24,
        isCenter ? 0 : 12,
        compact ? 16 : 24,
        isCenter ? 0 : MediaQuery.paddingOf(context).bottom + 12,
      ),
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(
            maxWidth: AIChatDesign.contentMaxWidth,
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              if (widget.voiceActive && widget.liveVoice && _voiceMenuOpen) ...[
                Align(
                  alignment: AlignmentDirectional.centerEnd,
                  child: _LiveVoiceSettingsMenu(
                    page: _voiceMenuPage,
                    voiceId: widget.liveVoiceId,
                    speed: widget.liveVoiceSpeed,
                    language: widget.liveVoiceLanguage,
                    onOpenPage: (page) => setState(() => _voiceMenuPage = page),
                    onVoiceSelected: (value) {
                      widget.onLiveVoiceChanged?.call(voiceId: value);
                      setState(() => _voiceMenuPage = _LiveVoiceMenuPage.root);
                    },
                    onSpeedSelected: (value) {
                      widget.onLiveVoiceChanged?.call(speed: value);
                      setState(() => _voiceMenuPage = _LiveVoiceMenuPage.root);
                    },
                    onLanguageSelected: (value) {
                      widget.onLiveVoiceChanged?.call(language: value);
                      setState(() => _voiceMenuPage = _LiveVoiceMenuPage.root);
                    },
                  ),
                ),
                const SizedBox(height: 8),
              ],
              CompositedTransformTarget(
            link: _layerLink,
            child: AnimatedContainer(
            duration: const Duration(milliseconds: 200),
            decoration: AIChatDesign.composerDecoration(
              theme,
              focused: _focused,
            ),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                if (widget.voiceActive && widget.voicePartial.trim().isNotEmpty)
                  Padding(
                    padding: EdgeInsets.fromLTRB(
                      compact ? 14 : 18,
                      8,
                      compact ? 14 : 18,
                      0,
                    ),
                    child: Text(
                      widget.voicePartial,
                      style: theme.textTheme.bodySmall,
                    ),
                  ),
                if ((widget.voiceStarting || widget.voiceActive) &&
                    (widget.voiceStarting || voiceLabel != null))
                  Padding(
                    padding: EdgeInsets.fromLTRB(
                      compact ? 14 : 18,
                      10,
                      compact ? 14 : 18,
                      0,
                    ),
                    child: Row(
                      children: [
                        Icon(
                          widget.voicePhase == VoicePhase.speaking
                              ? Icons.graphic_eq_rounded
                              : Icons.mic_rounded,
                          size: 18,
                          color: scheme.primary,
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            widget.voiceStarting
                                ? l10n.aiStatusConnecting
                                : (voiceLabel ?? l10n.aiStatusConnecting),
                            style: theme.textTheme.labelLarge?.copyWith(
                              color: scheme.primary,
                            ),
                          ),
                        ),
                      ],
                    ),
                  )
                else if (widget.dictating)
                  Padding(
                    padding: EdgeInsets.fromLTRB(
                      compact ? 14 : 18,
                      10,
                      compact ? 14 : 18,
                      0,
                    ),
                    child: Row(
                      children: [
                        Icon(Icons.mic_rounded, size: 18, color: scheme.primary),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            l10n.aiVoiceListeningDictate,
                            style: theme.textTheme.labelLarge?.copyWith(
                              color: scheme.primary,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                Row(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    Expanded(
                      child: Semantics(
                        textField: true,
                        label: l10n.aiChatComposerSemanticsLabel,
                        child: AIChatEnterToSend(
                          focusNode: widget.focusNode,
                          enabled: _canSend,
                          onSend: widget.onSend,
                          onEnterOverride: _slashSuggestions.isNotEmpty
                              ? () => _selectSlashCommand(
                                    _slashSuggestions.first,
                                  )
                              : null,
                          child: TextField(
                            controller: widget.controller,
                            focusNode: widget.focusNode,
                            enabled: !widget.disabled,
                            minLines: 1,
                            maxLines: isCenter ? 4 : 6,
                            textInputAction: TextInputAction.newline,
                            style: theme.textTheme.bodyLarge,
                            decoration: InputDecoration(
                              hintText: composerHint,
                              hintStyle: TextStyle(
                                color: scheme.onSurfaceVariant.withValues(
                                  alpha: 0.65,
                                ),
                              ),
                              border: InputBorder.none,
                              contentPadding: EdgeInsets.fromLTRB(
                                compact ? 16 : 20,
                                compact ? 14 : 16,
                                4,
                                compact ? 10 : 12,
                              ),
                            ),
                            onSubmitted: (_) {
                              if (_canSend) widget.onSend();
                            },
                          ),
                        ),
                      ),
                    ),
                    Padding(
                      padding: const EdgeInsets.only(left: 2, right: 6, bottom: 6),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          if (widget.onStopGenerating != null)
                            IconButton(
                              tooltip: l10n.aiChatStopGenerating,
                              visualDensity: VisualDensity.compact,
                              onPressed: widget.onStopGenerating,
                              icon: Icon(
                                Icons.stop_circle_outlined,
                                color: scheme.error,
                              ),
                            ),
                          if (widget.onStopGenerating == null || _canSend)
                            _SendButton(
                              sending: false,
                              enabled: _canSend,
                              onPressed: _canSend ? widget.onSend : null,
                            ),
                        ],
                      ),
                    ),
                  ],
                ),
                Padding(
                  padding: EdgeInsets.fromLTRB(
                    compact ? 2 : 4,
                    0,
                    compact ? 6 : 8,
                    compact ? 6 : 8,
                  ),
                  child: Row(
                    children: [
                      if (widget.onAttach != null)
                        IconButton(
                          tooltip: l10n.aiChatAttachFile,
                          visualDensity: VisualDensity.compact,
                          onPressed: widget.disabled ? null : widget.onAttach,
                          icon: Icon(
                            Icons.add_rounded,
                            color: scheme.onSurfaceVariant,
                          ),
                        ),
                      if (widget.onCapture != null)
                        IconButton(
                          key: const Key('chat-camera'),
                          tooltip: l10n.aiChatTakePhoto,
                          visualDensity: VisualDensity.compact,
                          onPressed: widget.disabled ? null : widget.onCapture,
                          icon: Icon(
                            Icons.photo_camera_outlined,
                            color: scheme.onSurfaceVariant,
                          ),
                        ),
                      if (widget.onDictate != null && !widget.voiceActive)
                        IconButton(
                          tooltip: widget.dictating
                              ? l10n.aiVoiceDictateStop
                              : l10n.aiVoiceDictate,
                          visualDensity: VisualDensity.compact,
                          onPressed: widget.disabled ||
                                  widget.sending ||
                                  widget.dictateBusy
                              ? null
                              : widget.onDictate,
                          icon: widget.dictateBusy
                              ? SizedBox(
                                  width: 18,
                                  height: 18,
                                  child: CircularProgressIndicator(
                                    strokeWidth: 2,
                                    color: scheme.primary,
                                  ),
                                )
                              : Icon(
                                  widget.dictating
                                      ? Icons.mic_rounded
                                      : Icons.mic_none_rounded,
                                  color: widget.dictating
                                      ? scheme.primary
                                      : scheme.onSurfaceVariant,
                                ),
                        ),
                      if (widget.onMic != null && !widget.voiceActive)
                        IconButton(
                          tooltip: l10n.aiVoiceStartCall,
                          visualDensity: VisualDensity.compact,
                          onPressed: widget.disabled || widget.voiceStarting
                              ? null
                              : widget.onMic,
                          icon: widget.voiceStarting
                              ? SizedBox(
                                  width: 18,
                                  height: 18,
                                  child: CircularProgressIndicator(
                                    strokeWidth: 2,
                                    color: scheme.primary,
                                  ),
                                )
                              : Icon(
                                  Icons.headphones_rounded,
                                  color: scheme.onSurfaceVariant,
                                ),
                        ),
                      if (widget.voiceActive && widget.liveVoice)
                        IconButton(
                          tooltip: 'تنظیمات گفتگوی صوتی',
                          visualDensity: VisualDensity.compact,
                          onPressed: () => setState(() {
                            _voiceMenuOpen = !_voiceMenuOpen;
                            _voiceMenuPage = _LiveVoiceMenuPage.root;
                          }),
                          icon: Icon(
                            Icons.settings_outlined,
                            color: _voiceMenuOpen
                                ? scheme.primary
                                : scheme.onSurfaceVariant,
                          ),
                        ),
                      if (widget.voiceActive)
                        Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 6),
                          child: _VoiceWave(active: widget.voiceActive),
                        ),
                      if (widget.voiceActive && widget.onStopVoice != null)
                        IconButton(
                          tooltip: l10n.aiVoiceEndCall,
                          visualDensity: VisualDensity.compact,
                          onPressed: widget.voiceStarting
                              ? null
                              : widget.onStopVoice,
                          icon: Icon(
                            Icons.call_end_rounded,
                            color: scheme.error,
                          ),
                        ),
                      if (widget.onWebSearchEnabledChanged != null)
                        IconButton(
                          tooltip: widget.webSearchEnabled
                              ? l10n.aiChatWebSearchOn
                              : l10n.aiChatWebSearchOff,
                          visualDensity: VisualDensity.compact,
                          onPressed: widget.disabled || widget.sending
                              ? null
                              : () => widget.onWebSearchEnabledChanged!(
                                    !widget.webSearchEnabled,
                                  ),
                          icon: Icon(
                            widget.webSearchEnabled
                                ? Icons.public
                                : Icons.public_off,
                            size: 18,
                            color: widget.webSearchEnabled
                                ? scheme.primary
                                : scheme.onSurfaceVariant,
                          ),
                        ),
                      if (widget.onBusySendModeChanged != null)
                        PopupMenuButton<String>(
                          tooltip: l10n.aiChatBusySendLabel,
                          initialValue: widget.busySendMode,
                          onSelected: widget.onBusySendModeChanged,
                          itemBuilder: (context) => [
                            PopupMenuItem(
                              value: 'queue',
                              child: Text(l10n.aiChatBusySendQueue),
                            ),
                            PopupMenuItem(
                              value: 'steer',
                              child: Text(l10n.aiChatBusySendSteer),
                            ),
                          ],
                          child: Padding(
                            padding: const EdgeInsets.symmetric(horizontal: 6),
                            child: Icon(
                              widget.busySendMode == 'steer'
                                  ? Icons.bolt_outlined
                                  : Icons.playlist_add_rounded,
                              size: 18,
                              color: scheme.onSurfaceVariant,
                            ),
                          ),
                        ),
                      if (widget.onExecutionModeChanged != null)
                        Flexible(
                          child: AIChatExecutionModeChip(
                            selectedMode: widget.executionMode,
                            enabled: !widget.disabled && !widget.sending,
                            onChanged: widget.onExecutionModeChanged,
                            compact: true,
                          ),
                        ),
                      if (widget.availableModels.isNotEmpty)
                        Flexible(
                          child: AIChatModelChip(
                            models: widget.availableModels,
                            selectedCode: widget.selectedModelCode,
                            loading: widget.modelsLoading,
                            enabled: !widget.disabled && !widget.sending,
                            onChanged: widget.onModelChanged,
                            pricingHint: widget.modelPricingHint,
                            compact: true,
                          ),
                        ),
                      if (widget.sttModels.isNotEmpty)
                        Flexible(
                          child: AIChatVoicePickChip(
                            kind: 'stt',
                            items: widget.sttModels,
                            selectedCode: widget.selectedSttCode,
                            enabled: !widget.disabled && !widget.sending,
                            onChanged: widget.onSttChanged,
                          ),
                        ),
                      if (widget.ttsModels.isNotEmpty)
                        Flexible(
                          child: AIChatVoicePickChip(
                            kind: 'tts',
                            items: widget.ttsModels,
                            selectedCode: widget.selectedTtsCode,
                            enabled: !widget.disabled && !widget.sending,
                            onChanged: widget.onTtsChanged,
                          ),
                        ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          ),   // CompositedTransformTarget
            ],
          ),
        ),
      ),
    );
  }
}

/// Overlay پیشنهادهای slash command
class _SlashCommandOverlay extends StatelessWidget {
  final List<SlashCommand> commands;
  final ValueChanged<SlashCommand> onSelect;

  const _SlashCommandOverlay({
    required this.commands,
    required this.onSelect,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final isDark = theme.brightness == Brightness.dark;

    return Material(
      elevation: 8,
      borderRadius: BorderRadius.circular(14),
      color: isDark ? scheme.surfaceContainerHigh : scheme.surface,
      child: Container(
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(14),
          border: Border.all(
            color: scheme.outlineVariant.withValues(alpha: 0.4),
          ),
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(12, 8, 12, 4),
              child: Row(
                children: [
                  Icon(Icons.flash_on_rounded,
                      size: 14, color: scheme.primary),
                  const SizedBox(width: 4),
                  Text(
                    appL10n().aiCompQuickCommands,
                    style: theme.textTheme.labelSmall?.copyWith(
                      color: scheme.primary,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ],
              ),
            ),
            const Divider(height: 1, indent: 8, endIndent: 8),
            ...commands.map(
              (cmd) => _SlashCommandTile(
                command: cmd,
                onTap: () => onSelect(cmd),
                theme: theme,
                scheme: scheme,
              ),
            ),
            const SizedBox(height: 4),
          ],
        ),
      ),
    );
  }
}

class _SlashCommandTile extends StatelessWidget {
  final SlashCommand command;
  final VoidCallback onTap;
  final ThemeData theme;
  final ColorScheme scheme;

  const _SlashCommandTile({
    required this.command,
    required this.onTap,
    required this.theme,
    required this.scheme,
  });

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 9),
        child: Row(
          children: [
            Icon(command.icon, size: 18, color: scheme.primary),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    command.command,
                    style: theme.textTheme.bodySmall?.copyWith(
                      fontWeight: FontWeight.w600,
                      color: scheme.onSurface,
                    ),
                  ),
                  Text(
                    command.description,
                    style: theme.textTheme.labelSmall?.copyWith(
                      color: scheme.onSurfaceVariant,
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _SendButton extends StatelessWidget {
  final bool sending;
  final bool enabled;
  final VoidCallback? onPressed;

  const _SendButton({
    required this.sending,
    required this.enabled,
    required this.onPressed,
  });

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final l10n = appL10n();

    return Semantics(
      button: true,
      enabled: enabled,
      label: sending ? l10n.aiChatSendingMessage : l10n.aiChatSendMessage,
      child: Tooltip(
        message: enabled ? l10n.aiChatSendMessage : l10n.aiChatSendDisabledHint,
        child: Material(
          color: enabled ? scheme.primary : scheme.surfaceContainerHighest,
          borderRadius: BorderRadius.circular(20),
          child: InkWell(
            onTap: onPressed,
            borderRadius: BorderRadius.circular(20),
            child: Container(
              width: 40,
              height: 40,
              alignment: Alignment.center,
              child: sending
                  ? SizedBox(
                      width: 20,
                      height: 20,
                      child: CircularProgressIndicator(
                        strokeWidth: 2,
                        color: scheme.onPrimary,
                      ),
                    )
                  : Icon(
                      Icons.arrow_upward_rounded,
                      size: 22,
                      color: enabled
                          ? scheme.onPrimary
                          : scheme.onSurfaceVariant,
                    ),
            ),
          ),
        ),
      ),
    );
  }
}

String _voiceLabel(String id) {
  if (id.isEmpty) return 'Helios';
  return id[0].toUpperCase() + id.substring(1);
}

String _languageLabel(String code) {
  switch (code) {
    case 'en':
      return 'English';
    case 'auto':
      return 'تشخیص خودکار';
    default:
      return 'فارسی';
  }
}

String _speedLabel(double speed) {
  if ((speed - 0.8).abs() < 0.01) return '0.8x';
  if ((speed - 1.2).abs() < 0.01) return '1.2x';
  if ((speed - 1.5).abs() < 0.01) return '1.5x';
  return '1.0x';
}

class _LiveVoiceSettingsMenu extends StatelessWidget {
  const _LiveVoiceSettingsMenu({
    required this.page,
    required this.voiceId,
    required this.speed,
    required this.language,
    required this.onOpenPage,
    required this.onVoiceSelected,
    required this.onSpeedSelected,
    required this.onLanguageSelected,
  });

  final _LiveVoiceMenuPage page;
  final String voiceId;
  final double speed;
  final String language;
  final ValueChanged<_LiveVoiceMenuPage> onOpenPage;
  final ValueChanged<String> onVoiceSelected;
  final ValueChanged<double> onSpeedSelected;
  final ValueChanged<String> onLanguageSelected;

  static const _voices = [
    ('helios', 'Helios'),
    ('ara', 'Ara'),
    ('eve', 'Eve'),
    ('leo', 'Leo'),
    ('rex', 'Rex'),
    ('sal', 'Sal'),
  ];
  static const _speeds = [
    (0.8, '0.8x'),
    (1.0, '1.0x'),
    (1.2, '1.2x'),
    (1.5, '1.5x'),
  ];
  static const _languages = [
    ('fa', 'فارسی'),
    ('auto', 'تشخیص خودکار'),
    ('en', 'English'),
  ];

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final isDark = theme.brightness == Brightness.dark;
    return Material(
      color: isDark ? scheme.surfaceContainerHigh : Colors.white,
      elevation: 8,
      shadowColor: scheme.shadow.withValues(alpha: 0.18),
      borderRadius: BorderRadius.circular(14),
      child: ConstrainedBox(
        constraints: const BoxConstraints(minWidth: 220, maxWidth: 260),
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 6),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: switch (page) {
              _LiveVoiceMenuPage.root => [
                _LiveVoiceMenuRow(
                  label: 'Voice',
                  value: _voiceLabel(voiceId),
                  onTap: () => onOpenPage(_LiveVoiceMenuPage.voice),
                ),
                _LiveVoiceMenuRow(
                  label: 'Speed',
                  value: _speedLabel(speed),
                  onTap: () => onOpenPage(_LiveVoiceMenuPage.speed),
                ),
                _LiveVoiceMenuRow(
                  label: 'Language',
                  value: language == 'auto'
                      ? 'Auto-detect'
                      : _languageLabel(language),
                  onTap: () => onOpenPage(_LiveVoiceMenuPage.language),
                ),
              ],
              _LiveVoiceMenuPage.voice => [
                _LiveVoiceMenuRow(
                  label: 'Voice',
                  value: '',
                  back: true,
                  onTap: () => onOpenPage(_LiveVoiceMenuPage.root),
                ),
                for (final item in _voices)
                  _LiveVoiceChoiceRow(
                    label: item.$2,
                    selected: item.$1 == voiceId,
                    onTap: () => onVoiceSelected(item.$1),
                  ),
              ],
              _LiveVoiceMenuPage.speed => [
                _LiveVoiceMenuRow(
                  label: 'Speed',
                  value: '',
                  back: true,
                  onTap: () => onOpenPage(_LiveVoiceMenuPage.root),
                ),
                for (final item in _speeds)
                  _LiveVoiceChoiceRow(
                    label: item.$2,
                    selected: (item.$1 - speed).abs() < 0.01,
                    onTap: () => onSpeedSelected(item.$1),
                  ),
              ],
              _LiveVoiceMenuPage.language => [
                _LiveVoiceMenuRow(
                  label: 'Language',
                  value: '',
                  back: true,
                  onTap: () => onOpenPage(_LiveVoiceMenuPage.root),
                ),
                for (final item in _languages)
                  _LiveVoiceChoiceRow(
                    label: item.$1 == 'auto' ? 'Auto-detect' : item.$2,
                    selected: item.$1 == language,
                    onTap: () => onLanguageSelected(item.$1),
                  ),
              ],
            },
          ),
        ),
      ),
    );
  }
}

class _LiveVoiceMenuRow extends StatelessWidget {
  const _LiveVoiceMenuRow({
    required this.label,
    required this.value,
    required this.onTap,
    this.back = false,
  });

  final String label;
  final String value;
  final VoidCallback onTap;
  final bool back;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final rtl = Directionality.of(context) == TextDirection.rtl;
    return InkWell(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        child: Row(
          children: [
            if (back) ...[
              Icon(
                rtl ? Icons.chevron_right_rounded : Icons.chevron_left_rounded,
                size: 18,
                color: scheme.onSurfaceVariant,
              ),
              const SizedBox(width: 4),
            ],
            Expanded(
              child: Text(
                label,
                style: theme.textTheme.bodyMedium?.copyWith(
                  fontWeight: FontWeight.w500,
                ),
              ),
            ),
            if (value.isNotEmpty)
              Text(
                value,
                style: theme.textTheme.bodyMedium?.copyWith(
                  color: scheme.onSurfaceVariant,
                ),
              ),
            if (!back) ...[
              const SizedBox(width: 2),
              Icon(
                rtl ? Icons.chevron_left_rounded : Icons.chevron_right_rounded,
                size: 18,
                color: scheme.onSurfaceVariant,
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _LiveVoiceChoiceRow extends StatelessWidget {
  const _LiveVoiceChoiceRow({
    required this.label,
    required this.selected,
    required this.onTap,
  });

  final String label;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    return InkWell(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        child: Row(
          children: [
            Expanded(
              child: Text(label, style: theme.textTheme.bodyMedium),
            ),
            if (selected)
              Icon(Icons.check_rounded, size: 16, color: scheme.primary),
          ],
        ),
      ),
    );
  }
}

class _VoiceWave extends StatefulWidget {
  const _VoiceWave({required this.active});

  final bool active;

  @override
  State<_VoiceWave> createState() => _VoiceWaveState();
}

class _VoiceWaveState extends State<_VoiceWave>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 900),
    )..repeat();
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final color = Theme.of(context).colorScheme.primary;
    return AnimatedBuilder(
      animation: _controller,
      builder: (context, _) {
        return Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            for (var i = 0; i < 5; i++)
              Container(
                width: 3,
                height: 8 +
                    (10 *
                        (0.5 +
                            0.5 *
                                (((_controller.value + i * 0.18) % 1.0)))),
                margin: const EdgeInsets.symmetric(horizontal: 1),
                decoration: BoxDecoration(
                  color: color,
                  borderRadius: BorderRadius.circular(2),
                ),
              ),
          ],
        );
      },
    );
  }
}
