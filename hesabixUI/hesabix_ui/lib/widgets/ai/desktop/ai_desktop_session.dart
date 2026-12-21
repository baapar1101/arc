import 'dart:async';

import 'package:flutter/widgets.dart';
import 'package:hesabix_ui/models/ai_stream_event.dart';
import 'package:hesabix_ui/models/ai_ui_coach_plan.dart';

import 'ai_chat_host.dart';
import 'ai_ui_registry.dart';

/// وضعیت مربی دسکتاپ — مستقل از صفحه چت تا با عوض شدن مسیر قطع نشود.
class AiDesktopSession extends ChangeNotifier {
  AiDesktopSession._();
  static final AiDesktopSession instance = AiDesktopSession._();

  bool running = false;
  bool stopping = false;
  AiUiCoachPlan? plan;
  AiUiCoachStep? currentStep;
  String? highlightId;
  String? callout;
  int stepIndex = 0;

  Future<void> Function(String relativePath)? _navigate;
  Future<void> Function(String targetId)? _openMenu;
  final List<Future<void> Function()> _stopHandlers = [];

  int _runToken = 0;

  void bindShell({
    required Future<void> Function(String relativePath) navigate,
    required Future<void> Function(String targetId) openMenu,
  }) {
    _navigate = navigate;
    _openMenu = openMenu;
  }

  void unbindShell() {
    _navigate = null;
    _openMenu = null;
  }

  VoidCallback registerStopHandler(Future<void> Function() handler) {
    _stopHandlers.add(handler);
    return () => _stopHandlers.remove(handler);
  }

  void handleToolEvent(AIStreamToolEvent event) {
    if (!event.isEnd || event.uiCoach == null) return;
    unawaited(start(event.uiCoach!));
  }

  Future<void> start(AiUiCoachPlan next) async {
    if (next.isEmpty) return;
    _runToken++;
    final token = _runToken;
    running = true;
    stopping = false;
    plan = next;
    stepIndex = 0;
    currentStep = null;
    highlightId = null;
    callout = next.message;
    notifyListeners();
    AiChatHostController.instance.dockForDesktopWork();
    try {
      for (var i = 0; i < next.steps.length; i++) {
        if (token != _runToken || stopping) break;
        final step = next.steps[i];
        if (i > 0 &&
            step.action == 'highlight' &&
            next.steps[i - 1].action == 'highlight' &&
            next.steps[i - 1].targetId == step.targetId) {
          continue;
        }
        stepIndex = i;
        currentStep = step;
        callout = (step.message != null && step.message!.trim().isNotEmpty)
            ? step.message
            : next.message;
        notifyListeners();
        final found = await _runStep(step);
        if (token != _runToken || stopping) break;
        final dwell = _dwellFor(step, found: found);
        if (dwell > Duration.zero) {
          await Future<void>.delayed(dwell);
        }
      }
    } finally {
      if (token == _runToken) {
        running = false;
        stopping = false;
        currentStep = null;
        notifyListeners();
        AiChatHostController.instance.clearDesktopWork();
        Future<void>.delayed(const Duration(milliseconds: 2400), () {
          if (_runToken != token || running) return;
          highlightId = null;
          callout = null;
          plan = null;
          notifyListeners();
        });
      }
    }
  }

  Duration _dwellFor(AiUiCoachStep step, {required bool found}) {
    if (step.action == 'annotate') {
      return found
          ? const Duration(milliseconds: 2800)
          : const Duration(milliseconds: 200);
    }
    if (step.action == 'highlight') {
      return found
          ? const Duration(milliseconds: 1600)
          : const Duration(milliseconds: 200);
    }
    return const Duration(milliseconds: 280);
  }

  Future<bool> _runStep(AiUiCoachStep step) async {
    switch (step.action) {
      case 'open_menu':
        await _openMenu?.call(step.targetId);
        highlightId = step.targetId;
        notifyListeners();
        await Future<void>.delayed(const Duration(milliseconds: 220));
        return AiUiRegistry.instance.isMounted(step.targetId);
      case 'navigate':
        final path = (step.path ?? '').trim();
        if (path.isEmpty) return false;
        await _navigate?.call(path);
        await WidgetsBinding.instance.endOfFrame;
        return _waitForTarget(step.targetId);
      case 'highlight':
      case 'annotate':
        highlightId = step.targetId;
        notifyListeners();
        return _waitForTarget(step.targetId);
      default:
        return true;
    }
  }

  Future<bool> _waitForTarget(String id) async {
    if (id.trim().isEmpty) return true;
    for (var i = 0; i < 24; i++) {
      if (stopping) return false;
      if (AiUiRegistry.instance.isMounted(id)) {
        final ctx = AiUiRegistry.instance.contextFor(id);
        if (ctx != null && ctx.mounted) {
          try {
            await Scrollable.ensureVisible(
              ctx,
              alignment: 0.25,
              duration: const Duration(milliseconds: 280),
              curve: Curves.easeOut,
            );
          } catch (_) {}
        }
        return true;
      }
      await Future<void>.delayed(const Duration(milliseconds: 120));
    }
    return false;
  }

  Future<void> stopByUser() async {
    if (!running && !AiChatHostController.instance.busyKeepAlive) {
      await _invokeStopHandlers();
      return;
    }
    stopping = true;
    _runToken++;
    running = false;
    highlightId = null;
    callout = null;
    currentStep = null;
    plan = null;
    notifyListeners();
    AiChatHostController.instance.clearDesktopWork();
    await _invokeStopHandlers();
  }

  Future<void> _invokeStopHandlers() async {
    final handlers = List<Future<void> Function()>.from(_stopHandlers);
    for (final handler in handlers) {
      try {
        await handler();
      } catch (_) {}
    }
  }
}
