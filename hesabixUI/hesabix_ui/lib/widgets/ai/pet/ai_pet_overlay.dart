import 'dart:async';

import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

import '../../../core/auth_store.dart';
import 'ai_pet_character.dart';
import 'ai_pet_controller.dart';
import 'ai_pet_layout.dart';
import 'ai_pet_settings_sheet.dart';
import 'ai_pet_status.dart';

class AiPetOverlay extends StatefulWidget {
  final int businessId;
  final AuthStore authStore;

  const AiPetOverlay({
    super.key,
    required this.businessId,
    required this.authStore,
  });

  @override
  State<AiPetOverlay> createState() => _AiPetOverlayState();
}

class _AiPetOverlayState extends State<AiPetOverlay> {
  late AiPetController _controller;
  final TextEditingController _compose = TextEditingController();
  bool _hover = false;
  bool _composeOpen = false;
  bool _trayOpen = false;
  bool _didDrag = false;
  Timer? _hoverOff;
  Offset? _dragPetOrigin;
  Offset? _dragPointerOrigin;
  Size? _dragViewport;
  VoidCallback? _unlistenRouter;

  @override
  void initState() {
    super.initState();
    _bindController();
  }

  void _onTick() {
    if (mounted) setState(() {});
  }

  void _bindController() {
    _controller = AiPetController(
      businessId: widget.businessId,
      authStore: widget.authStore,
    );
    _controller.addListener(_onTick);
    _controller.attach();
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _listenRouter();
    _syncFollowedSession();
  }

  @override
  void didUpdateWidget(covariant AiPetOverlay oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.businessId != widget.businessId) {
      _controller.removeListener(_onTick);
      _controller.detach();
      _controller.dispose();
      _bindController();
      _syncFollowedSession();
    }
  }

  @override
  void dispose() {
    _unlistenRouter?.call();
    _unlistenRouter = null;
    _hoverOff?.cancel();
    _controller.removeListener(_onTick);
    _controller.detach();
    _controller.dispose();
    _compose.dispose();
    super.dispose();
  }

  void _listenRouter() {
    final delegate = GoRouter.of(context).routerDelegate;
    _unlistenRouter?.call();
    delegate.addListener(_syncFollowedSession);
    _unlistenRouter = () => delegate.removeListener(_syncFollowedSession);
  }

  void _syncFollowedSession() {
    int? sessionId;
    try {
      sessionId = aiPetSessionIdFromPath(GoRouterState.of(context).uri.path);
    } catch (_) {
      sessionId = null;
    }
    _controller.setFollowSessionId(sessionId);
  }

  void _setHover(bool inside) {
    _hoverOff?.cancel();
    if (inside) {
      if (!_hover) setState(() => _hover = true);
      return;
    }
    _hoverOff = Timer(const Duration(milliseconds: 280), () {
      if (!mounted) return;
      setState(() => _hover = false);
    });
  }

  bool get _onChatRoute => _controller.followingOpenChat;

  String _statusLabel(AiPetStatus status) {
    final t = appL10n();
    switch (status) {
      case AiPetStatus.running:
        return t.aiPetStatusRunning;
      case AiPetStatus.needsInput:
        return t.aiPetStatusNeedsInput;
      case AiPetStatus.ready:
        return t.aiPetStatusReady;
      case AiPetStatus.blocked:
        return t.aiPetStatusBlocked;
      case AiPetStatus.idle:
        return t.aiPetStatusIdle;
      case AiPetStatus.teaser:
        return t.aiPetTeaserTooltip;
    }
  }

  Color _statusColor(ColorScheme scheme, AiPetStatus status) {
    switch (status) {
      case AiPetStatus.needsInput:
        return scheme.error;
      case AiPetStatus.blocked:
        return scheme.tertiary;
      case AiPetStatus.ready:
        return scheme.primary;
      case AiPetStatus.running:
        return scheme.secondary;
      case AiPetStatus.idle:
        return scheme.outline;
      case AiPetStatus.teaser:
        return scheme.primary;
    }
  }

  String _bubbleText() {
    final t = appL10n();
    final item = _controller.focused;
    switch (_controller.status) {
      case AiPetStatus.needsInput:
        return item?.headline.isNotEmpty == true
            ? item!.headline
            : t.aiPetNeedsApproval;
      case AiPetStatus.running:
        return item?.headline.isNotEmpty == true
            ? item!.headline
            : t.aiPetWorkingOn;
      case AiPetStatus.ready:
        return item?.headline.isNotEmpty == true
            ? item!.headline
            : t.aiPetTaskReady;
      case AiPetStatus.blocked:
        return item?.stopMessageFa ??
            (item?.headline.isNotEmpty == true
                ? item!.headline
                : t.aiPetTaskBlocked);
      case AiPetStatus.idle:
        final alert = _controller.snapshot.alerts.isNotEmpty
            ? _controller.snapshot.alerts.first
            : null;
        return alert?.title ?? t.aiPetStatusIdle;
      case AiPetStatus.teaser:
        return t.aiPetTeaserBubble;
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    if (!_controller.systemEnabled) {
      return const SizedBox.shrink();
    }
    return Positioned.fill(
      child: LayoutBuilder(
        builder: (context, constraints) {
          final viewport = Size(constraints.maxWidth, constraints.maxHeight);
          final textDirection = Directionality.of(context);
          if (!_controller.visible) {
            return Align(
              alignment: AlignmentDirectional.bottomEnd,
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Tooltip(
                  message: t.aiPetWake,
                  child: FloatingActionButton.small(
                    heroTag: 'ai-pet-wake',
                    onPressed: _controller.toggleVisible,
                    child: const Icon(Icons.pets_rounded),
                  ),
                ),
              ),
            );
          }

          final reduced = MediaQuery.disableAnimationsOf(context);
          final mini = _controller.mini || _onChatRoute;
          final offset = _controller.resolvedOffset(viewport, textDirection);
          final petSize = mini ? 72.0 : _controller.size;
          final teaser = _controller.needsPlan;
          final showChrome = teaser || _hover || _composeOpen || _trayOpen;
          final showBubble = !mini &&
              (showChrome ||
                  _controller.status == AiPetStatus.needsInput ||
                  _controller.status == AiPetStatus.running ||
                  _controller.status == AiPetStatus.ready ||
                  _controller.status == AiPetStatus.blocked ||
                  _controller.status == AiPetStatus.teaser);
          final scheme = Theme.of(context).colorScheme;
          const chromeAbove = 120.0;
          final chromeBelow = (_composeOpen || _trayOpen) ? 320.0 : 16.0;
          const chromeSide = 140.0;
          final chromeOnRight = offset.dx + petSize / 2 < viewport.width * 0.55;

          return Stack(
            children: [
              Positioned(
                left: chromeOnRight ? offset.dx : offset.dx - chromeSide,
                top: offset.dy - chromeAbove,
                width: petSize + chromeSide,
                height: petSize + chromeAbove + chromeBelow,
                child: MouseRegion(
                  opaque: false,
                  onEnter: (_) => _setHover(true),
                  onExit: (_) => _setHover(false),
                  child: Stack(
                    clipBehavior: Clip.none,
                    children: [
                      Positioned(
                        left: chromeOnRight ? petSize : 0,
                        right: chromeOnRight ? 0 : petSize,
                        top: 0,
                        child: MouseRegion(
                          onEnter: (_) => _setHover(true),
                          child: Column(
                            mainAxisSize: MainAxisSize.min,
                            crossAxisAlignment: chromeOnRight
                                ? CrossAxisAlignment.start
                                : CrossAxisAlignment.end,
                            children: [
                              if (showChrome && !teaser) _controls(context),
                              if (teaser && !mini) _teaserCta(context),
                              if (showBubble) _bubble(context),
                            ],
                          ),
                        ),
                      ),
                      Positioned(
                        left: chromeOnRight ? 0 : chromeSide,
                        top: chromeAbove,
                        width: petSize,
                        height: petSize,
                        child: GestureDetector(
                          onPanStart: (details) {
                            _didDrag = false;
                            _dragViewport = viewport;
                            _dragPetOrigin = offset;
                            _dragPointerOrigin = details.globalPosition;
                          },
                          onPanUpdate: (details) {
                            final origin = _dragPetOrigin;
                            final pointer = _dragPointerOrigin;
                            final view = _dragViewport;
                            if (origin == null || pointer == null || view == null) {
                              return;
                            }
                            final delta = details.globalPosition - pointer;
                            if (delta.distanceSquared > 25) _didDrag = true;
                            _controller.moveOffset(origin + delta, view);
                          },
                          onPanEnd: (_) {
                            _dragPetOrigin = null;
                            _dragPointerOrigin = null;
                            _dragViewport = null;
                            _controller.commitOffset();
                          },
                          onTap: () {
                            if (_didDrag) return;
                            if (teaser) {
                              _controller.openSubscription();
                              return;
                            }
                            if (_controller.status == AiPetStatus.needsInput ||
                                _controller.status == AiPetStatus.ready ||
                                _controller.status == AiPetStatus.blocked) {
                              _controller.openFocusedChat();
                            } else {
                              setState(() => _composeOpen = !_composeOpen);
                            }
                          },
                          onLongPress: () => showAiPetSettingsSheet(
                            context: context,
                            controller: _controller,
                          ),
                          onSecondaryTap: () => showAiPetSettingsSheet(
                            context: context,
                            controller: _controller,
                          ),
                          child: Stack(
                            children: [
                              Tooltip(
                                message: _statusLabel(_controller.status),
                                child: AiPetCharacter(
                                  status: _controller.status,
                                  size: petSize,
                                  reducedMotion: reduced,
                                  mini: mini,
                                ),
                              ),
                              Positioned(
                                right: 4,
                                top: 4,
                                child: Container(
                                  width: 12,
                                  height: 12,
                                  decoration: BoxDecoration(
                                    color: _statusColor(
                                      scheme,
                                      _controller.status,
                                    ),
                                    shape: BoxShape.circle,
                                    border: Border.all(
                                      color: scheme.surface,
                                      width: 2,
                                    ),
                                  ),
                                ),
                              ),
                              if (_controller.hasOtherAttention)
                                Positioned(
                                  left: 4,
                                  top: 4,
                                  child: Tooltip(
                                    message: t.aiPetOtherAttention,
                                    child: Container(
                                      width: 12,
                                      height: 12,
                                      decoration: BoxDecoration(
                                        color: scheme.error,
                                        shape: BoxShape.circle,
                                        border: Border.all(
                                          color: scheme.surface,
                                          width: 2,
                                        ),
                                      ),
                                    ),
                                  ),
                                ),
                            ],
                          ),
                        ),
                      ),
                      if (_composeOpen && !mini && !teaser)
                        Positioned(
                          left: chromeOnRight ? 0 : null,
                          right: chromeOnRight ? null : 0,
                          top: chromeAbove + petSize + 8,
                          child: GestureDetector(
                            onTap: () {},
                            child: _composeBar(context),
                          ),
                        ),
                      if (_trayOpen && !mini && !teaser)
                        Positioned(
                          left: chromeOnRight ? 0 : null,
                          right: chromeOnRight ? null : 0,
                          top: chromeAbove +
                              petSize +
                              (_composeOpen ? 88 : 8),
                          child: GestureDetector(
                            onTap: () {},
                            child: _activityTray(context),
                          ),
                        ),
                    ],
                  ),
                ),
              ),
            ],
          );
        },
      ),
    );
  }

  Widget _bubble(BuildContext context) {
    final text = _bubbleText();
    if (text.trim().isEmpty) return const SizedBox.shrink();
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.only(bottom: 6),
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 220),
        child: Material(
          color: scheme.surfaceContainerHigh,
          elevation: 2,
          borderRadius: BorderRadius.circular(14),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
            child: Text(
              text,
              maxLines: 3,
              overflow: TextOverflow.ellipsis,
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ),
        ),
      ),
    );
  }

  Widget _controls(BuildContext context) {
    final t = appL10n();
    return Padding(
      padding: const EdgeInsets.only(bottom: 4),
      child: Material(
        color: Theme.of(context).colorScheme.surface.withValues(alpha: 0.92),
        borderRadius: BorderRadius.circular(20),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            IconButton(
              tooltip: t.aiPetCompose,
              icon: const Icon(Icons.edit_outlined, size: 18),
              onPressed: () => setState(() {
                _composeOpen = !_composeOpen;
                _trayOpen = false;
              }),
            ),
            IconButton(
              tooltip: t.aiPetActivity,
              icon: const Icon(Icons.notifications_none_rounded, size: 18),
              onPressed: () => setState(() {
                _trayOpen = !_trayOpen;
                _composeOpen = false;
              }),
            ),
            if (_controller.status == AiPetStatus.needsInput)
              IconButton(
                tooltip: t.aiPetApprove,
                icon: const Icon(Icons.check_circle_outline, size: 18),
                onPressed: _controller.sending ? null : _controller.approveFocused,
              ),
            if (_controller.status == AiPetStatus.blocked &&
                (_controller.focused?.canContinue ?? false))
              IconButton(
                tooltip: t.aiPetContinue,
                icon: const Icon(Icons.play_arrow_rounded, size: 18),
                onPressed: _controller.sending
                    ? null
                    : _controller.continueFocused,
              ),
            IconButton(
              tooltip: t.aiPetOpenChat,
              icon: const Icon(Icons.chat_bubble_outline, size: 18),
              onPressed: _controller.openFocusedChat,
            ),
            IconButton(
              tooltip: t.aiPetHide,
              icon: const Icon(Icons.visibility_off_outlined, size: 18),
              onPressed: _controller.toggleVisible,
            ),
          ],
        ),
      ),
    );
  }

  Widget _composeBar(BuildContext context) {
    final t = appL10n();
    return Padding(
      padding: const EdgeInsets.only(top: 8),
      child: SizedBox(
        width: 240,
        child: Material(
          elevation: 3,
          borderRadius: BorderRadius.circular(16),
          child: Padding(
            padding: const EdgeInsets.fromLTRB(10, 6, 4, 6),
            child: Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _compose,
                    minLines: 1,
                    maxLines: 3,
                    decoration: InputDecoration(
                      isDense: true,
                      border: InputBorder.none,
                      hintText: t.aiPetSendHint,
                    ),
                    onSubmitted: (value) async {
                      await _controller.sendPrompt(value);
                      _compose.clear();
                      setState(() => _composeOpen = false);
                    },
                  ),
                ),
                IconButton(
                  tooltip: t.aiPetSend,
                  icon: _controller.sending
                      ? const SizedBox(
                          width: 16,
                          height: 16,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : const Icon(Icons.send_rounded, size: 18),
                  onPressed: _controller.sending
                      ? null
                      : () async {
                          await _controller.sendPrompt(_compose.text);
                          _compose.clear();
                          setState(() => _composeOpen = false);
                        },
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _activityTray(BuildContext context) {
    final t = appL10n();
    final items = _controller.snapshot.items;
    final alerts = _controller.snapshot.alerts;
    return Padding(
      padding: const EdgeInsets.only(top: 8),
      child: SizedBox(
        width: 260,
        child: Material(
          elevation: 3,
          borderRadius: BorderRadius.circular(16),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxHeight: 280),
            child: ListView(
              padding: const EdgeInsets.symmetric(vertical: 8),
              shrinkWrap: true,
              children: [
                if (items.isEmpty && alerts.isEmpty)
                  ListTile(
                    dense: true,
                    title: Text(t.aiPetNoActivity),
                  ),
                for (final item in items)
                  ListTile(
                    dense: true,
                    leading: Icon(
                      _iconFor(item.petStatus),
                      color: _statusColor(
                        Theme.of(context).colorScheme,
                        item.petStatus,
                      ),
                    ),
                    title: Text(
                      item.title.isEmpty ? t.aiChatConversationFallbackTitle : item.title,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    subtitle: Text(
                      item.headline,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                    onTap: () => _controller.openFocusedChat(item.sessionId),
                  ),
                if (alerts.isNotEmpty) ...[
                  const Divider(height: 8),
                  Padding(
                    padding: const EdgeInsetsDirectional.only(start: 16, bottom: 4),
                    child: Text(
                      t.aiPetInsights,
                      style: Theme.of(context).textTheme.labelSmall,
                    ),
                  ),
                  for (final alert in alerts)
                    ListTile(
                      dense: true,
                      leading: const Icon(Icons.tips_and_updates_outlined),
                      title: Text(
                        alert.title,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                      ),
                      onTap: alert.actionPrompt == null
                          ? null
                          : () => _controller.sendAlertPrompt(alert.actionPrompt!),
                    ),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }

  IconData _iconFor(AiPetStatus status) {
    switch (status) {
      case AiPetStatus.running:
        return Icons.autorenew_rounded;
      case AiPetStatus.needsInput:
        return Icons.priority_high_rounded;
      case AiPetStatus.ready:
        return Icons.check_rounded;
      case AiPetStatus.blocked:
        return Icons.error_outline;
      case AiPetStatus.idle:
        return Icons.pets_rounded;
      case AiPetStatus.teaser:
        return Icons.auto_awesome_rounded;
    }
  }

  Widget _teaserCta(BuildContext context) {
    final t = appL10n();
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.only(bottom: 6),
      child: Material(
        color: scheme.primary,
        elevation: 2,
        borderRadius: BorderRadius.circular(20),
        child: InkWell(
          onTap: _controller.openSubscription,
          borderRadius: BorderRadius.circular(20),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(
                  Icons.auto_awesome_rounded,
                  size: 16,
                  color: scheme.onPrimary,
                ),
                const SizedBox(width: 6),
                Text(
                  t.aiPetTeaserCta,
                  style: Theme.of(context).textTheme.labelMedium?.copyWith(
                        color: scheme.onPrimary,
                        fontWeight: FontWeight.w600,
                      ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
