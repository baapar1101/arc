import 'dart:async';

import 'package:flutter/services.dart';
import 'package:ion/l10n/generated/app_localizations.dart';
import 'package:ion/messenger/messenger_api.dart';
import 'package:ion/theme/ion_theme.dart';
import 'package:material_ui/material_ui.dart';
import 'package:qr_flutter/qr_flutter.dart';
import 'package:url_launcher/url_launcher.dart';

Future<void> showMessengerLinkDialog(
  BuildContext context, {
  required MessengerApi api,
  required String apiKey,
  required String languageCode,
  required MessengerLinkPromptStatus status,
  String? channel,
  bool promptMode = true,
}) {
  return showDialog<void>(
    context: context,
    barrierDismissible: false,
    builder: (ctx) => MessengerLinkDialog(
      api: api,
      apiKey: apiKey,
      languageCode: languageCode,
      status: status,
      channel: channel,
      promptMode: promptMode,
    ),
  );
}

class MessengerLinkDialog extends StatefulWidget {
  const MessengerLinkDialog({
    required this.api,
    required this.apiKey,
    required this.languageCode,
    required this.status,
    this.channel,
    this.promptMode = true,
    super.key,
  });

  final MessengerApi api;
  final String apiKey;
  final String languageCode;
  final MessengerLinkPromptStatus status;
  final String? channel;
  final bool promptMode;

  @override
  State<MessengerLinkDialog> createState() => _MessengerLinkDialogState();
}

class _MessengerLinkDialogState extends State<MessengerLinkDialog> {
  String? _channel;
  bool _connecting = false;
  bool _dontShowAgain = false;
  String? _token;
  String? _deepLink;
  DateTime? _expiresAt;
  int _remainingSeconds = 0;
  String? _error;
  Timer? _timer;
  Timer? _pollTimer;

  @override
  void initState() {
    super.initState();
    final channel = widget.channel;
    _channel = channel;
    if (channel != null && channel.isNotEmpty) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) unawaited(_startConnect(channel));
      });
    }
  }

  @override
  void dispose() {
    _timer?.cancel();
    _pollTimer?.cancel();
    super.dispose();
  }

  Future<void> _close({required bool dismissForever}) async {
    if (dismissForever || _dontShowAgain) {
      try {
        await widget.api.setPromptDismissed(
          apiKey: widget.apiKey,
          languageCode: widget.languageCode,
          dismissed: true,
        );
      } catch (_) {}
    }
    if (!mounted) return;
    Navigator.of(context).pop();
  }

  Future<void> _startConnect(String channel) async {
    setState(() {
      _connecting = true;
      _error = null;
      _channel = channel;
    });
    try {
      final session = await widget.api.createLink(
        apiKey: widget.apiKey,
        languageCode: widget.languageCode,
        channel: channel,
      );
      if (!mounted) return;
      setState(() {
        _token = session.linkToken;
        _deepLink = session.deepLink;
        _expiresAt = session.expiresAt;
        _remainingSeconds = session.expiresAt == null
            ? 0
            : session.expiresAt!.difference(DateTime.now().toUtc()).inSeconds;
        _connecting = false;
      });
      _startCountdown();
      _startPolling(channel);
      final link = session.deepLink;
      if (link != null && link.isNotEmpty) {
        unawaited(_openLink(link));
      }
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _connecting = false;
        _error = e.toString();
      });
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

  void _startPolling(String channel) {
    _pollTimer?.cancel();
    _pollTimer = Timer.periodic(const Duration(seconds: 4), (_) async {
      try {
        final linked = await widget.api.isLinked(
          apiKey: widget.apiKey,
          languageCode: widget.languageCode,
          channel: channel,
        );
        if (linked && mounted) {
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
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return AlertDialog(
      title: Text(l10n.messengerLinkPromptTitle),
      content: SizedBox(
        width: 420,
        child: SingleChildScrollView(
          child: _channel == null ? _choice(l10n) : _connect(l10n),
        ),
      ),
      actions: [
        if (widget.promptMode) ...[
          TextButton(
            onPressed: () => _close(dismissForever: false),
            child: Text(l10n.messengerLinkPromptLater),
          ),
          TextButton(
            onPressed: () => _close(dismissForever: true),
            child: Text(l10n.messengerLinkPromptDontShowAgain),
          ),
        ] else
          TextButton(
            onPressed: () => Navigator.of(context).pop(),
            child: Text(l10n.messengerLinkBack),
          ),
      ],
    );
  }

  Widget _choice(AppLocalizations l10n) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(l10n.messengerLinkPromptMessage, style: ionText(size: 14, height: 1.6)),
        const SizedBox(height: 16),
        if (widget.status.telegramConfigured)
          FilledButton(
            onPressed: _connecting ? null : () => _startConnect('telegram'),
            child: Text(l10n.messengerConnectTelegram),
          ),
        if (widget.status.telegramConfigured && widget.status.baleConfigured)
          const SizedBox(height: 8),
        if (widget.status.baleConfigured)
          FilledButton.tonal(
            onPressed: _connecting ? null : () => _startConnect('bale'),
            child: Text(l10n.messengerConnectBale),
          ),
        if (_connecting) ...[
          const SizedBox(height: 16),
          const Center(child: CircularProgressIndicator()),
        ],
        if (_error != null) ...[
          const SizedBox(height: 12),
          Text(_error!, style: ionText(size: 13)),
        ],
        if (widget.promptMode)
          CheckboxListTile(
            contentPadding: EdgeInsets.zero,
            value: _dontShowAgain,
            onChanged: (v) => setState(() => _dontShowAgain = v ?? false),
            title: Text(l10n.messengerLinkPromptDontShowAgain),
            controlAffinity: ListTileControlAffinity.leading,
          ),
      ],
    );
  }

  Widget _connect(AppLocalizations l10n) {
    final token = _token ?? '';
    final instructions = _channel == 'bale'
        ? l10n.messengerBaleLinkInstructions(token)
        : l10n.messengerTelegramLinkInstructions(token);
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(instructions, style: ionText(size: 14, height: 1.6)),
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
              OutlinedButton(
                onPressed: () => _copy(_deepLink!),
                child: Text(l10n.messengerCopyLink),
              ),
              FilledButton(
                onPressed: () => _openLink(_deepLink!),
                child: Text(l10n.messengerOpenBot),
              ),
            ],
          ),
        ],
        const SizedBox(height: 12),
        Text(
          _remainingSeconds <= 0
              ? l10n.messengerLinkExpired
              : l10n.messengerLinkWaiting,
          style: ionText(size: 13),
        ),
        if (_remainingSeconds <= 0)
          OutlinedButton(
            onPressed: _connecting ? null : () => _startConnect(_channel!),
            child: Text(l10n.messengerLinkNewLink),
          ),
        if (widget.channel == null)
          TextButton(
            onPressed: () {
              _pollTimer?.cancel();
              _timer?.cancel();
              setState(() {
                _channel = null;
                _token = null;
                _deepLink = null;
                _expiresAt = null;
              });
            },
            child: Text(l10n.messengerLinkBack),
          ),
      ],
    );
  }
}
