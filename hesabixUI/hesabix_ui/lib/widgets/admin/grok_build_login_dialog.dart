import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/services/ai_service.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';

/// Shows the Grok Build login link and waits until the admin finishes it.
Future<bool> showGrokBuildLoginDialog(BuildContext context) async {
  final completed = await showDialog<bool>(
    context: context,
    barrierDismissible: false,
    builder: (context) => const _GrokBuildLoginDialog(),
  );
  return completed == true;
}

class _GrokBuildLoginDialog extends StatefulWidget {
  const _GrokBuildLoginDialog();

  @override
  State<_GrokBuildLoginDialog> createState() => _GrokBuildLoginDialogState();
}

class _GrokBuildLoginDialogState extends State<_GrokBuildLoginDialog> {
  final AIService _ai = AIService(ApiClient());
  Timer? _poll;
  String? _url;
  String _status = 'pending';
  String? _error;
  String? _session;
  bool _closed = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _poll?.cancel();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final data = await _ai.grokBuildLoginStatus();
      if (!mounted) return;
      final session = data['session']?.toString();
      final status = data['status']?.toString() ?? 'idle';
      setState(() {
        _session = session;
        _status = status;
        _url = data['login_url']?.toString();
        _error = data['error']?.toString();
      });
      if (session == 'valid' && status != 'pending') return;
      if (status == 'pending' && _url != null) {
        _poll ??= Timer.periodic(const Duration(seconds: 2), (_) => _refresh());
        return;
      }
      await _start();
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _status = 'failed';
        _error = ErrorExtractor.forContext(e, context);
      });
    }
  }

  Future<void> _start() async {
    try {
      final data = await _ai.startGrokBuildLogin();
      if (!mounted) return;
      setState(() {
        _url = data['login_url']?.toString();
        _status = data['status']?.toString() ?? 'pending';
        _error = data['error']?.toString();
      });
      _poll ??= Timer.periodic(const Duration(seconds: 2), (_) => _refresh());
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _status = 'failed';
        _error = ErrorExtractor.forContext(e, context);
      });
    }
  }

  Future<void> _refresh() async {
    try {
      final data = await _ai.grokBuildLoginStatus();
      if (!mounted) return;
      final status = data['status']?.toString() ?? 'pending';
      setState(() {
        _url = data['login_url']?.toString() ?? _url;
        _status = status;
        _error = data['error']?.toString();
      });
      if (status == 'completed' || status == 'failed') {
        _poll?.cancel();
      }
      if (status == 'completed' && !_closed) {
        _closed = true;
        Navigator.pop(context, true);
      }
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = ErrorExtractor.forContext(e, context));
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = appL10n();
    final url = _url;
    return AlertDialog(
      title: Text(l10n.grokBuildLoginTitle),
      content: SizedBox(
        width: 480,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (_session == 'valid' && _status != 'pending' && url == null)
              Text(l10n.grokBuildSessionKept)
            else ...[
              Text(l10n.grokBuildLoginHelp),
              const SizedBox(height: 12),
              if (url == null)
                const LinearProgressIndicator()
              else
                SelectableText(url),
            ],
            if (_status == 'pending' && url != null) ...[
              const SizedBox(height: 12),
              const LinearProgressIndicator(),
              const SizedBox(height: 8),
              Text(l10n.grokBuildLoginWaiting),
            ],
            if (_error != null && _error!.isNotEmpty) ...[
              const SizedBox(height: 12),
              Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
            ],
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context, false),
          child: Text(l10n.aiVoiceAdminCancel),
        ),
        if (_session == 'valid' && _status != 'pending')
          TextButton(
            onPressed: _start,
            child: Text(l10n.grokBuildLoginAgain),
          ),
        if (url != null)
          OutlinedButton.icon(
            onPressed: () async {
              await Clipboard.setData(ClipboardData(text: url));
              if (!context.mounted) return;
              ScaffoldMessenger.of(context).showSnackBar(
                SnackBar(content: Text(l10n.grokBuildLoginCopied)),
              );
            },
            icon: const Icon(Icons.copy),
            label: Text(l10n.grokBuildLoginCopy),
          ),
      ],
    );
  }
}
