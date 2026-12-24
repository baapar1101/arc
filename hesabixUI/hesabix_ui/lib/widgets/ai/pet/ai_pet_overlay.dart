import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

import '../../../core/auth_store.dart';
import '../desktop/ai_chat_host.dart';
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
  bool _dockOpen = false;
  bool _composeOpen = false;
  bool _trayOpen = false;
  bool _didDrag = false;
  bool _bubblePinned = false;
  AiPetStatus? _bubbleStatus;
  Timer? _hoverOff;
  Timer? _bubbleOff;
  Offset? _dragPetOrigin;
  Offset? _dragPointerOrigin;
  Size? _dragViewport;
  bool _tapHandled = false;
  static const _dragSlopSquared = 24.0 * 24.0;
  VoidCallback? _unlistenRouter;
  VoidCallback? _unlistenHost;

  @override
  void initState() {
    super.initState();
    _bindController();
  }

  void _onTick() {
    if (!mounted) return;
    _syncAttentionBubble();
    setState(() {});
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
    _listenHost();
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
    _unlistenHost?.call();
    _unlistenHost = null;
    _hoverOff?.cancel();
    _bubbleOff?.cancel();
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

  void _listenHost() {
    final host = AiChatHostController.instance;
    _unlistenHost?.call();
    host.addListener(_syncFollowedSession);
    _unlistenHost = () => host.removeListener(_syncFollowedSession);
  }

  void _syncFollowedSession() {
    if (!mounted) return;
    int? pathId;
    try {
      pathId = aiPetSessionIdFromPath(GoRouterState.of(context).uri.path);
    } catch (_) {
      pathId = null;
    }
    final host = AiChatHostController.instance;
    _controller.setFollowSessionId(
      aiPetFollowSessionId(
        pathSessionId: pathId,
        chatVisible: host.shellAttached && host.isSurfaceVisible,
        hostSessionId: host.openSessionId,
      ),
    );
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

  bool get _chatSurfaceOpen {
    final host = AiChatHostController.instance;
    return host.shellAttached && host.isSurfaceVisible;
  }

  bool get _shrinkForChat =>
      _controller.followingOpenChat || _chatSurfaceOpen;

  bool get _attention {
    final status = _controller.status;
    return status == AiPetStatus.needsInput ||
        status == AiPetStatus.running ||
        status == AiPetStatus.ready ||
        status == AiPetStatus.blocked;
  }

  void _syncAttentionBubble() {
    final status = _controller.status;
    if (status == _bubbleStatus) return;
    _bubbleStatus = status;
    final pin = _attention ||
        (status == AiPetStatus.teaser && !_controller.teaserDismissed) ||
        (status == AiPetStatus.idle &&
            _controller.snapshot.alerts.isNotEmpty);
    _bubbleOff?.cancel();
    _bubblePinned = pin;
    if (!pin) return;
    if (status == AiPetStatus.needsInput || status == AiPetStatus.blocked) {
      return;
    }
    _bubbleOff = Timer(const Duration(seconds: 5), () {
      if (!mounted) return;
      setState(() => _bubblePinned = false);
    });
  }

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

  ButtonStyle get _dockButtonStyle => IconButton.styleFrom(
        minimumSize: const Size(36, 36),
        tapTargetSize: MaterialTapTargetSize.shrinkWrap,
        padding: const EdgeInsets.all(6),
        visualDensity: VisualDensity.compact,
      );

  void _handlePetTap({required bool teaser}) {
    if (_tapHandled || _didDrag) return;
    _tapHandled = true;
    if (teaser) {
      _controller.openSubscription();
      return;
    }
    if (_controller.status == AiPetStatus.needsInput ||
        _controller.status == AiPetStatus.ready ||
        _controller.status == AiPetStatus.blocked) {
      _controller.openFocusedChat();
      return;
    }
    setState(() {
      _dockOpen = !_dockOpen;
      if (!_dockOpen) {
        _composeOpen = false;
        _trayOpen = false;
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    if (!_controller.visible) {
      return const SizedBox.shrink();
    }
    return Positioned.fill(
      child: LayoutBuilder(
        builder: (context, constraints) {
          final insets = MediaQuery.viewInsetsOf(context);
          final viewport = Size(constraints.maxWidth, constraints.maxHeight);
          final workH = (viewport.height - insets.bottom).clamp(0.0, viewport.height);
          final work = Size(viewport.width, workH);
          final textDirection = Directionality.of(context);

          final reduced = MediaQuery.disableAnimationsOf(context);
          final mini = _controller.mini || _shrinkForChat;
          final petSize = _controller.displayedSize(routeMini: _shrinkForChat);
          final badgeH = mini ? 0.0 : 22.0;
          final layoutSize = petSize + badgeH;
          final offset = _controller.resolvedOffset(
            work,
            textDirection,
            petSize: layoutSize,
            bottomInset: insets.bottom,
          );
          final teaser = _controller.needsPlan;
          final showDock = _hover || _dockOpen || _composeOpen || _trayOpen;
          final showBubble = !mini &&
              (showDock ||
                  _bubblePinned ||
                  _controller.status == AiPetStatus.needsInput ||
                  _controller.status == AiPetStatus.blocked ||
                  (teaser && !_controller.teaserDismissed));
          final scheme = Theme.of(context).colorScheme;
          final chromeOnRight = offset.dx + petSize / 2 < work.width * 0.55;

          return Stack(
            clipBehavior: Clip.none,
            children: [
              Positioned(
                left: offset.dx,
                top: offset.dy,
                width: petSize,
                height: petSize + badgeH,
                child: MouseRegion(
                  opaque: false,
                  onEnter: (_) => _setHover(true),
                  onExit: (_) => _setHover(false),
                  child: GestureDetector(
                    behavior: HitTestBehavior.opaque,
                    onTapDown: (_) {
                      _didDrag = false;
                      _tapHandled = false;
                    },
                    onPanStart: (details) {
                      _didDrag = false;
                      _tapHandled = false;
                      _dragViewport = work;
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
                      if (delta.distanceSquared > _dragSlopSquared) {
                        _didDrag = true;
                      }
                      if (!_didDrag) return;
                      _controller.moveOffset(
                        origin + delta,
                        view,
                        petSize: layoutSize,
                      );
                    },
                    onPanEnd: (_) {
                      _dragPetOrigin = null;
                      _dragPointerOrigin = null;
                      _dragViewport = null;
                      if (_didDrag) {
                        _controller.commitOffset();
                      } else {
                        _handlePetTap(teaser: teaser);
                      }
                    },
                    onPanCancel: () {
                      _dragPetOrigin = null;
                      _dragPointerOrigin = null;
                      _dragViewport = null;
                    },
                    onTap: () => _handlePetTap(teaser: teaser),
                    onLongPress: () => showAiPetSettingsSheet(
                      context: context,
                      controller: _controller,
                    ),
                    onSecondaryTap: () => showAiPetSettingsSheet(
                      context: context,
                      controller: _controller,
                    ),
                    child: Semantics(
                      button: true,
                      label: '${t.aiPetName}, ${_statusLabel(_controller.status)}',
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          SizedBox(
                            width: petSize,
                            height: petSize,
                            child: Stack(
                              clipBehavior: Clip.none,
                              children: [
                                Tooltip(
                                  message: _statusLabel(_controller.status),
                                  child: AiPetCharacter(
                                    status: _controller.status,
                                    size: petSize,
                                    reducedMotion: reduced,
                                    mini: mini,
                                    allowSleep: _controller
                                        .snapshot.alerts.isEmpty,
                                  ),
                                ),
                                if (_controller.hasOtherAttention)
                                  PositionedDirectional(
                                    start: 2,
                                    top: 2,
                                    child: Tooltip(
                                      message: t.aiPetOtherAttention,
                                      child: Container(
                                        width: 10,
                                        height: 10,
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
                          if (!mini) _statusChip(context),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
              Positioned(
                left: (offset.dx + petSize - 22).clamp(0.0, work.width - 28),
                top: (offset.dy - 6).clamp(0.0, work.height - 28),
                child: _hideChip(context),
              ),
              if (showDock && !teaser)
                _placeBeside(
                  offset: offset,
                  petSize: petSize,
                  work: work,
                  onRight: chromeOnRight,
                  top: offset.dy,
                  child: MouseRegion(
                    onEnter: (_) => _setHover(true),
                    child: _controls(context),
                  ),
                ),
              if (teaser && !mini && !_controller.teaserDismissed)
                _placeBeside(
                  offset: offset,
                  petSize: petSize,
                  work: work,
                  onRight: chromeOnRight,
                  top: offset.dy - 8,
                  child: _teaserCta(context),
                ),
              if (showBubble)
                _placeBeside(
                  offset: offset,
                  petSize: petSize,
                  work: work,
                  onRight: chromeOnRight,
                  top: offset.dy - 96,
                  child: MouseRegion(
                    onEnter: (_) => _setHover(true),
                    child: _bubble(context),
                  ),
                ),
              if (_composeOpen && !teaser)
                Positioned(
                  left: _clampLeft(offset.dx, 240, work.width),
                  top: (offset.dy + petSize + 8)
                      .clamp(8.0, (work.height - 72).clamp(8.0, work.height)),
                  child: MouseRegion(
                    onEnter: (_) => _setHover(true),
                    child: _composeBar(context),
                  ),
                ),
              if (_trayOpen && !teaser)
                Positioned(
                  left: _clampLeft(offset.dx, 260, work.width),
                  top: (offset.dy +
                          petSize +
                          (_composeOpen ? 88 : 8))
                      .clamp(8.0, (work.height - 160).clamp(8.0, work.height)),
                  child: MouseRegion(
                    onEnter: (_) => _setHover(true),
                    child: _activityTray(context),
                  ),
                ),
            ],
          );
        },
      ),
    );
  }

  double _clampLeft(double petX, double width, double viewW) {
    return petX.clamp(8.0, (viewW - width - 8).clamp(8.0, viewW));
  }

  Widget _placeBeside({
    required Offset offset,
    required double petSize,
    required Size work,
    required bool onRight,
    required double top,
    required Widget child,
  }) {
    const gap = 8.0;
    final y = top.clamp(8.0, (work.height - 40).clamp(8.0, work.height));
    if (onRight) {
      return Positioned(
        left: (offset.dx + petSize + gap).clamp(8.0, work.width - 48),
        top: y,
        child: child,
      );
    }
    return Positioned(
      right: (work.width - offset.dx + gap).clamp(8.0, work.width - 48),
      top: y,
      child: child,
    );
  }

  Widget _hideChip(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Material(
      color: scheme.surface,
      elevation: 3,
      shape: const CircleBorder(),
      clipBehavior: Clip.antiAlias,
      child: IconButton(
        tooltip: appL10n().aiPetHide,
        visualDensity: VisualDensity.compact,
        style: IconButton.styleFrom(
          minimumSize: const Size(40, 40),
          tapTargetSize: MaterialTapTargetSize.shrinkWrap,
          padding: const EdgeInsets.all(8),
        ),
        icon: Icon(
          Icons.close_rounded,
          size: 18,
          color: scheme.onSurface,
        ),
        onPressed: () => _controller.setVisible(false),
      ),
    );
  }

  Widget _statusChip(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final status = _controller.status;
    return Padding(
      padding: const EdgeInsets.only(top: 2),
      child: Container(
        constraints: const BoxConstraints(maxWidth: 96),
        padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
        decoration: BoxDecoration(
          color: scheme.surface.withValues(alpha: 0.92),
          borderRadius: BorderRadius.circular(10),
          border: Border.all(
            color: _statusColor(scheme, status).withValues(alpha: 0.7),
          ),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Container(
              width: 7,
              height: 7,
              decoration: BoxDecoration(
                color: _statusColor(scheme, status),
                shape: BoxShape.circle,
              ),
            ),
            const SizedBox(width: 4),
            Flexible(
              child: Text(
                _statusLabel(status),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: Theme.of(context).textTheme.labelSmall,
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _bubble(BuildContext context) {
    final text = _bubbleText();
    if (text.trim().isEmpty) return const SizedBox.shrink();
    final scheme = Theme.of(context).colorScheme;
    final teaser = _controller.status == AiPetStatus.teaser &&
        !_controller.teaserDismissed;
    return ConstrainedBox(
      constraints: const BoxConstraints(maxWidth: 220),
      child: Material(
        color: scheme.surfaceContainerHigh,
        elevation: 2,
        borderRadius: BorderRadius.circular(14),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              Flexible(
                child: Text(
                  text,
                  maxLines: 3,
                  overflow: TextOverflow.ellipsis,
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ),
              if (teaser)
                IconButton(
                  tooltip: appL10n().aiPetDismissTeaser,
                  visualDensity: VisualDensity.compact,
                  style: _dockButtonStyle,
                  icon: const Icon(Icons.close, size: 16),
                  onPressed: _controller.dismissTeaser,
                ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _controls(BuildContext context) {
    final t = appL10n();
    return Material(
      color: Theme.of(context).colorScheme.surface.withValues(alpha: 0.94),
      elevation: 2,
      borderRadius: BorderRadius.circular(18),
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 4, horizontal: 2),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            IconButton(
              tooltip: t.aiPetCompose,
              style: _dockButtonStyle,
              icon: const Icon(Icons.edit_outlined, size: 18),
              onPressed: () => setState(() {
                _composeOpen = !_composeOpen;
                _trayOpen = false;
                _dockOpen = true;
              }),
            ),
            IconButton(
              tooltip: t.aiPetActivity,
              style: _dockButtonStyle,
              icon: const Icon(Icons.notifications_none_rounded, size: 18),
              onPressed: () => setState(() {
                _trayOpen = !_trayOpen;
                _composeOpen = false;
                _dockOpen = true;
              }),
            ),
            if (_controller.sending)
              IconButton(
                tooltip: appL10n().aiChatStop,
                style: _dockButtonStyle,
                icon: const Icon(Icons.stop_circle_outlined, size: 18),
                onPressed: _controller.cancelSend,
              ),
            if (_controller.status == AiPetStatus.blocked &&
                (_controller.focused?.canContinue ?? false))
              IconButton(
                tooltip: t.aiPetContinue,
                style: _dockButtonStyle,
                icon: const Icon(Icons.play_arrow_rounded, size: 18),
                onPressed: _controller.sending
                    ? null
                    : _controller.continueFocused,
              ),
            IconButton(
              tooltip: t.aiVoiceStartMic,
              style: _dockButtonStyle,
              icon: const Icon(Icons.mic_rounded, size: 18),
              onPressed: _controller.openVoiceChat,
            ),
            IconButton(
              tooltip: t.aiPetOpenChat,
              style: _dockButtonStyle,
              icon: const Icon(Icons.chat_bubble_outline, size: 18),
              onPressed: _controller.openFocusedChat,
            ),
            IconButton(
              tooltip: t.aiPetHide,
              style: _dockButtonStyle,
              icon: const Icon(Icons.visibility_off_outlined, size: 18),
              onPressed: _controller.toggleVisible,
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _submitCompose(String value) async {
    final ok = await _controller.sendPrompt(value);
    if (!mounted) return;
    if (ok) {
      _compose.clear();
      setState(() => _composeOpen = false);
    }
  }

  Widget _composeBar(BuildContext context) {
    final t = appL10n();
    return SizedBox(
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
                  onSubmitted: _controller.sending ? null : _submitCompose,
                ),
              ),
              if (_controller.sending)
                IconButton(
                  tooltip: appL10n().aiChatStop,
                  style: _dockButtonStyle,
                  icon: const Icon(Icons.stop_circle_outlined, size: 18),
                  onPressed: _controller.cancelSend,
                )
              else
                IconButton(
                  tooltip: t.aiPetSend,
                  style: _dockButtonStyle,
                  icon: const Icon(Icons.send_rounded, size: 18),
                  onPressed: () => _submitCompose(_compose.text),
                ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _activityTray(BuildContext context) {
    final t = appL10n();
    final items = _controller.snapshot.items;
    final alerts = _controller.snapshot.alerts;
    return SizedBox(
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
                    item.title.isEmpty
                        ? t.aiChatConversationFallbackTitle
                        : item.title,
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
                  padding: const EdgeInsetsDirectional.only(
                    start: 16,
                    bottom: 4,
                  ),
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
    return Material(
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
    );
  }
}
