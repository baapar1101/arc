import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:flutter/services.dart';
import 'package:hesabix_ui/config/app_config.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'admin_compact_scaffold.dart';

/// دیالوگ سه‌حالته: توکن بازیابی، رمز انتخابی مدیر، رمز تصادفی.
Future<void> showAdminUserPasswordDialog(
  BuildContext context, {
  required Map<String, dynamic> user,
  VoidCallback? onSuccess,
}) async {
  await showDialog<void>(
    context: context,
    builder: (ctx) => _AdminUserPasswordDialog(user: user, onSuccess: onSuccess),
  );
}

int? _parseUserId(Map<String, dynamic> u) {
  final v = u['id'];
  if (v is int) return v;
  if (v is num) return v.toInt();
  return null;
}

/// الویت: `reset_link` از بک‌اند → ساخت از `token` (یا در نهایت نمایش توکن خام)
String? _resolvePasswordResetDisplayUrl(Map<String, dynamic>? data) {
  if (data == null) return null;
  final link = data['reset_link'] as String?;
  if (link != null && link.isNotEmpty) return link;
  final token = data['token'] as String?;
  if (token == null || token.isEmpty) return null;
  return AppConfig.buildPasswordResetUrl(token) ?? token;
}

class _AdminUserPasswordDialog extends StatefulWidget {
  const _AdminUserPasswordDialog({required this.user, this.onSuccess});

  final Map<String, dynamic> user;
  final VoidCallback? onSuccess;

  @override
  State<_AdminUserPasswordDialog> createState() => _AdminUserPasswordDialogState();
}

class _AdminUserPasswordDialogState extends State<_AdminUserPasswordDialog>
    with SingleTickerProviderStateMixin {
  late TabController _tabController;
  final _api = ApiClient();
  final _pass1 = TextEditingController();
  final _pass2 = TextEditingController();
  final _formKey = GlobalKey<FormState>();
  bool _sendNotification = true;
  bool _loading = false;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 3, vsync: this);
  }

  @override
  void dispose() {
    _tabController.dispose();
    _pass1.dispose();
    _pass2.dispose();
    super.dispose();
  }

  String get _displayName {
    final map = widget.user;
    final name = (map['full_name'] as String?) ??
        '${map['first_name'] ?? ''} ${map['last_name'] ?? ''}'.trim();
    if (name.isNotEmpty) return name;
    return AppLocalizations.of(context).user;
  }

  void _msg(String m, {bool err = false}) {
    if (!context.mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(m),
        backgroundColor: err ? Theme.of(context).colorScheme.error : null,
      ),
    );
  }

  String _err(Object e) => ErrorExtractor.userMessage(e);

  Future<void> _resetToken() async {
    final id = _parseUserId(widget.user);
    if (id == null) return;
    setState(() => _loading = true);
    try {
      final res = await _api.post<Map<String, dynamic>>(
        '/api/v1/users/$id/reset-password',
        query: {'send_notification': _sendNotification},
      );
      if (res.statusCode == 200) {
        final data = res.data?['data'] as Map<String, dynamic>?;
        if (!mounted) return;
        final displayUrl = _resolvePasswordResetDisplayUrl(data);
        if (displayUrl != null && displayUrl.isNotEmpty) {
          if (!context.mounted) return;
          await _showResultDialog(
            context,
            title: AppLocalizations.of(context).aAdminUserPasswordDialogPasswordResetLink,
            body: displayUrl,
            hint: AppLocalizations.of(context).aAdminUserPasswordDialogCopyThisLinkAndSendIt,
          );
        } else {
          if (!mounted) return;
          _msg(
            _sendNotification
                ? AppLocalizations.of(context).aAdminUserPasswordDialogTheTokenWasSavedIfNotifications
                : AppLocalizations.of(context).aAdminUserPasswordDialogTheResetTokenWasSavedConfigure,
          );
        }
        if (!mounted) return;
        widget.onSuccess?.call();
        if (!context.mounted) return;
        Navigator.of(context).pop();
        return;
      }
    } catch (e) {
      _msg('${AppLocalizations.of(context).error}: ${_err(e)}', err: true);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _setDirect() async {
    if (!_formKey.currentState!.validate()) return;
    final id = _parseUserId(widget.user);
    if (id == null) return;
    setState(() => _loading = true);
    try {
      final res = await _api.post<Map<String, dynamic>>(
        '/api/v1/users/$id/set-password',
        data: {
          'mode': 'direct',
          'new_password': _pass1.text,
          'confirm_password': _pass2.text,
        },
      );
      if (res.statusCode == 200) {
        if (!mounted) return;
        widget.onSuccess?.call();
        if (!mounted) return;
        _msg(AppLocalizations.of(context).aAdminUserPasswordDialogPasswordSaved);
        _pass1.clear();
        _pass2.clear();
        if (!context.mounted) return;
        Navigator.of(context).pop();
        return;
      }
    } catch (e) {
      _msg('${AppLocalizations.of(context).error}: ${_err(e)}', err: true);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _setRandom() async {
    final id = _parseUserId(widget.user);
    if (id == null) return;
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: Text(AppLocalizations.of(context).aAdminUserPasswordDialogGenerateARandomPassword),
        content: Text(AppLocalizations.of(context).aAdminUserPasswordDialogAStrongPasswordIsCreatedAnd),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, false), child: Text(AppLocalizations.of(context).cancel)),
          FilledButton(onPressed: () => Navigator.pop(c, true), child: Text(AppLocalizations.of(context).businessConfirmation)),
        ],
      ),
    );
    if (ok != true) return;
    setState(() => _loading = true);
    try {
      final res = await _api.post<Map<String, dynamic>>(
        '/api/v1/users/$id/set-password',
        data: {'mode': 'random'},
      );
      if (res.statusCode == 200) {
        final data = res.data?['data'] as Map<String, dynamic>?;
        final plain = data?['plain_password'] as String?;
        if (!mounted) return;
        if (plain != null && plain.isNotEmpty) {
          if (!context.mounted) return;
          await _showResultDialog(
            context,
            title: AppLocalizations.of(context).aAdminUserPasswordDialogOneTimePassword,
            body: plain,
          );
        } else {
          if (!mounted) return;
          _msg(AppLocalizations.of(context).aAdminUserPasswordDialogAPasswordWasGeneratedButIt);
        }
        if (!mounted) return;
        widget.onSuccess?.call();
        if (!context.mounted) return;
        Navigator.of(context).pop();
        return;
      }
    } catch (e) {
      _msg('${AppLocalizations.of(context).error}: ${_err(e)}', err: true);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return AlertDialog(
      title: Text('${AppLocalizations.of(context).aAdminUserPasswordDialogPassword}: $_displayName'),
      content: SizedBox(
        width: 400,
        child: Form(
          key: _formKey,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TabBar(
                controller: _tabController,
                labelStyle: const TextStyle(fontSize: 12),
                tabs: [
                  Tab(text: AppLocalizations.of(context).businessesHubRestore),
                  Tab(text: AppLocalizations.of(context).crmNotesVisibilityShortShared),
                  Tab(text: AppLocalizations.of(context).repairShopRandom),
                ],
              ),
              const SizedBox(height: 12),
              SizedBox(
                height: 220,
                child: TabBarView(
                  controller: _tabController,
                  children: [
                    _TokenTab(
                      sendNotification: _sendNotification,
                      onChanged: (v) => setState(() => _sendNotification = v),
                      loading: _loading,
                      onSubmit: _resetToken,
                    ),
                    _DirectTab(
                      pass1: _pass1,
                      pass2: _pass2,
                      loading: _loading,
                      onSubmit: _setDirect,
                    ),
                    _RandomTab(loading: _loading, onSubmit: _setRandom, theme: theme),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: _loading ? null : () => Navigator.of(context).pop(),
          child: Text(AppLocalizations.of(context).close),
        ),
      ],
    );
  }
}

class _TokenTab extends StatelessWidget {
  const _TokenTab({
    required this.sendNotification,
    required this.onChanged,
    required this.loading,
    required this.onSubmit,
  });
  final bool sendNotification;
  final ValueChanged<bool> onChanged;
  final bool loading;
  final VoidCallback onSubmit;

  @override
  Widget build(BuildContext context) {
    return ListView(
      children: [
        Text(
          AppLocalizations.of(context).aAdminUserPasswordDialogTheTokenIsSavedOnThe,
          style: const TextStyle(fontSize: 12),
        ),
        SwitchListTile(
          dense: true,
          contentPadding: EdgeInsets.zero,
          value: sendNotification,
          onChanged: loading ? null : onChanged,
          title: Text(AppLocalizations.of(context).aAdminUserPasswordDialogNotifyTheUser, style: const TextStyle(fontSize: 13)),
        ),
        const SizedBox(height: 8),
        FilledButton(
          onPressed: loading ? null : onSubmit,
          child: loading
              ? const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2))
              : Text(AppLocalizations.of(context).aAdminUserPasswordDialogCreateResetToken),
        ),
      ],
    );
  }
}

class _DirectTab extends StatelessWidget {
  const _DirectTab({
    required this.pass1,
    required this.pass2,
    required this.loading,
    required this.onSubmit,
  });
  final TextEditingController pass1;
  final TextEditingController pass2;
  final bool loading;
  final VoidCallback onSubmit;

  @override
  Widget build(BuildContext context) {
    return ListView(
      children: [
        TextFormField(
          controller: pass1,
          obscureText: true,
          decoration: InputDecoration(
            isDense: true,
            labelText: AppLocalizations.of(context).aAdminUserPasswordDialogNewPassword,
            border: const OutlineInputBorder(),
          ),
          validator: (v) {
            if (v == null || v.length < 8) {
              return AppLocalizations.of(context).aAdminUserPasswordDialogAtLeast8Characters;
            }
            return null;
          },
        ),
        const SizedBox(height: 8),
        TextFormField(
          controller: pass2,
          obscureText: true,
          decoration: InputDecoration(
            isDense: true,
            labelText: AppLocalizations.of(context).aAdminUserPasswordDialogRepeatPassword,
            border: const OutlineInputBorder(),
          ),
          validator: (v) {
            if (v != pass1.text) {
              return AppLocalizations.of(context).aAdminUserPasswordDialogThePasswordsDoNotMatch;
            }
            return null;
          },
        ),
        const SizedBox(height: 8),
        FilledButton(
          onPressed: loading ? null : onSubmit,
          child: loading
              ? const SizedBox(
                  width: 22,
                  height: 22,
                  child: CircularProgressIndicator(strokeWidth: 2),
                )
              : Text(AppLocalizations.of(context).aAdminUserPasswordDialogSavePassword),
        ),
      ],
    );
  }
}

class _RandomTab extends StatelessWidget {
  const _RandomTab({
    required this.loading,
    required this.onSubmit,
    required this.theme,
  });
  final bool loading;
  final VoidCallback onSubmit;
  final ThemeData theme;

  @override
  Widget build(BuildContext context) {
    return ListView(
      children: [
        Text(
          AppLocalizations.of(context).aAdminUserPasswordDialogASecurePasswordIsCreatedAnd,
          style: theme.textTheme.bodySmall,
        ),
        const SizedBox(height: 12),
        FilledButton.tonal(
          onPressed: loading ? null : onSubmit,
          child: loading
              ? const SizedBox(
                  width: 22,
                  height: 22,
                  child: CircularProgressIndicator(strokeWidth: 2),
                )
              : Text(AppLocalizations.of(context).aAdminUserPasswordDialogGenerateAndSaveARandomPassword),
        ),
      ],
    );
  }
}

Future<void> _showResultDialog(
  BuildContext context, {
  required String title,
  required String body,
  String? hint,
}) async {
  await showDialog<void>(
    context: context,
    builder: (c) => AlertDialog(
      title: Text(title),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (hint != null) ...[
              Text(hint, style: Theme.of(c).textTheme.bodySmall),
              const SizedBox(height: 12),
            ],
            SelectableText(
              body,
              style: const TextStyle(
                fontFamily: 'monospace',
                fontSize: 14,
                height: 1.4,
              ),
            ),
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: () {
            final messenger = ScaffoldMessenger.maybeOf(context);
            Clipboard.setData(ClipboardData(text: body));
            Navigator.pop(c);
            messenger?.showSnackBar(
              SnackBar(content: Text(AppLocalizations.of(context).aAdminUserPasswordDialogCopied)),
            );
          },
          child: Text(AppLocalizations.of(context).workflowCopy),
        ),
        TextButton(onPressed: () => Navigator.pop(c), child: Text(AppLocalizations.of(context).close)),
      ],
    ),
  );
}

