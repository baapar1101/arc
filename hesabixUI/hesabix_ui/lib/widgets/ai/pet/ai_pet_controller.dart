import 'dart:async';

import 'package:dio/dio.dart';
import 'package:material_ui/material_ui.dart';
import 'package:go_router/go_router.dart';

import '../../../core/api_client.dart';
import '../../../core/auth_store.dart';
import '../../../core/business_route_paths.dart';
import '../../../l10n/app_l10n.dart';
import '../../../main.dart' show navigatorKey;
import '../../../services/ai_service.dart';
import '../../../utils/error_extractor.dart';
import '../../../utils/snackbar_helper.dart';
import '../../ai/ai_chat_execution_mode_store.dart';
import '../../ai/ai_chat_last_session_store.dart';
import '../../ai/ai_chat_web_search_store.dart';
import '../../ai/desktop/ai_chat_host.dart';
import '../../ai/desktop/ai_desktop_session.dart';
import 'ai_pet_layout.dart';
import 'ai_pet_models.dart';
import 'ai_pet_status.dart';
import 'ai_pet_store.dart';

class AiPetController extends ChangeNotifier with WidgetsBindingObserver {
  AiPetController({
    required this.businessId,
    required this.authStore,
    AIService? aiService,
  }) : _ai = aiService ?? AIService(ApiClient());

  static AiPetController? _active;
  static AiPetController? get active => _active;

  static const _alertsInterval = Duration(seconds: 90);

  final int businessId;
  final AuthStore authStore;
  final AIService _ai;

  AiPetPrefs prefs = const AiPetPrefs();
  AiPetActivitySnapshot snapshot = const AiPetActivitySnapshot();
  bool sending = false;
  String? lastError;
  Timer? _poll;
  int _failStreak = 0;
  CancelToken? _streamCancel;
  VoidCallback? _unregDesktopStop;
  String? _liveRunId;
  int? _liveSessionId;
  int? _composeSessionId;
  int? _pinnedSessionId;
  bool _alive = true;
  bool _hydrated = false;
  bool _foreground = true;
  DateTime? _lastAlertsAt;
  bool systemEnabled = true;

  /// `null` صندوق همه جلسات، `0` چت جدید، در غیر این صورت جلسهٔ باز.
  int? followSessionId;

  bool get optedIn => prefs.visible;
  bool get visible => systemEnabled && optedIn;
  bool get mini => prefs.mini;
  double get size => prefs.size;
  bool get teaserDismissed => prefs.teaserDismissed;
  bool get needsPlan => _hydrated && !snapshot.hasSubscription;
  bool get followingOpenChat => followSessionId != null;
  AiPetStatus get status {
    if (needsPlan) return AiPetStatus.teaser;
    if (sending) return AiPetStatus.running;
    final follow = followSessionId;
    if (follow != null && follow > 0) {
      return snapshot.statusForFollow(follow);
    }
    if (follow != null && follow <= 0) return AiPetStatus.idle;
    final pin = _pinnedSessionId;
    if (pin != null && pin > 0) {
      return snapshot.itemForSession(pin)?.petStatus ?? snapshot.petStatus;
    }
    return snapshot.statusForFollow(followSessionId);
  }

  AiPetActivityItem? get focused {
    final follow = followSessionId;
    if (follow != null && follow > 0) {
      return snapshot.itemForSession(follow);
    }
    if (follow != null && follow <= 0) return null;
    final pin = _pinnedSessionId;
    if (pin != null && pin > 0) {
      return snapshot.itemForSession(pin) ?? snapshot.focused;
    }
    return snapshot.focused;
  }

  bool get hasOtherAttention => snapshot.hasAttentionBesides(followSessionId);

  double displayedSize({required bool routeMini}) =>
      aiPetDisplayedSize(mini: mini || routeMini, size: size);

  void setFollowSessionId(int? sessionId) {
    if (followSessionId == sessionId) return;
    followSessionId = sessionId;
    _emit();
  }

  Future<void> attach() async {
    _active = this;
    WidgetsBinding.instance.addObserver(this);
    _foreground =
        WidgetsBinding.instance.lifecycleState != AppLifecycleState.paused &&
            WidgetsBinding.instance.lifecycleState != AppLifecycleState.hidden &&
            WidgetsBinding.instance.lifecycleState != AppLifecycleState.detached;
    systemEnabled = await AiPetStore.loadSystemEnabled();
    prefs = await AiPetStore.load(businessId);
    if (!_alive) return;
    _emit();
    await refresh(includeAlerts: true);
    if (!_alive) return;
    _syncPoll();
    _unregDesktopStop = AiDesktopSession.instance.registerStopHandler(() async {
      _streamCancel?.cancel('user_cancel');
      final sessionId = _liveSessionId ?? followSessionId ?? focused?.sessionId;
      final runId = _liveRunId ?? focused?.runId;
      if (sessionId != null &&
          sessionId > 0 &&
          runId != null &&
          runId.isNotEmpty) {
        await _ai.cancelAgentRun(sessionId: sessionId, runId: runId);
      }
    });
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    final next = state == AppLifecycleState.resumed;
    if (_foreground == next) return;
    _foreground = next;
    if (next) {
      unawaited(refresh(silent: true, includeAlerts: true));
    }
    _syncPoll();
  }

  Future<void> detach() async {
    _alive = false;
    WidgetsBinding.instance.removeObserver(this);
    _poll?.cancel();
    _poll = null;
    _streamCancel?.cancel();
    _streamCancel = null;
    _unregDesktopStop?.call();
    _unregDesktopStop = null;
    if (identical(_active, this)) _active = null;
  }

  bool _isCancel(Object error) {
    return error is DioException && error.type == DioExceptionType.cancel;
  }

  void _emit() {
    if (_alive) notifyListeners();
  }

  void _syncPoll() {
    _poll?.cancel();
    _poll = null;
    if (!_alive || !_foreground || !visible) return;
    final busy = sending || status == AiPetStatus.running;
    _poll = Timer.periodic(
      aiPetPollInterval(busy: busy, failStreak: _failStreak),
      (_) {
        unawaited(refresh(silent: true));
      },
    );
  }

  Offset defaultOffset(
    Size viewport,
    TextDirection textDirection, {
    required double petSize,
    double bottomInset = 0,
  }) {
    return aiPetDefaultOffset(
      viewport: viewport,
      petSize: petSize,
      textDirection: textDirection,
      bottomInset: bottomInset,
    );
  }

  Offset resolvedOffset(
    Size viewport,
    TextDirection textDirection, {
    required double petSize,
    double bottomInset = 0,
  }) {
    if (!prefs.hasPosition) {
      return defaultOffset(
        viewport,
        textDirection,
        petSize: petSize,
        bottomInset: bottomInset,
      );
    }
    return aiPetClampOffset(
      offset: Offset(prefs.dx, prefs.dy),
      viewport: Size(viewport.width, viewport.height - bottomInset),
      petSize: petSize,
    );
  }

  Future<void> refresh({bool silent = false, bool? includeAlerts}) async {
    if (!_alive) return;
    final staleAlerts = _lastAlertsAt == null ||
        DateTime.now().difference(_lastAlertsAt!) >= _alertsInterval;
    final wantAlerts = includeAlerts ?? staleAlerts;
    try {
      final data = await _ai.getChatActivity(
        businessId: businessId,
        includeAlerts: wantAlerts,
      );
      if (!_alive) return;
      final next = AiPetActivitySnapshot.fromJson(data);
      if (wantAlerts || !_hydrated) {
        snapshot = next;
        if (wantAlerts) _lastAlertsAt = DateTime.now();
      } else {
        snapshot = next.copyWith(alerts: snapshot.alerts);
      }
      systemEnabled = snapshot.petEnabled;
      _hydrated = true;
      lastError = null;
      _failStreak = 0;
      await AiPetStore.saveSystemEnabled(systemEnabled);
      if (!_alive) return;
      _emit();
      _syncPoll();
    } catch (e) {
      if (!_alive || _isCancel(e)) return;
      _failStreak = _failStreak >= 8 ? 8 : _failStreak + 1;
      _syncPoll();
      if (silent) return;
      lastError = ErrorExtractor.userMessage(e);
      _emit();
    }
  }

  Future<void> _persist() => AiPetStore.save(businessId, prefs);

  Future<void> toggleVisible() async {
    await setVisible(!prefs.visible);
  }

  Future<void> setVisible(bool value) async {
    if (prefs.visible == value) return;
    prefs = prefs.copyWith(visible: value);
    _emit();
    _syncPoll();
    await _persist();
  }

  Future<void> setMini(bool value) async {
    if (prefs.mini == value) return;
    prefs = prefs.copyWith(mini: value);
    _emit();
    await _persist();
  }

  Future<void> setSize(double value) async {
    prefs = prefs.copyWith(
      size: value.clamp(AiPetStore.minSize, AiPetStore.maxSize).toDouble(),
    );
    _emit();
    await _persist();
  }

  Future<void> dismissTeaser() async {
    if (prefs.teaserDismissed) return;
    prefs = prefs.copyWith(teaserDismissed: true);
    _emit();
    await _persist();
  }

  Future<void> resetPosition() async {
    prefs = prefs.copyWith(hasPosition: false, dx: 0, dy: 0);
    _emit();
    await _persist();
  }

  void moveOffset(Offset offset, Size viewport, {required double petSize}) {
    final clamped = aiPetClampOffset(
      offset: offset,
      viewport: viewport,
      petSize: petSize,
    );
    prefs = prefs.copyWith(
      dx: clamped.dx,
      dy: clamped.dy,
      hasPosition: true,
    );
    _emit();
  }

  Future<void> commitOffset() => _persist();

  void openSubscription() {
    final ctx = navigatorKey.currentContext;
    if (ctx == null) return;
    final router = GoRouter.of(ctx);
    try {
      final prefix = BusinessRoutePaths.prefixFromRouterState(GoRouterState.of(ctx));
      router.go('$prefix/ai/subscription');
    } catch (_) {
      router.go('/business/$businessId/tab0/ai/subscription');
    }
  }

  void openVoiceChat() {
    _openChat(voice: true);
  }

  void openFocusedChat([int? sessionId]) {
    _openChat(sessionId: sessionId);
  }

  void _openChat({int? sessionId, bool voice = false}) {
    if (needsPlan) {
      openSubscription();
      return;
    }
    final id = sessionId ??
        aiPetComposeSessionId(followSessionId) ??
        _pinnedSessionId ??
        focused?.sessionId;
    final host = AiChatHostController.instance;
    if (host.shellAttached) {
      if (id != null && id > 0) {
        unawaited(AIChatLastSessionStore.save(businessId, id));
      }
      host.open(sessionId: id, voice: voice);
      return;
    }
    final ctx = navigatorKey.currentContext;
    if (ctx == null) return;
    if (id != null && id > 0) {
      unawaited(AIChatLastSessionStore.save(businessId, id));
      GoRouter.of(ctx).go('/business/$businessId/ai/chat/$id');
      return;
    }
    GoRouter.of(ctx).go('/business/$businessId/ai/chat');
  }

  bool _looksLikeMissingSession(Object error) {
    final raw = '${ErrorExtractor.userMessage(error)} $error'.toLowerCase();
    return raw.contains('session_not_found') ||
        raw.contains('chat_session_not_found') ||
        raw.contains('session not found');
  }

  void _pinSession(int sessionId) {
    if (sessionId <= 0) return;
    _composeSessionId = sessionId;
    _pinnedSessionId = sessionId;
  }

  void _notifyChatSession(int sessionId) {
    _pinSession(sessionId);
    AiChatHostController.instance.notifySessionMutated(sessionId: sessionId);
  }

  Future<void> _streamIntoSession(int sessionId, String text) async {
    _pinSession(sessionId);
    await AIChatLastSessionStore.save(businessId, sessionId);
    _notifyChatSession(sessionId);
    _liveSessionId = sessionId;
    _liveRunId = null;
    final webSearchEnabled = await AIChatWebSearchStore.load();
    await for (final chunk in _ai.sendMessageStream(
      sessionId: sessionId,
      content: text,
      webSearchEnabled: webSearchEnabled,
      cancelToken: _streamCancel,
    )) {
      if (!_alive) return;
      if (chunk.runId != null && chunk.runId!.isNotEmpty) {
        _liveRunId = chunk.runId;
      }
      if (chunk.toolEvent != null) {
        AiDesktopSession.instance.handleToolEvent(chunk.toolEvent!);
      }
      if (chunk.awaitingApproval == true) {
        sending = false;
        await refresh();
        return;
      }
      if (chunk.error != null && chunk.error!.isNotEmpty) {
        lastError = chunk.error;
        break;
      }
      if (chunk.done) break;
    }
  }

  Future<int?> _resolveComposeSessionId() async {
    return aiPetComposeSessionId(followSessionId);
  }

  Future<int> _createSession() async {
    final mode = await AIChatExecutionModeStore.load(businessId);
    final session = await _ai.createChatSession(
      businessId: businessId,
      executionMode: mode,
    );
    final id = session.id;
    if (id == null || id <= 0) {
      throw StateError(appL10n().aiPetSendFailed);
    }
    _notifyChatSession(id);
    await AIChatLastSessionStore.save(businessId, id);
    return id;
  }

  void cancelSend() {
    _streamCancel?.cancel('user_cancel');
  }

  Future<bool> sendPrompt(String raw) async {
    if (needsPlan) {
      openSubscription();
      return false;
    }
    final text = raw.trim();
    if (text.isEmpty || sending) return false;
    final host = AiChatHostController.instance;
    if (host.ingestPrompt(
      sessionId: aiPetComposeSessionId(followSessionId),
      prompt: text,
    )) {
      return true;
    }
    sending = true;
    lastError = null;
    _emit();
    _syncPoll();
    _streamCancel?.cancel();
    _streamCancel = CancelToken();
    var ok = false;
    try {
      var sessionId = await _resolveComposeSessionId();
      sessionId ??= await _createSession();
      try {
        await _streamIntoSession(sessionId, text);
      } catch (e) {
        if (_isCancel(e) || !_looksLikeMissingSession(e)) rethrow;
        _composeSessionId = null;
        _pinnedSessionId = null;
        await AIChatLastSessionStore.clear(businessId);
        sessionId = await _createSession();
        await _streamIntoSession(sessionId, text);
      }
      ok = lastError == null;
    } catch (e) {
      if (!_isCancel(e)) {
        lastError = ErrorExtractor.userMessage(e);
        _toast(lastError);
      }
    } finally {
      sending = false;
      _liveRunId = null;
      _liveSessionId = null;
      _emit();
      _syncPoll();
      if (_alive) await refresh();
    }
    return ok;
  }

  Future<void> continueFocused() async {
    if (needsPlan) {
      openSubscription();
      return;
    }
    final item = focused;
    if (item == null || item.runId == null || item.runId!.isEmpty) {
      openFocusedChat();
      return;
    }
    sending = true;
    _emit();
    _syncPoll();
    _streamCancel?.cancel();
    _streamCancel = CancelToken();
    _liveSessionId = item.sessionId;
    _liveRunId = item.runId;
    try {
      await for (final chunk in _ai.continueAgentRunStream(
        sessionId: item.sessionId,
        runId: item.runId!,
        cancelToken: _streamCancel,
      )) {
        if (!_alive) return;
        if (chunk.runId != null && chunk.runId!.isNotEmpty) {
          _liveRunId = chunk.runId;
        }
        if (chunk.toolEvent != null) {
          AiDesktopSession.instance.handleToolEvent(chunk.toolEvent!);
        }
        if (chunk.done) break;
      }
    } catch (e) {
      if (!_isCancel(e)) {
        lastError = ErrorExtractor.userMessage(e);
        _toast(lastError);
      }
    } finally {
      sending = false;
      _liveRunId = null;
      _liveSessionId = null;
      _emit();
      _syncPoll();
      if (_alive) await refresh();
    }
  }

  Future<void> sendAlertPrompt(String prompt) => sendPrompt(prompt);

  void _toast(String? message) {
    final ctx = navigatorKey.currentContext;
    if (ctx == null || message == null || message.isEmpty) return;
    SnackBarHelper.show(ctx, message: message, isError: true);
  }
}
