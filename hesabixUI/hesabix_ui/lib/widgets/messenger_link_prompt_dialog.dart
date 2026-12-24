import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:qr_flutter/qr_flutter.dart';
import 'package:url_launcher/url_launcher.dart';

import '../core/api_client.dart';
import '../services/bale_integration_service.dart';
import '../services/messenger_link_prompt_service.dart';
import '../services/telegram_integration_service.dart';
import '../utils/error_extractor.dart';

enum _MessengerKind { telegram, bale }

Future<void> showMessengerLinkPromptDialog(
  BuildContext context, {
  required MessengerLinkPromptStatus status,
}) {
  return showDialog<void>(
    context: context,
    barrierDismissible: false,
    builder: (ctx) => MessengerLinkPromptDialog(status: status),
  );
}

class MessengerLinkPromptDialog extends StatefulWidget {
  const MessengerLinkPromptDialog({super.key, required this.status});

  final MessengerLinkPromptStatus status;

  @override
  State<MessengerLinkPromptDialog> createState() =>
      _MessengerLinkPromptDialogState();
}

class _MessengerLinkPromptDialogState extends State<MessengerLinkPromptDialog> {
  final _telegram = TelegramIntegrationService(ApiClient());
  final _bale = BaleIntegrationService(ApiClient());
  final _prompt = MessengerLinkPromptService(ApiClient());

  _MessengerKind? _active;
  bool _connecting = false;
  bool _polling = false;
  bool _dontShowAgain = false;
  String? _token;
  String? _deepLink;
  DateTime? _expiresAt;
  int _remainingSeconds = 0;
  String? _error;
  Timer? _timer;
  Timer? _pollTimer;

  @override
  void dispose() {
    _timer?.cancel();
    _pollTimer?.cancel();
    super.dispose();
  }

  AppLocalizations get _t => AppLocalizations.of(context);

  Future<void> _close({required bool dismissForever}) async {
    if (dismissForever || _dontShowAgain) {
      try {
        await _prompt.setDismissed(true);
      } catch (_) {}
    }
    if (!mounted) return;
    Navigator.of(context).pop();
  }

  Future<void> _startConnect(_MessengerKind kind) async {
    setState(() {
      _connecting = true;
      _error = null;
      _active = kind;
    });
    try {
      final data = kind == _MessengerKind.telegram
          ? await _telegram.createLink()
          : await _bale.createLink();
      if (!mounted) return;
      final expires = _parseExpires(data['expires_at']?.toString());
      setState(() {
        _token = data['link_token']?.toString();
        _deepLink = data['deep_link']?.toString();
        _expiresAt = expires;
        _remainingSeconds = expires == null
            ? 0
            : expires.difference(DateTime.now().toUtc()).inSeconds;
        _connecting = false;
      });
      _startCountdown();
      _startPolling(kind);
      final link = _deepLink;
      if (link != null && link.isNotEmpty) {
        unawaited(_openLink(link));
      }
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _connecting = false;
        _error = ErrorExtractor.forContext(e, context);
      });
    }
  }

  DateTime? _parseExpires(String? raw) {
    if (raw == null || raw.trim().isEmpty) return null;
    var text = raw.trim();
    final hasZone = text.endsWith('Z') ||
        RegExp(r'[+-]\d{2}:?\d{2}$').hasMatch(text);
    if (!hasZone) text = '${text}Z';
    try {
      return DateTime.parse(text).toUtc();
    } catch (_) {
      return DateTime.now().toUtc().add(const Duration(minutes: 10));
    }
  }

  void _startCountdown() {
    _timer?.cancel();
    _timer = Timer.periodic(const Duration(seconds: 1), (timer) {
      final expires = _expiresAt;
      if (expires == null) return;
      final left = expires.difference(DateTime.now().toUtc()).inSeconds;
      if (!mounted) {
        timer.cancel();
        return;
      }
      setState(() => _remainingSeconds = left);
      if (left <= 0) {
        timer.cancel();
        _pollTimer?.cancel();
      }
    });
  }

  void _startPolling(_MessengerKind kind) {
    _pollTimer?.cancel();
    _polling = true;
    _pollTimer = Timer.periodic(const Duration(seconds: 4), (_) async {
      if (!_polling || !mounted) return;
      try {
        final status = kind == _MessengerKind.telegram
            ? await _telegram.getStatus()
            : await _bale.getStatus();
        if (status['linked'] == true && mounted) {
          _polling = false;
          _pollTimer?.cancel();
          _timer?.cancel();
          Navigator.of(context).pop();
        }
      } catch (_) {}
    });
  }

  Future<void> _openLink(String link) async {
    final uri = Uri.tryParse(link);
    if (uri == null) return;
    try {
      await launchUrl(uri, mode: LaunchMode.externalApplication);
    } catch (_) {}
  }

  Future<void> _copy(String value) async {
    await Clipboard.setData(ClipboardData(text: value));
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(_t.copied)),
    );
  }

  @override
  Widget build(BuildContext context) {
    final t = _t;
    final theme = Theme.of(context);
    return AlertDialog(
      title: Text(t.messengerLinkPromptTitle),
      content: SizedBox(
        width: 420,
        child: SingleChildScrollView(
          child: _active == null ? _buildChoice(t, theme) : _buildConnect(t, theme),
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => _close(dismissForever: false),
          child: Text(t.messengerLinkPromptLater),
        ),
        TextButton(
          onPressed: () => _close(dismissForever: true),
          child: Text(t.messengerLinkPromptDontShowAgain),
        ),
      ],
    );
  }

  Widget _buildChoice(AppLocalizations t, ThemeData theme) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(t.messengerLinkPromptMessage),
        const SizedBox(height: 16),
        if (widget.status.telegramConfigured)
          FilledButton.icon(
            onPressed: _connecting
                ? null
                : () => _startConnect(_MessengerKind.telegram),
            icon: const Icon(Icons.telegram),
            label: Text(t.notificationsTelegramConnectButton),
          ),
        if (widget.status.telegramConfigured && widget.status.baleConfigured)
          const SizedBox(height: 8),
        if (widget.status.baleConfigured)
          FilledButton.tonalIcon(
            onPressed:
                _connecting ? null : () => _startConnect(_MessengerKind.bale),
            icon: const Icon(Icons.chat_bubble_outline),
            label: Text(t.notificationsBaleConnectButton),
          ),
        if (_connecting) ...[
          const SizedBox(height: 16),
          const Center(child: CircularProgressIndicator()),
        ],
        if (_error != null) ...[
          const SizedBox(height: 12),
          Text(_error!, style: TextStyle(color: theme.colorScheme.error)),
        ],
        const SizedBox(height: 8),
        CheckboxListTile(
          contentPadding: EdgeInsets.zero,
          value: _dontShowAgain,
          onChanged: (v) => setState(() => _dontShowAgain = v ?? false),
          title: Text(t.messengerLinkPromptDontShowAgain),
          controlAffinity: ListTileControlAffinity.leading,
        ),
      ],
    );
  }

  Widget _buildConnect(AppLocalizations t, ThemeData theme) {
    final isTelegram = _active == _MessengerKind.telegram;
    final instructions = isTelegram
        ? t.notificationsTelegramLinkInstructions(_token ?? '')
        : t.notificationsBaleLinkInstructions(_token ?? '');
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(instructions),
        if (_deepLink != null && _deepLink!.isNotEmpty) ...[
          const SizedBox(height: 12),
          Center(
            child: QrImageView(
              data: _deepLink!,
              version: QrVersions.auto,
              size: 168,
              backgroundColor: Colors.white,
            ),
          ),
          const SizedBox(height: 8),
          SelectableText(_deepLink!, textAlign: TextAlign.center),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            alignment: WrapAlignment.center,
            children: [
              OutlinedButton.icon(
                onPressed: () => _copy(_deepLink!),
                icon: const Icon(Icons.copy_all_outlined, size: 16),
                label: Text(t.copyLink),
              ),
              FilledButton.icon(
                onPressed: () => _openLink(_deepLink!),
                icon: const Icon(Icons.open_in_new, size: 16),
                label: Text(t.messengerLinkPromptOpenBot),
              ),
            ],
          ),
        ],
        const SizedBox(height: 12),
        Text(
          _remainingSeconds <= 0
              ? (isTelegram
                  ? t.notificationsTelegramLinkExpired
                  : t.notificationsBaleLinkExpired)
              : t.messengerLinkPromptWaiting,
          style: theme.textTheme.bodySmall,
        ),
        if (_remainingSeconds <= 0) ...[
          const SizedBox(height: 8),
          OutlinedButton(
            onPressed: _connecting ? null : () => _startConnect(_active!),
            child: Text(t.messengerLinkPromptNewLink),
          ),
        ],
        TextButton(
          onPressed: () {
            _pollTimer?.cancel();
            _timer?.cancel();
            setState(() {
              _active = null;
              _token = null;
              _deepLink = null;
              _expiresAt = null;
              _polling = false;
            });
          },
          child: Text(t.messengerLinkPromptBack),
        ),
      ],
    );
  }
}
