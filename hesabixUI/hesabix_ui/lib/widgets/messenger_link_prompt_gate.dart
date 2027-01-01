import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../core/api_client.dart';
import '../core/auth_store.dart';
import '../core/biometric_lock_controller.dart';
import '../main.dart' show navigatorKey;
import '../services/messenger_link_prompt_service.dart';
import 'messenger_link_prompt_dialog.dart';

/// Shows the messenger-link dialog once per app open when the user is linked to neither bot.
class MessengerLinkPromptGate extends StatefulWidget {
  const MessengerLinkPromptGate({
    super.key,
    required this.authStore,
    required this.lockController,
    required this.child,
  });

  final AuthStore authStore;
  final BiometricLockController lockController;
  final Widget child;

  @override
  State<MessengerLinkPromptGate> createState() => _MessengerLinkPromptGateState();
}

class _MessengerLinkPromptGateState extends State<MessengerLinkPromptGate> {
  bool _shownThisOpen = false;
  bool _checking = false;
  bool _dialogOpen = false;

  bool get _hasApiKey =>
      widget.authStore.apiKey != null && widget.authStore.apiKey!.isNotEmpty;

  @override
  void initState() {
    super.initState();
    widget.authStore.addListener(_onChanged);
    widget.lockController.addListener(_onChanged);
    WidgetsBinding.instance.addPostFrameCallback((_) => _maybeShow());
  }

  @override
  void dispose() {
    widget.authStore.removeListener(_onChanged);
    widget.lockController.removeListener(_onChanged);
    super.dispose();
  }

  void _onChanged() {
    if (!_hasApiKey) {
      _shownThisOpen = false;
      return;
    }
    unawaited(_maybeShow());
  }

  Future<void> _maybeShow() async {
    if (!mounted || _checking || _dialogOpen || _shownThisOpen) return;
    if (!_hasApiKey) return;
    if (widget.authStore.deferLoginRedirect) return;
    if (widget.lockController.isLocked) return;

    _checking = true;
    try {
      final status = await MessengerLinkPromptService(ApiClient()).getStatus();
      if (!mounted || !status.shouldPrompt) {
        _shownThisOpen = true;
        return;
      }
      final navContext = navigatorKey.currentContext;
      if (navContext == null || !navContext.mounted) {
        Future<void>.delayed(const Duration(milliseconds: 250), _maybeShow);
        return;
      }
      _shownThisOpen = true;
      _dialogOpen = true;
      await showMessengerLinkPromptDialog(navContext, status: status);
    } catch (_) {
      // Keep the app usable if the prompt status cannot be loaded.
    } finally {
      _dialogOpen = false;
      _checking = false;
    }
  }

  @override
  Widget build(BuildContext context) => widget.child;
}
