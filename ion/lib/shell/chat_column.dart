import 'dart:async';
import 'dart:math' as math;
import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';
import 'package:ion/chat/chat_camera_capture_screen.dart';
import 'package:ion/chat/chat_camera_support.dart';
import 'package:ion/chat/rich_content.dart';
import 'package:ion/l10n/generated/app_localizations.dart';
import 'package:ion/settings/chat_preferences.dart';
import 'package:ion/shell/assistant_sheets.dart';
import 'package:ion/shell/mode_picker.dart';
import 'package:ion/shell/create_business_dialog.dart';
import 'package:ion/shell/package_offer.dart';
import 'package:ion/shell/quota_banner.dart';
import 'package:ion/shell/upgrade_banner.dart';
import 'package:ion/theme/ion_theme.dart';
import 'package:ion/voice/dictation_cues.dart';
import 'package:ion/voice/dictation_editor.dart';
import 'package:ion/voice/dictation_stt.dart';
import 'package:ion/voice/s3/dictation_log.dart';
import 'package:ion/workspace/workspace_api.dart';
import 'package:ion/workspace/workspace_controller.dart';
import 'package:material_ui/material_ui.dart';

class ChatColumn extends StatefulWidget {
  const ChatColumn({
    required this.workspace,
    required this.chat,
    required this.showMenu,
    required this.onMenu,
    super.key,
  });

  final WorkspaceController workspace;
  final ChatPreferences chat;
  final bool showMenu;
  final VoidCallback onMenu;

  @override
  State<ChatColumn> createState() => _ChatColumnState();
}

class _ChatColumnState extends State<ChatColumn> {
  final TextEditingController _input = TextEditingController();
  final FocusNode _focus = FocusNode();
  final ScrollController _scroll = ScrollController();
  final DictationEditor _dictation = DictationEditor();
  final DictationCues _cues = AssetDictationCues();
  StreamSubscription<DictationEvent>? _dictationSub;
  bool _applyingDictation = false;
  bool _userInterruptedDictation = false;
  String _tail = '';

  @override
  void initState() {
    super.initState();
    _input.addListener(_onInputChanged);
    _listenDictation(widget.workspace);
  }

  @override
  void dispose() {
    _dictationSub?.cancel();
    _input.removeListener(_onInputChanged);
    if (widget.workspace.dictating) {
      unawaited(widget.workspace.cancelDictation());
    }
    _input.dispose();
    _focus.dispose();
    _scroll.dispose();
    super.dispose();
  }

  @override
  void didUpdateWidget(ChatColumn oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!identical(oldWidget.workspace, widget.workspace)) {
      _listenDictation(widget.workspace);
    }
    final messages = widget.workspace.messages;
    final tail = messages.isEmpty ? '' : messages.last.content;
    final dictated = widget.workspace.dictatedText;
    if (dictated.isNotEmpty && !widget.workspace.dictating) {
      if (_input.text.trim() != dictated && !_input.text.contains(dictated)) {
        final next = _input.text.trim().isEmpty
            ? dictated
            : '${_input.text.trim()} $dictated';
        _input.value = TextEditingValue(
          text: next,
          selection: TextSelection.collapsed(offset: next.length),
        );
      }
      widget.workspace.consumeDictation();
    }
    if (tail != _tail ||
        oldWidget.workspace.status != widget.workspace.status) {
      _tail = tail;
      _stickToBottom();
    }
  }

  void _stickToBottom() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!_scroll.hasClients) return;
      _scroll.animateTo(
        _scroll.position.maxScrollExtent,
        duration: const Duration(milliseconds: 180),
        curve: Curves.easeOut,
      );
    });
  }

  void _listenDictation(WorkspaceController workspace) {
    _dictationSub?.cancel();
    _dictationSub = workspace.dictationEvents.listen(_onDictationEvent);
  }

  void _onDictationEvent(DictationEvent event) {
    dictationLog(
      'ui event $event interrupted=$_userInterruptedDictation mounted=$mounted',
    );
    if (!mounted) return;
    if (_userInterruptedDictation) return;
    if (event is DictationPartial) {
      _dictation.onPartial(event.text);
      _applyDictation();
    } else if (event is DictationFinal) {
      _dictation.onFinal(event.text);
      _applyDictation();
    } else if (event is DictationFailure) {
      unawaited(_cues.playError());
      _dictation.finish();
      _applyDictation();
    } else if (event is DictationEnded) {
      _dictation.finish();
      _applyDictation();
    }
  }

  void _applyDictation() {
    _applyingDictation = true;
    _input.value = _dictation.value;
    _applyingDictation = false;
  }

  void _onInputChanged() {
    if (_applyingDictation || !widget.workspace.dictating) return;
    // Focus and cursor moves notify the controller without changing text.
    // Gboard only stops dictation on a real edit, not on setComposingText.
    if (_input.text == _dictation.text) return;
    dictationLog(
      'ui interrupt input="${_input.text}" dictation="${_dictation.text}"',
    );
    _userInterruptedDictation = true;
    unawaited(widget.workspace.cancelDictation());
  }

  Future<void> _toggleDictate() async {
    if (widget.workspace.dictating) {
      await widget.workspace.stopDictation();
      return;
    }
    _userInterruptedDictation = false;
    _dictation.begin(_input.value);
    if (!_focus.hasFocus) _focus.requestFocus();
    unawaited(_cues.playStart());
    await widget.workspace.startDictation();
  }

  Future<void> _submit(String text) async {
    if (widget.workspace.dictating) {
      await widget.workspace.stopDictation();
      if (!mounted) return;
    }
    final value = _input.text.trim();
    if (value.isEmpty && widget.workspace.attachments.isEmpty) return;
    _input.clear();
    widget.workspace.send(value, busySendMode: widget.chat.busySendMode);
  }

  Future<void> _attach() async {
    final result = await FilePicker.platform.pickFiles(
      type: FileType.custom,
      allowedExtensions: const [
        'txt',
        'md',
        'csv',
        'json',
        'pdf',
        'log',
        'xml',
        'html',
        'htm',
        'jpg',
        'jpeg',
        'png',
        'webp',
        'gif',
        'bmp',
        'docx',
        'xlsx',
        'xlsm',
      ],
      withData: true,
    );
    if (result == null || result.files.isEmpty) return;
    final file = result.files.first;
    final bytes = file.bytes;
    if (bytes == null || bytes.isEmpty) {
      widget.workspace.reportAttachmentError('EMPTY_FILE');
      return;
    }
    await widget.workspace.attachFile(filename: file.name, bytes: bytes);
  }

  Future<void> _capture() async {
    if (!chatCameraSupported || widget.workspace.uploadingAttachment) return;
    final remaining =
        chatCameraMaxAttachments - await widget.workspace.userAttachmentCount();
    if (!mounted) return;
    if (remaining <= 0) {
      widget.workspace.reportAttachmentError('TOO_MANY_ATTACHMENTS');
      return;
    }
    await Navigator.of(context).push<void>(
      MaterialPageRoute(
        fullscreenDialog: true,
        builder: (_) => ChatCameraCaptureScreen(
          remainingSlots: remaining,
          onConfirmPhoto: (bytes, filename) {
            return widget.workspace.attachFile(
              filename: filename,
              bytes: bytes,
            );
          },
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final workspace = widget.workspace;
    final scheme = Theme.of(context).colorScheme;
    final heading = workspace.heading();

    return ColoredBox(
      color: scheme.surface,
      child: SafeArea(
        child: Column(
          children: [
            if (widget.showMenu || heading.isNotEmpty || workspace.onBasePlan)
              _TopBar(
                showMenu: widget.showMenu,
                title: heading,
                onMenu: widget.onMenu,
                showUpgrade: workspace.onBasePlan,
                onUpgrade: () => openPackageOffer(context, workspace),
                onSkills: workspace.hasBusiness
                    ? () => showSkillsSheet(context, workspace)
                    : null,
                onMemory: workspace.hasBusiness
                    ? () => showMemorySheet(context, workspace)
                    : null,
              ),
            if (!workspace.todos.isEmpty)
              _TodoStrip(todos: workspace.todos, l10n: l10n),
            if (workspace.activatedSkills.isNotEmpty)
              _SkillChips(skills: workspace.activatedSkills),
            Expanded(child: _body(l10n, workspace)),
            if (workspace.pendingQuestion != null &&
                !workspace.pendingQuestion!.isEmpty)
              _QuestionBar(workspace: workspace, l10n: l10n),
            if (workspace.needsApproval)
              _ApprovalBar(workspace: workspace, l10n: l10n),
            if (workspace.hasBusiness && _notice(l10n, workspace) != null)
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 0, 12, 8),
                child: Row(
                  children: [
                    Expanded(
                      child: Text(
                        _notice(l10n, workspace)!,
                        textAlign: TextAlign.center,
                        style: ionText(
                          size: 13,
                          height: 1.6,
                          color: scheme.error,
                        ),
                      ),
                    ),
                    IconButton(
                      tooltip: l10n.dismissError,
                      onPressed: workspace.dismissError,
                      icon: Icon(
                        Icons.close_rounded,
                        size: 18,
                        color: scheme.error,
                      ),
                    ),
                  ],
                ),
              ),
            if (workspace.hasBusiness &&
                workspace.packageActive &&
                workspace.messages.isNotEmpty &&
                workspace.quotaBlocked &&
                workspace.voice == null)
              QuotaBanner(workspace: workspace),
            if (workspace.hasBusiness &&
                workspace.packageActive &&
                workspace.messages.isNotEmpty &&
                workspace.voice == null &&
                !workspace.quotaBlocked)
              UpgradeBanner(workspace: workspace),
            if (workspace.hasBusiness &&
                workspace.packageActive &&
                workspace.messages.isNotEmpty &&
                workspace.voice == null &&
                !workspace.quotaBlocked)
              _Composer(
                workspace: workspace,
                controller: _input,
                focusNode: _focus,
                chat: widget.chat,
                sending: workspace.sending,
                onSubmit: _submit,
                onStop: workspace.stop,
                onDictate: _toggleDictate,
                onLive: () => workspace.showVoice(VoiceMode.live),
                onAttach: _attach,
                onCapture: chatCameraSupported ? _capture : null,
              ),
          ],
        ),
      ),
    );
  }

  Widget _body(AppLocalizations l10n, WorkspaceController workspace) {
    if (workspace.loading && workspace.businesses.isEmpty) {
      return const Center(child: CircularProgressIndicator(strokeWidth: 2));
    }
    if (workspace.hasBusiness &&
        workspace.packageResolved &&
        !workspace.packageActive) {
      return PackageOffer(workspace: workspace);
    }
    if (workspace.hasBusiness &&
        !workspace.packageResolved &&
        !workspace.loading) {
      return const Center(child: CircularProgressIndicator(strokeWidth: 2));
    }
    if (!workspace.hasBusiness) {
      final failed =
          workspace.errorCode != null && workspace.errorCode != 'CHAT_NOTICE';
      return _EmptyMessage(
        title: failed ? l10n.errorGeneric : l10n.noBusinessTitle,
        body: failed
            ? (_notice(l10n, workspace) ?? l10n.errorGeneric)
            : l10n.noBusinessBody,
        actionLabel: failed ? l10n.retryLabel : l10n.createBusinessTitle,
        onAction: failed
            ? workspace.load
            : () => showCreateBusinessDialog(context, workspace),
      );
    }
    if (workspace.voice == VoiceMode.live) {
      return _VoiceStage(workspace: workspace);
    }
    if (workspace.loadingMessages) {
      return const Center(child: CircularProgressIndicator(strokeWidth: 2));
    }
    if (workspace.messages.isEmpty) {
      return _Home(
        l10n: l10n,
        workspace: workspace,
        input: _input,
        focusNode: _focus,
        chat: widget.chat,
        onSubmit: _submit,
        onAttach: _attach,
        onCapture: chatCameraSupported ? _capture : null,
        onDictate: _toggleDictate,
      );
    }
    return ListView.builder(
      controller: _scroll,
      keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 20),
      itemCount: workspace.messages.length + (workspace.sending ? 1 : 0),
      itemBuilder: (context, index) {
        if (index >= workspace.messages.length) {
          return _StatusLine(label: _statusText(l10n, workspace.status));
        }
        return _Bubble(
          message: workspace.messages[index],
          files: workspace.generatedFilesFor(workspace.messages[index]),
          onDownload: workspace.downloadGeneratedFile,
          onCancelSubagent: workspace.sending ? workspace.stop : null,
        );
      },
    );
  }
}

class _TopBar extends StatelessWidget {
  const _TopBar({
    required this.showMenu,
    required this.title,
    required this.onMenu,
    this.showUpgrade = false,
    this.onUpgrade,
    this.onSkills,
    this.onMemory,
  });

  final bool showMenu;
  final String title;
  final VoidCallback onMenu;
  final bool showUpgrade;
  final VoidCallback? onUpgrade;
  final VoidCallback? onSkills;
  final VoidCallback? onMemory;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final l10n = AppLocalizations.of(context);
    return SizedBox(
      height: 56,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 8),
        child: Row(
          children: [
            if (showMenu)
              IconButton(
                key: const Key('open-sidebar'),
                tooltip: l10n.openMenu,
                onPressed: onMenu,
                icon: Icon(Icons.menu_rounded, color: scheme.onSurface),
              )
            else
              const SizedBox(width: 8),
            Expanded(
              child: Text(
                title,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                textAlign: TextAlign.center,
                style: ionText(size: 15, weight: FontWeight.w600),
              ),
            ),
            if (onSkills != null)
              IconButton(
                key: const Key('open-skills'),
                tooltip: l10n.skillsTitle,
                onPressed: onSkills,
                icon: Icon(
                  Icons.auto_awesome_outlined,
                  color: scheme.onSurface,
                ),
              ),
            if (onMemory != null)
              IconButton(
                key: const Key('open-memory'),
                tooltip: l10n.memoryTitle,
                onPressed: onMemory,
                icon: Icon(Icons.psychology_outlined, color: scheme.onSurface),
              ),
            if (showUpgrade)
              TextButton(
                key: const Key('upgrade-topbar'),
                onPressed: onUpgrade,
                child: Text(l10n.upgradeNow),
              )
            else if (onSkills == null && onMemory == null)
              const SizedBox(width: 48),
          ],
        ),
      ),
    );
  }
}

class _Home extends StatelessWidget {
  const _Home({
    required this.l10n,
    required this.workspace,
    required this.input,
    required this.focusNode,
    required this.chat,
    required this.onSubmit,
    required this.onAttach,
    required this.onDictate,
    this.onCapture,
  });

  final AppLocalizations l10n;
  final WorkspaceController workspace;
  final TextEditingController input;
  final FocusNode focusNode;
  final ChatPreferences chat;
  final ValueChanged<String> onSubmit;
  final VoidCallback onAttach;
  final VoidCallback onDictate;
  final VoidCallback? onCapture;

  @override
  Widget build(BuildContext context) {
    final suggestions = workspace.suggestions.isEmpty
        ? [
            IonSuggestion(
              label: l10n.suggestToday,
              prompt: l10n.suggestTodayPrompt,
            ),
            IonSuggestion(
              label: l10n.suggestBalances,
              prompt: l10n.suggestBalancesPrompt,
            ),
            IonSuggestion(
              label: l10n.suggestNext,
              prompt: l10n.suggestNextPrompt,
            ),
          ]
        : workspace.suggestions;
    return LayoutBuilder(
      builder: (context, constraints) {
        return SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 24),
          child: ConstrainedBox(
            constraints: BoxConstraints(minHeight: constraints.maxHeight - 36),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Text(
                  l10n.startTitle,
                  textAlign: TextAlign.center,
                  style: ionText(
                    size: 28,
                    weight: FontWeight.w600,
                    height: 1.45,
                  ),
                ),
                const SizedBox(height: 28),
                if (!workspace.quotaBlocked)
                  for (final suggestion in suggestions)
                    _SuggestionRow(
                      suggestion: suggestion,
                      onTap: () => workspace.send(suggestion.prompt),
                    ),
                const SizedBox(height: 20),
                if (workspace.quotaBlocked)
                  QuotaBanner(workspace: workspace)
                else
                  UpgradeBanner(workspace: workspace),
                if (!workspace.quotaBlocked)
                  _Composer(
                    workspace: workspace,
                    controller: input,
                    focusNode: focusNode,
                    chat: chat,
                    sending: workspace.sending,
                    onSubmit: onSubmit,
                    onStop: workspace.stop,
                    onDictate: onDictate,
                    onLive: () => workspace.showVoice(VoiceMode.live),
                    onAttach: onAttach,
                    onCapture: onCapture,
                  ),
              ],
            ),
          ),
        );
      },
    );
  }
}

class _EmptyMessage extends StatelessWidget {
  const _EmptyMessage({
    required this.title,
    required this.body,
    this.actionLabel,
    this.onAction,
  });

  final String title;
  final String body;
  final String? actionLabel;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 440),
        child: Padding(
          padding: const EdgeInsets.all(28),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                title,
                textAlign: TextAlign.center,
                style: ionText(size: 26, weight: FontWeight.w600, height: 1.45),
              ),
              const SizedBox(height: 12),
              Text(
                body,
                textAlign: TextAlign.center,
                style: ionText(size: 15, color: scheme.onSurfaceVariant),
              ),
              if (actionLabel != null) ...[
                const SizedBox(height: 16),
                TextButton(onPressed: onAction, child: Text(actionLabel!)),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class _SuggestionRow extends StatelessWidget {
  const _SuggestionRow({required this.suggestion, required this.onTap});

  final IonSuggestion suggestion;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.only(bottom: 4),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(14),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 10),
          child: Row(
            children: [
              Icon(
                _suggestionIcon(suggestion.icon),
                size: 20,
                color: scheme.onSurfaceVariant,
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Text(
                  suggestion.label,
                  style: ionText(size: 16, color: scheme.onSurfaceVariant),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _Bubble extends StatelessWidget {
  const _Bubble({
    required this.message,
    required this.files,
    required this.onDownload,
    this.onCancelSubagent,
  });

  final IonMessage message;
  final List<IonAttachment> files;
  final Future<void> Function(IonAttachment file) onDownload;
  final VoidCallback? onCancelSubagent;

  @override
  Widget build(BuildContext context) {
    final dark = Theme.of(context).brightness == Brightness.dark;
    final l10n = AppLocalizations.of(context);
    final body = message.fromUser
        ? SelectionArea(
            child: Text(
              message.content,
              textAlign: TextAlign.justify,
              style: ionText(size: 16, height: 1.75),
            ),
          )
        : RichMessageView(text: message.content);
    return Padding(
      padding: const EdgeInsets.only(bottom: 14),
      child: SizedBox(
        width: double.infinity,
        child: DecoratedBox(
          decoration: message.fromUser
              ? BoxDecoration(
                  color: dark
                      ? const Color(0xFF243044)
                      : const Color(0xFFE7F0FE),
                  borderRadius: BorderRadius.circular(18),
                )
              : const BoxDecoration(),
          child: Padding(
            padding: EdgeInsets.symmetric(
              horizontal: message.fromUser ? 16 : 4,
              vertical: message.fromUser ? 12 : 4,
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                body,
                if (message.subagents.isNotEmpty) ...[
                  const SizedBox(height: 8),
                  for (final card in message.subagents)
                    _SubagentCard(
                      card: card,
                      onCancel: card.isActive ? onCancelSubagent : null,
                    ),
                ],
                if (message.queued)
                  Padding(
                    padding: const EdgeInsets.only(top: 6),
                    child: Text(
                      l10n.queuedLabel,
                      style: ionText(
                        size: 12,
                        color: Theme.of(context).colorScheme.onSurfaceVariant,
                      ),
                    ),
                  ),
                if (files.isNotEmpty) ...[
                  const SizedBox(height: 8),
                  for (final file in files)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 6),
                      child: OutlinedButton.icon(
                        onPressed: () => onDownload(file),
                        icon: const Icon(Icons.download_outlined, size: 18),
                        label: Text('${l10n.downloadFile}: ${file.filename}'),
                      ),
                    ),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _SubagentCard extends StatelessWidget {
  const _SubagentCard({required this.card, this.onCancel});

  final IonSubagentCard card;
  final VoidCallback? onCancel;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final scheme = Theme.of(context).colorScheme;
    final status = card.isError
        ? l10n.subagentError
        : card.isActive
        ? l10n.subagentActive
        : l10n.subagentDone;
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: DecoratedBox(
        decoration: BoxDecoration(
          color: scheme.surfaceContainerHighest.withValues(alpha: 0.7),
          borderRadius: BorderRadius.circular(14),
        ),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(12, 10, 8, 10),
          child: Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      l10n.subagentLabel,
                      style: ionText(size: 12, color: scheme.onSurfaceVariant),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      card.goal.isEmpty ? l10n.subagentLabel : card.goal,
                      style: ionText(size: 14, weight: FontWeight.w600),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      status,
                      style: ionText(size: 12, color: scheme.onSurfaceVariant),
                    ),
                  ],
                ),
              ),
              if (onCancel != null)
                IconButton(
                  key: Key('subagent-cancel-${card.id}'),
                  tooltip: l10n.stopLabel,
                  onPressed: onCancel,
                  icon: Icon(Icons.stop_circle_outlined, color: scheme.error),
                ),
            ],
          ),
        ),
      ),
    );
  }
}

class _StatusLine extends StatelessWidget {
  const _StatusLine({required this.label});

  final String label;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.fromLTRB(4, 4, 4, 12),
      child: Row(
        children: [
          SizedBox(
            width: 14,
            height: 14,
            child: CircularProgressIndicator(
              strokeWidth: 2,
              color: scheme.onSurfaceVariant,
            ),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              label,
              style: ionText(size: 14, color: scheme.onSurfaceVariant),
            ),
          ),
        ],
      ),
    );
  }
}

class _TodoStrip extends StatelessWidget {
  const _TodoStrip({required this.todos, required this.l10n});

  final IonTodoSnapshot todos;
  final AppLocalizations l10n;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final title = todos.planTitle.isEmpty ? l10n.todosTitle : todos.planTitle;
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
      child: DecoratedBox(
        decoration: BoxDecoration(
          color: scheme.surfaceContainerHighest,
          borderRadius: BorderRadius.circular(16),
        ),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(14, 10, 14, 10),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                '$title  ${todos.completed}/${todos.total}',
                key: const Key('todo-strip'),
                style: ionText(size: 13, weight: FontWeight.w600),
              ),
              const SizedBox(height: 6),
              for (final item in todos.items.take(6))
                Padding(
                  padding: const EdgeInsets.only(bottom: 4),
                  child: Text(
                    '${item.done
                        ? '✓'
                        : item.status == 'in_progress'
                        ? '◉'
                        : '○'}  ${item.title}',
                    style: ionText(size: 13, color: scheme.onSurfaceVariant),
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }
}

class _SkillChips extends StatelessWidget {
  const _SkillChips({required this.skills});

  final List<String> skills;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
      child: Wrap(
        spacing: 6,
        runSpacing: 6,
        children: [
          for (final skill in skills)
            Chip(
              key: Key('activated-skill-$skill'),
              label: Text(skill, style: ionText(size: 12)),
              visualDensity: VisualDensity.compact,
            ),
        ],
      ),
    );
  }
}

class _QuestionBar extends StatelessWidget {
  const _QuestionBar({required this.workspace, required this.l10n});

  final WorkspaceController workspace;
  final AppLocalizations l10n;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final question = workspace.pendingQuestion!;
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
      child: DecoratedBox(
        decoration: BoxDecoration(
          color: scheme.surfaceContainerHighest,
          borderRadius: BorderRadius.circular(16),
        ),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(14, 12, 14, 12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                question.title.isEmpty ? l10n.questionTitle : question.title,
                key: const Key('question-bar'),
                style: ionText(size: 14, weight: FontWeight.w600),
              ),
              for (final item in question.questions) ...[
                const SizedBox(height: 8),
                Text(item.prompt, style: ionText(size: 13)),
                if (item.options.isNotEmpty) ...[
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      for (final option in item.options)
                        ActionChip(
                          key: Key('question-option-${option.id}'),
                          label: Text(option.label),
                          onPressed: workspace.sending
                              ? null
                              : () => workspace.send(option.label),
                        ),
                    ],
                  ),
                ],
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class _ApprovalBar extends StatelessWidget {
  const _ApprovalBar({required this.workspace, required this.l10n});

  final WorkspaceController workspace;
  final AppLocalizations l10n;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
      child: DecoratedBox(
        decoration: BoxDecoration(
          color: scheme.surfaceContainerHighest,
          borderRadius: BorderRadius.circular(16),
        ),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 12, 12),
          child: Row(
            children: [
              Expanded(
                child: Text(l10n.approvalTitle, style: ionText(size: 14)),
              ),
              const SizedBox(width: 8),
              FilledButton(
                onPressed: workspace.sending
                    ? null
                    : () => workspace.send(
                        l10n.approvalConfirm,
                        approveWrites: true,
                      ),
                child: Text(l10n.approvalConfirm),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _Composer extends StatelessWidget {
  const _Composer({
    required this.workspace,
    required this.controller,
    required this.focusNode,
    required this.chat,
    required this.sending,
    required this.onSubmit,
    required this.onStop,
    required this.onDictate,
    required this.onLive,
    required this.onAttach,
    this.onCapture,
  });

  final WorkspaceController workspace;
  final TextEditingController controller;
  final FocusNode focusNode;
  final ChatPreferences chat;
  final bool sending;
  final ValueChanged<String> onSubmit;
  final VoidCallback onStop;
  final VoidCallback onDictate;
  final VoidCallback onLive;
  final VoidCallback onAttach;
  final VoidCallback? onCapture;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final scheme = Theme.of(context).colorScheme;
    return ListenableBuilder(
      listenable: Listenable.merge([controller, chat, workspace]),
      builder: (context, _) {
        final hasText = controller.text.trim().isNotEmpty;
        final canSend = hasText || workspace.attachments.isNotEmpty;
        final dictating = workspace.dictating;
        return Padding(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
          child: DecoratedBox(
            decoration: BoxDecoration(
              color: ionRaised(scheme),
              borderRadius: BorderRadius.circular(26),
              border: Border.all(color: scheme.outline),
            ),
            child: Padding(
              padding: const EdgeInsets.fromLTRB(12, 4, 8, 6),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  if (workspace.businesses.isNotEmpty)
                    Padding(
                      padding: const EdgeInsetsDirectional.only(
                        start: 4,
                        top: 2,
                      ),
                      child: ChatContextBar(workspace: workspace),
                    ),
                  if (workspace.uploadingAttachment ||
                      workspace.attachments.isNotEmpty)
                    _AttachmentStrip(workspace: workspace),
                  if (dictating)
                    Padding(
                      padding: const EdgeInsets.fromLTRB(8, 4, 8, 2),
                      child: Text(
                        workspace.dictationPhase == 'connecting'
                            ? l10n.voiceDictateConnecting
                            : l10n.voiceSpeakNow,
                        style: ionText(size: 13, color: scheme.primary),
                      ),
                    ),
                  TextField(
                    key: const Key('chat-input'),
                    controller: controller,
                    focusNode: focusNode,
                    minLines: 1,
                    maxLines: 6,
                    textInputAction: chat.enterToSend
                        ? TextInputAction.send
                        : TextInputAction.newline,
                    style: ionText(size: 16),
                    enabled: !workspace.quotaBlocked,
                    onSubmitted: chat.enterToSend && !workspace.quotaBlocked
                        ? onSubmit
                        : null,
                    decoration: ionBareField(
                      hint: workspace.pendingQuestion == null
                          ? l10n.composerHint
                          : l10n.questionAnswerHint,
                      hintStyle: ionText(
                        size: 16,
                        color: scheme.onSurfaceVariant,
                      ),
                    ),
                  ),
                  Row(
                    children: [
                      _RoundButton(
                        key: const Key('chat-attach'),
                        tooltip: l10n.attachFile,
                        icon: Icons.attach_file_rounded,
                        onTap: onAttach,
                      ),
                      if (onCapture != null)
                        _RoundButton(
                          key: const Key('chat-camera'),
                          tooltip: l10n.takePhoto,
                          icon: Icons.photo_camera_outlined,
                          onTap: onCapture!,
                        ),
                      if (sending)
                        _RoundButton(
                          key: const Key('chat-stop'),
                          tooltip: l10n.stopLabel,
                          icon: Icons.stop_rounded,
                          filled: true,
                          onTap: onStop,
                        ),
                      if (dictating)
                        _DictationButton(
                          tooltip: l10n.voiceStopDictate,
                          level: workspace.dictationLevel,
                          onTap: onDictate,
                        ),
                      if (!dictating && !sending)
                        _RoundButton(
                          key: const Key('voice-dictate'),
                          tooltip: l10n.voiceDictate,
                          icon: Icons.mic_none_rounded,
                          onTap: onDictate,
                        ),
                      const Spacer(),
                      if (canSend && !sending)
                        _RoundButton(
                          key: const Key('chat-send'),
                          tooltip: l10n.sendLabel,
                          icon: Icons.arrow_upward_rounded,
                          filled: true,
                          onTap: () => onSubmit(controller.text),
                        )
                      else if (!dictating && !sending)
                        _RoundButton(
                          key: const Key('voice-live'),
                          tooltip: l10n.voiceLive,
                          icon: Icons.graphic_eq_rounded,
                          filled: true,
                          onTap: onLive,
                        ),
                    ],
                  ),
                ],
              ),
            ),
          ),
        );
      },
    );
  }
}

class _AttachmentStrip extends StatelessWidget {
  const _AttachmentStrip({required this.workspace});

  final WorkspaceController workspace;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.fromLTRB(4, 6, 4, 4),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (workspace.uploadingAttachment) ...[
            Text(
              l10n.uploadingFile(workspace.uploadName),
              style: ionText(size: 12, color: scheme.onSurfaceVariant),
            ),
            const SizedBox(height: 6),
            LinearProgressIndicator(
              value: workspace.uploadProgress > 0
                  ? workspace.uploadProgress
                  : null,
            ),
            if (workspace.attachments.isNotEmpty) const SizedBox(height: 8),
          ],
          if (workspace.attachments.isNotEmpty)
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(
                children: [
                  for (final item in workspace.attachments)
                    Padding(
                      padding: const EdgeInsetsDirectional.only(end: 6),
                      child: InputChip(
                        avatar:
                            item.isImage &&
                                item.previewBytes != null &&
                                item.previewBytes!.isNotEmpty
                            ? ClipRRect(
                                borderRadius: BorderRadius.circular(6),
                                child: Image.memory(
                                  Uint8List.fromList(item.previewBytes!),
                                  width: 28,
                                  height: 28,
                                  fit: BoxFit.cover,
                                ),
                              )
                            : const Icon(
                                Icons.insert_drive_file_outlined,
                                size: 18,
                              ),
                        label: Text(item.filename, style: ionText(size: 12)),
                        onDeleted: () => workspace.removeAttachment(item),
                        deleteButtonTooltipMessage: l10n.removeAttachment,
                      ),
                    ),
                ],
              ),
            ),
        ],
      ),
    );
  }
}

class _RoundButton extends StatelessWidget {
  const _RoundButton({
    required this.tooltip,
    required this.icon,
    required this.onTap,
    this.filled = false,
    super.key,
  });

  final String tooltip;
  final IconData icon;
  final VoidCallback onTap;
  final bool filled;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final background = filled ? scheme.primary : const Color(0x00000000);
    final foreground = filled ? scheme.onPrimary : scheme.onSurfaceVariant;
    return Padding(
      padding: const EdgeInsets.only(bottom: 4, left: 2, right: 2),
      child: Tooltip(
        message: tooltip,
        child: Material(
          color: background,
          shape: const CircleBorder(),
          child: InkWell(
            customBorder: const CircleBorder(),
            onTap: onTap,
            child: SizedBox(
              width: 40,
              height: 40,
              child: Icon(icon, size: 20, color: foreground),
            ),
          ),
        ),
      ),
    );
  }
}

class _DictationButton extends StatelessWidget {
  const _DictationButton({
    required this.tooltip,
    required this.level,
    required this.onTap,
  });

  final String tooltip;
  final ValueNotifier<double> level;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.only(bottom: 4, left: 2, right: 2),
      child: Tooltip(
        message: tooltip,
        child: Material(
          color: scheme.primary,
          shape: const CircleBorder(),
          child: InkWell(
            key: const Key('voice-dictate'),
            customBorder: const CircleBorder(),
            onTap: onTap,
            child: SizedBox(
              width: 40,
              height: 40,
              child: ValueListenableBuilder<double>(
                valueListenable: level,
                builder: (context, value, _) {
                  return _DictationMeter(level: value, color: scheme.onPrimary);
                },
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _DictationMeter extends StatefulWidget {
  const _DictationMeter({required this.level, required this.color});

  final double level;
  final Color color;

  @override
  State<_DictationMeter> createState() => _DictationMeterState();
}

class _DictationMeterState extends State<_DictationMeter>
    with SingleTickerProviderStateMixin {
  static const _bars = 5;
  late final AnimationController _tick;
  final _history = <double>[0.12, 0.12, 0.12, 0.12, 0.12];
  final _shown = <double>[0.12, 0.12, 0.12, 0.12, 0.12];

  @override
  void initState() {
    super.initState();
    _tick = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 320),
    )..repeat();
    _tick.addListener(_advance);
  }

  @override
  void didUpdateWidget(covariant _DictationMeter oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.level != oldWidget.level) {
      _history.removeAt(0);
      _history.add(widget.level.clamp(0.0, 1.0));
    }
  }

  void _advance() {
    final phase = _tick.value * math.pi * 2;
    var changed = false;
    for (var i = 0; i < _bars; i++) {
      final wobble = 0.08 * math.sin(phase + i * 0.9);
      final target = (0.16 + _history[i] * 0.84 + wobble * (0.35 + _history[i]))
          .clamp(0.12, 1.0);
      final next = _shown[i] + (target - _shown[i]) * 0.38;
      if ((next - _shown[i]).abs() > 0.004) changed = true;
      _shown[i] = next;
    }
    if (changed && mounted) setState(() {});
  }

  @override
  void dispose() {
    _tick
      ..removeListener(_advance)
      ..dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        for (var i = 0; i < _bars; i++)
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 1.1),
            child: SizedBox(
              width: 3,
              height: 24,
              child: Align(
                alignment: Alignment.center,
                child: DecoratedBox(
                  decoration: BoxDecoration(
                    color: widget.color,
                    borderRadius: BorderRadius.circular(2),
                  ),
                  child: SizedBox(width: 3, height: 5 + 18 * _shown[i]),
                ),
              ),
            ),
          ),
      ],
    );
  }
}

class _VoiceStage extends StatelessWidget {
  const _VoiceStage({required this.workspace});

  final WorkspaceController workspace;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final scheme = Theme.of(context).colorScheme;
    final status = _voiceStatus(l10n, workspace);
    return Center(
      child: SingleChildScrollView(
        padding: const EdgeInsets.all(28),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              l10n.voiceLive,
              style: ionText(size: 22, weight: FontWeight.w600, height: 1.45),
            ),
            const SizedBox(height: 28),
            _IonVoiceWave(
              active: workspace.voiceStatus == 'listening' ||
                  workspace.voiceStatus == 'speaking',
            ),
            const SizedBox(height: 16),
            Wrap(
              alignment: WrapAlignment.center,
              spacing: 8,
              runSpacing: 8,
              children: [
                _VoiceChoiceChip(
                  label: _ionVoiceLabel(workspace.voiceId),
                  items: const [
                    ('helios', 'Helios'),
                    ('ara', 'Ara'),
                    ('eve', 'Eve'),
                    ('leo', 'Leo'),
                    ('rex', 'Rex'),
                    ('sal', 'Sal'),
                  ],
                  selected: workspace.voiceId,
                  onSelected: (value) =>
                      workspace.updateLiveVoice(voiceId: value),
                ),
                _VoiceChoiceChip(
                  label: '${workspace.voiceSpeed}x',
                  items: const [
                    ('0.8', '0.8x'),
                    ('1.0', '1.0x'),
                    ('1.2', '1.2x'),
                    ('1.5', '1.5x'),
                  ],
                  selected: workspace.voiceSpeed.toString(),
                  onSelected: (value) => workspace.updateLiveVoice(
                    speed: double.tryParse(value),
                  ),
                ),
                _VoiceChoiceChip(
                  label: _ionLanguageLabel(workspace.voiceLanguage),
                  items: const [
                    ('fa', 'فارسی'),
                    ('auto', 'تشخیص خودکار'),
                    ('en', 'English'),
                  ],
                  selected: workspace.voiceLanguage,
                  onSelected: (value) =>
                      workspace.updateLiveVoice(language: value),
                ),
              ],
            ),
            const SizedBox(height: 18),
            Text(
              _voiceLine(l10n, workspace, status),
              textAlign: TextAlign.center,
              style: ionText(
                size: 15,
                height: 1.6,
                color: _voiceFailed(workspace) ? scheme.error : null,
              ),
            ),
            if (workspace.voiceTranscript.isNotEmpty) ...[
              const SizedBox(height: 16),
              ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 420),
                child: Text(
                  workspace.voiceTranscript,
                  textAlign: TextAlign.center,
                  style: ionText(size: 16, height: 1.7),
                ),
              ),
            ],
            if (workspace.voiceReply.isNotEmpty) ...[
              const SizedBox(height: 12),
              ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 420),
                child: Text(
                  workspace.voiceReply,
                  textAlign: TextAlign.center,
                  style: ionText(
                    size: 16,
                    height: 1.7,
                    color: scheme.onSurfaceVariant,
                  ),
                ),
              ),
            ],
            const SizedBox(height: 18),
            FilledButton.tonalIcon(
              onPressed: workspace.hideVoice,
              icon: const Icon(Icons.call_end_rounded),
              label: Text(l10n.voiceClose),
            ),
          ],
        ),
      ),
    );
  }
}

bool _voiceFailed(WorkspaceController workspace) {
  final error = workspace.voiceError?.trim() ?? '';
  return error.isNotEmpty;
}

String _voiceLine(
  AppLocalizations l10n,
  WorkspaceController workspace,
  String status,
) {
  final error = workspace.voiceError?.trim() ?? '';
  if (error == 'MIC_DENIED') return l10n.voiceMicDenied;
  if (error == 'MIC_OPEN_FAILED') return l10n.voiceUnavailable;
  if (error == 'DICTATION_RETRY') return l10n.voiceDictateRetry;
  if (error.isNotEmpty) return error;
  return status;
}

String _voiceStatus(AppLocalizations l10n, WorkspaceController workspace) {
  switch (workspace.voiceStatus) {
    case 'connecting':
      return l10n.voiceDictateConnecting;
    case 'listening':
      return l10n.voiceListening;
    case 'thinking':
    case 'processing':
    case 'tool_running':
    case 'planning_tools':
      return l10n.voiceThinking;
    case 'speaking':
      return l10n.voiceSpeaking;
    case 'transcribing':
      return l10n.voiceTranscribing;
    case 'failed':
      return '';
    default:
      return l10n.voiceConnecting;
  }
}

String? _notice(AppLocalizations l10n, WorkspaceController workspace) {
  if (workspace.voice == null) {
    final voiceError = workspace.voiceError?.trim() ?? '';
    if (voiceError == 'MIC_DENIED') return l10n.voiceMicDenied;
    if (voiceError == 'MIC_OPEN_FAILED') return l10n.voiceUnavailable;
    if (voiceError == 'DICTATION_RETRY') return l10n.voiceDictateRetry;
    if (voiceError.isNotEmpty) return voiceError;
  }
  final code = workspace.errorCode;
  if (code == null || code.isEmpty) return null;
  if (code == 'QUOTA_EXCEEDED' || code == 'CREDIT') return null;
  if (code == 'NETWORK') return l10n.errorNetwork;
  if (code == 'EMPTY_FILE') return l10n.emptyFile;
  if (code == 'TOO_MANY_ATTACHMENTS') {
    final message = workspace.errorMessage?.trim() ?? '';
    if (message.isNotEmpty && message != code) return message;
    return l10n.cameraTooManyAttachments;
  }
  if (code == 'UNSUPPORTED_FILE_TYPE' || code == 'FILE_TOO_LARGE') {
    final message = workspace.errorMessage?.trim() ?? '';
    if (message.isNotEmpty && message != code) return message;
    return l10n.attachmentFailed;
  }
  if (code == 'MODEL_NOT_ALLOWED') {
    final message = workspace.errorMessage?.trim() ?? '';
    if (message.isNotEmpty && message != code) return message;
    return l10n.modelNotAllowed;
  }
  final message = workspace.errorMessage?.trim() ?? '';
  if (message.isNotEmpty && message != code) return message;
  return l10n.errorGeneric;
}

String _statusText(AppLocalizations l10n, String? raw) {
  final value = raw?.trim() ?? '';
  if (value.isEmpty) return l10n.workingLabel;
  if (value == 'reconnecting') return l10n.reconnectingLabel;
  if (RegExp(r'[\u0600-\u06FF]').hasMatch(value) || value.contains(' ')) {
    return value;
  }
  return l10n.workingLabel;
}

IconData _suggestionIcon(String name) {
  switch (name) {
    case 'dashboard':
      return Icons.dashboard_outlined;
    case 'receipt':
      return Icons.receipt_long_outlined;
    case 'menu_book':
      return Icons.menu_book_outlined;
    case 'trending_up':
      return Icons.trending_up_rounded;
    default:
      return Icons.chat_bubble_outline_rounded;
  }
}

String _ionVoiceLabel(String id) {
  if (id.isEmpty) return 'Helios';
  return id[0].toUpperCase() + id.substring(1);
}

String _ionLanguageLabel(String code) {
  switch (code) {
    case 'en':
      return 'English';
    case 'auto':
      return 'تشخیص خودکار';
    default:
      return 'فارسی';
  }
}

class _VoiceChoiceChip extends StatelessWidget {
  const _VoiceChoiceChip({
    required this.label,
    required this.items,
    required this.selected,
    required this.onSelected,
  });

  final String label;
  final List<(String, String)> items;
  final String selected;
  final ValueChanged<String> onSelected;

  @override
  Widget build(BuildContext context) {
    return PopupMenuButton<String>(
      onSelected: onSelected,
      itemBuilder: (context) => [
        for (final item in items)
          PopupMenuItem(
            value: item.$1,
            child: Text(item.$2),
          ),
      ],
      child: Chip(label: Text(label)),
    );
  }
}

class _IonVoiceWave extends StatefulWidget {
  const _IonVoiceWave({required this.active});

  final bool active;

  @override
  State<_IonVoiceWave> createState() => _IonVoiceWaveState();
}

class _IonVoiceWaveState extends State<_IonVoiceWave>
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
    final scheme = Theme.of(context).colorScheme;
    return DecoratedBox(
      decoration: BoxDecoration(
        color: scheme.surfaceContainerHighest,
        shape: BoxShape.circle,
      ),
      child: SizedBox(
        width: 148,
        height: 148,
        child: AnimatedBuilder(
          animation: _controller,
          builder: (context, _) {
            return Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                for (var i = 0; i < 7; i++)
                  Container(
                    width: 5,
                    height: widget.active
                        ? 18 +
                            28 *
                                (0.5 +
                                    0.5 *
                                        (((_controller.value + i * 0.14) % 1.0)))
                        : 18,
                    margin: const EdgeInsets.symmetric(horizontal: 3),
                    decoration: BoxDecoration(
                      color: scheme.primary,
                      borderRadius: BorderRadius.circular(3),
                    ),
                  ),
              ],
            );
          },
        ),
      ),
    );
  }
}
