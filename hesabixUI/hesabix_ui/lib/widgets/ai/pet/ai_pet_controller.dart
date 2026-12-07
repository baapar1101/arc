import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../../../core/api_client.dart';
import '../../../core/auth_store.dart';
import '../../../core/business_route_paths.dart';
import '../../../l10n/app_l10n.dart';
import '../../../main.dart' show navigatorKey;
import '../../../services/ai_service.dart';
import '../../../utils/error_extractor.dart';
import '../../../utils/snackbar_helper.dart';
import '../../ai/ai_chat_last_session_store.dart';
import '../../ai/desktop/ai_chat_host.dart';
import '../../ai/desktop/ai_desktop_session.dart';
import 'ai_pet_layout.dart';
import 'ai_pet_models.dart';
import 'ai_pet_status.dart';
import 'ai_pet_store.dart';

class AiPetController extends ChangeNotifier {
  AiPetController({
    required this.businessId,
    required this.authStore,
    AIService? aiService,
  }) : _ai = aiService ?? AIService(ApiClient());

  static AiPetController? _active;
  static AiPetController? get active => _active;

  final int businessId;
  final AuthStore authStore;
  final AIService _ai;

  AiPetPrefs prefs = const AiPetPrefs();
  AiPetActivitySnapshot snapshot = const AiPetActivitySnapshot();
  bool sending = false;
  String? lastError;
  Timer? _poll;
  CancelToken? _streamCancel;
  VoidCallback? _unregDesktopStop;
  String? _liveRunId;
  int? _liveSessionId;
  bool _alive = true;
  bool systemEnabled = true;
  /// `null` صندوق همه جلسات، `0` چت جدید، در غیر این صورت جلسهٔ باز.
  int? followSessionId;

  bool get visible => systemEnabled && prefs.visible;
  bool get mini => prefs.mini;
  double get size => prefs.size;
  bool get needsPlan => !snapshot.hasSubscription;
  bool get followingOpenChat => followSessionId != null;
  AiPetStatus get status {
    if (needsPlan) return AiPetStatus.teaser;
    if (sending) return AiPetStatus.running;
    return snapshot.statusForFollow(followSessionId);
  }

  AiPetActivityItem? get focused {
    final follow = followSessionId;
    if (follow != null) {
      if (follow <= 0) return null;
      return snapshot.itemForSession(follow);
    }
    return snapshot.focused;
  }

  bool get hasOtherAttention => snapshot.hasAttentionBesides(followSessionId);

  void setFollowSessionId(int? sessionId) {
    if (followSessionId == sessionId) return;
    followSessionId = sessionId;
    _emit();
  }

  Future<void> attach() async {
    _active = this;
    systemEnabled = await AiPetStore.loadSystemEnabled();
    prefs = await AiPetStore.load(businessId);
    if (!_alive) return;
    _emit();
    await refresh();
    if (!_alive) return;
    _poll?.cancel();
    _poll = Timer.periodic(const Duration(seconds: 4), (_) {
      unawaited(refresh(silent: true));
    });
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

  Future<void> detach() async {
    _alive = false;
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

  double _clampD(double value, double min, double max) {
    if (max < min) {
      final swap = min;
      min = max;
      max = swap;
    }
    return value.clamp(min, max).toDouble();
  }

  Offset defaultOffset(Size viewport, TextDirection textDirection) {
    return aiPetDefaultOffset(
      viewport: viewport,
      petSize: size,
      textDirection: textDirection,
    );
  }

  Offset resolvedOffset(Size viewport, TextDirection textDirection) {
    if (!prefs.hasPosition) return defaultOffset(viewport, textDirection);
    final maxX = _clampD(viewport.width - size, 0, viewport.width);
    final maxY = _clampD(viewport.height - size, 0, viewport.height);
    return Offset(
      _clampD(prefs.dx, 0, maxX),
      _clampD(prefs.dy, 0, maxY),
    );
  }

  Future<void> refresh({bool silent = false}) async {
    if (!_alive) return;
    try {
      final data = await _ai.getChatActivity(businessId: businessId);
      if (!_alive) return;
      snapshot = AiPetActivitySnapshot.fromJson(data);
      systemEnabled = snapshot.petEnabled;
      lastError = null;
      await AiPetStore.saveSystemEnabled(systemEnabled);
      if (!_alive) return;
      _emit();
    } catch (e) {
      if (!_alive || silent || _isCancel(e)) return;
      lastError = ErrorExtractor.userMessage(e);
      _emit();
    }
  }

  Future<void> _persist() => AiPetStore.save(businessId, prefs);

  Future<void> toggleVisible() async {
    if (!systemEnabled) return;
    prefs = prefs.copyWith(visible: !prefs.visible);
    _emit();
    await _persist();
  }

  Future<void> setVisible(bool value) async {
    if (!systemEnabled || prefs.visible == value) return;
    prefs = prefs.copyWith(visible: value);
    _emit();
    await _persist();
  }

  Future<void> setMini(bool value) async {
    if (prefs.mini == value) return;
    prefs = prefs.copyWith(mini: value);
    _emit();
    await _persist();
  }

  Future<void> setSize(double value) async {
    prefs = prefs.copyWith(size: _clampD(value, 88, 196));
    _emit();
    await _persist();
  }

  void moveOffset(Offset offset, Size viewport) {
    final maxX = _clampD(viewport.width - size, 0, viewport.width);
    final maxY = _clampD(viewport.height - size, 0, viewport.height);
    prefs = prefs.copyWith(
      dx: _clampD(offset.dx, 0, maxX),
      dy: _clampD(offset.dy, 0, maxY),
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

  void openFocusedChat([int? sessionId]) {
    if (needsPlan) {
      openSubscription();
      return;
    }
    final id = sessionId ?? focused?.sessionId;
    if (sessionId == null && followSessionId == 0) return;
    if (sessionId == null && followSessionId != null && followSessionId == id) {
      return;
    }
    final host = AiChatHostController.instance;
    if (host.shellAttached) {
      if (id != null && id > 0) {
        unawaited(AIChatLastSessionStore.save(businessId, id));
      }
      host.open(sessionId: id);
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

  Future<void> sendPrompt(String raw) async {
    if (needsPlan) {
      openSubscription();
      return;
    }
    final text = raw.trim();
    if (text.isEmpty || sending) return;
    sending = true;
    lastError = null;
    _emit();
    _streamCancel?.cancel();
    _streamCancel = CancelToken();
    try {
      var sessionId = followSessionId != null && followSessionId! > 0
          ? followSessionId
          : null;
      if (sessionId == null) {
        final session = await _ai.createChatSession(businessId: businessId);
        sessionId = session.id;
        if (sessionId != null && followSessionId == 0) {
          followSessionId = sessionId;
        }
      }
      if (sessionId == null) {
        throw StateError(appL10n().aiPetSendFailed);
      }
      await AIChatLastSessionStore.save(businessId, sessionId);
      _liveSessionId = sessionId;
      _liveRunId = null;
      await for (final chunk in _ai.sendMessageStream(
        sessionId: sessionId,
        content: text,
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
      if (_alive) await refresh();
    }
  }

  bool _isStaleApprovalError(Object error, [AiPetActivityItem? item]) {
    final text = ErrorExtractor.userMessage(error).toLowerCase();
    final raw = '${error.toString()} $text'.toLowerCase();
    if (raw.contains('approval_not_found') ||
        raw.contains('run_not_resumable') ||
        raw.contains('stale_approval')) {
      return true;
    }
    final updated = item?.updatedAt;
    if (updated == null) return false;
    final age = DateTime.now().toUtc().difference(updated.toUtc());
    if (age < const Duration(hours: 2)) return false;
    return raw.contains('internal_server') ||
        raw.contains('internal server') ||
        raw.contains('خطای داخلی');
  }

  Future<void> approveFocused() async {
    if (needsPlan) {
      openSubscription();
      return;
    }
    final item = focused;
    if (item == null) {
      _toast(appL10n().aiPetApproveFailed);
      return;
    }
    sending = true;
    _emit();
    _streamCancel?.cancel();
    _streamCancel = CancelToken();
    _liveSessionId = item.sessionId;
    _liveRunId = item.runId;
    try {
      final runId = item.runId;
      final stream = (runId != null && runId.isNotEmpty)
          ? _ai.continueAgentRunStream(
              sessionId: item.sessionId,
              runId: runId,
              approveWrites: true,
              cancelToken: _streamCancel,
            )
          : _ai.sendMessageStream(
              sessionId: item.sessionId,
              content: '',
              approveWrites: true,
              silent: true,
              cancelToken: _streamCancel,
            );
      await for (final chunk in stream) {
        if (!_alive) return;
        if (chunk.runId != null && chunk.runId!.isNotEmpty) {
          _liveRunId = chunk.runId;
        }
        if (chunk.toolEvent != null) {
          AiDesktopSession.instance.handleToolEvent(chunk.toolEvent!);
        }
        if (chunk.error != null && chunk.error!.isNotEmpty) {
          if (_isStaleApprovalError(chunk.error!, item)) {
            lastError = null;
          } else {
            lastError = chunk.error;
            _toast(lastError);
          }
          break;
        }
        if (chunk.done) break;
      }
    } catch (e) {
      if (_isCancel(e) || _isStaleApprovalError(e, item)) {
        lastError = null;
      } else {
        lastError = ErrorExtractor.userMessage(e);
        _toast(lastError);
      }
    } finally {
      sending = false;
      _liveRunId = null;
      _liveSessionId = null;
      _emit();
      if (_alive) await refresh();
    }
  }

  Future<void> continueFocused() async {
    if (needsPlan) {
      openSubscription();
      return;
    }
    final item = focused;
    if (item == null || item.runId == null || item.runId!.isEmpty) return;
    sending = true;
    _emit();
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
