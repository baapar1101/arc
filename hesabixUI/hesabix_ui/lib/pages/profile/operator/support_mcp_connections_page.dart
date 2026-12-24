import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/core/calendar_controller.dart';
import 'package:hesabix_ui/core/date_utils.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/pages/admin/admin_compact_scaffold.dart';
import 'package:hesabix_ui/services/ai_mcp_connections_service.dart';
import 'package:hesabix_ui/services/support_mcp_connections_service.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';

class SupportMcpConnectionsPage extends StatefulWidget {
  final CalendarController? calendarController;

  const SupportMcpConnectionsPage({
    super.key,
    this.calendarController,
  });

  @override
  State<SupportMcpConnectionsPage> createState() => _SupportMcpConnectionsPageState();
}

class _SupportMcpConnectionsPageState extends State<SupportMcpConnectionsPage> {
  late final SupportMcpConnectionsService _service;
  bool _loading = true;
  bool _busy = false;
  String? _error;
  SupportMcpConnectionsList? _data;

  @override
  void initState() {
    super.initState();
    _service = SupportMcpConnectionsService(ApiClient());
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) _load();
    });
  }

  bool get _jalali => widget.calendarController?.isJalali ?? true;

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final data = await _service.listConnections();
      if (!mounted) return;
      setState(() {
        _data = data;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = ErrorExtractor.forContext(e, context);
        _loading = false;
      });
    }
  }

  String _formatWhen(String? raw) {
    final parsed = DateTime.tryParse(raw ?? '');
    if (parsed == null) return '';
    return HesabixDateUtils.formatForDisplay(parsed.toLocal(), _jalali);
  }

  String _clientLabel(AppLocalizations t, SupportMcpConnection item) {
    switch (item.clientKind) {
      case 'chatgpt':
        return t.aiMcpClientChatgpt;
      case 'claude':
        return t.aiMcpClientClaude;
      case 'cursor':
        return t.aiMcpClientCursor;
      case 'manual':
        return t.aiMcpClientManual;
      default:
        return item.clientName.isNotEmpty ? item.clientName : t.aiMcpClientOauth;
    }
  }

  String _statusLabel(AppLocalizations t, String status) {
    switch (status) {
      case 'expired':
        return t.aiMcpStatusExpired;
      case 'revoked':
        return t.aiMcpStatusRevoked;
      default:
        return t.aiMcpStatusActive;
    }
  }

  Color _statusColor(BuildContext context, String status) {
    final scheme = Theme.of(context).colorScheme;
    switch (status) {
      case 'expired':
        return scheme.tertiary;
      case 'revoked':
        return scheme.outline;
      default:
        return scheme.primary;
    }
  }

  Future<void> _copy(String value, String message) async {
    await Clipboard.setData(ClipboardData(text: value));
    if (!mounted) return;
    SnackBarHelper.showSuccess(context, message: message);
  }

  Future<void> _create() async {
    final t = appL10n();
    final nameController = TextEditingController(text: t.mcpDefaultSupportConnectionName);
    final name = await showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(t.aSupportMcpConnectionsPageNewConnection),
        content: TextField(
          controller: nameController,
          autofocus: true,
          decoration: InputDecoration(
            labelText: t.aSupportMcpConnectionsPageConnectionName,
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: Text(t.cancel)),
          FilledButton(
            onPressed: () => Navigator.pop(context, nameController.text.trim()),
            child: Text(t.aSupportMcpConnectionsPageNewConnection),
          ),
        ],
      ),
    );
    nameController.dispose();
    if (name == null || !mounted) return;
    setState(() => _busy = true);
    try {
      final created = await _service.createConnection(name: name.isEmpty ? null : name);
      if (!mounted) return;
      await showDialog<void>(
        context: context,
        barrierDismissible: false,
        builder: (context) => AlertDialog(
          title: Text(t.aSupportMcpConnectionsPageMcpConnectionToken),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(t.aSupportMcpConnectionsPageThisTokenIsShownOnlyOnce),
              const SizedBox(height: 12),
              Text(t.aSupportMcpConnectionsPageServerUrl, style: Theme.of(context).textTheme.labelLarge),
              const SizedBox(height: 4),
              SelectableText(created.serverUrl),
              const SizedBox(height: 12),
              Text(t.aSupportMcpConnectionsPageToken, style: Theme.of(context).textTheme.labelLarge),
              const SizedBox(height: 4),
              SelectableText(created.token),
            ],
          ),
          actions: [
            TextButton(
              onPressed: () => _copy(created.serverUrl, t.aiMcpUrlCopied),
              child: Text(t.aiMcpCopyUrl),
            ),
            TextButton(
              onPressed: () => _copy(created.token, t.aSupportMcpConnectionsPageTokenCopied),
              child: Text(t.telephonyCopyToken),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(context),
              child: Text(t.close),
            ),
          ],
        ),
      );
      await _load();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _revoke(SupportMcpConnection item) async {
    final t = appL10n();
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(t.aiMcpRevokeConfirmTitle),
        content: Text(t.aiMcpRevokeConfirmBody),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: Text(t.cancel)),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            style: FilledButton.styleFrom(backgroundColor: Theme.of(context).colorScheme.error),
            child: Text(t.aiMcpRevoke),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    setState(() => _busy = true);
    try {
      await _service.revoke(connectionId: item.id);
      if (!mounted) return;
      SnackBarHelper.showSuccess(context, message: t.aiMcpRevoked);
      await _load();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _revokeAll() async {
    final t = appL10n();
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(t.aiMcpRevokeAllConfirmTitle),
        content: Text(t.aSupportMcpConnectionsPageRevokeAllBody),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: Text(t.cancel)),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            style: FilledButton.styleFrom(backgroundColor: Theme.of(context).colorScheme.error),
            child: Text(t.aiMcpRevokeAll),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    setState(() => _busy = true);
    try {
      final count = await _service.revokeAll();
      if (!mounted) return;
      SnackBarHelper.showSuccess(context, message: t.aiMcpRevokeAllDone(count));
      await _load();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _edit(SupportMcpConnection item) async {
    final t = appL10n();
    if (item.status == 'revoked' || item.status == 'expired') {
      SnackBarHelper.showInfo(context, message: t.aiMcpCannotEditRevoked);
      return;
    }
    final saved = await showDialog<bool>(
      context: context,
      builder: (context) => _SupportMcpPermissionsDialog(service: _service, connection: item),
    );
    if (saved == true && mounted) {
      SnackBarHelper.showSuccess(context, message: t.aiMcpAccessSaved);
      await _load();
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final data = _data;
    final hasActive = data?.items.any((item) => item.status == 'active') ?? false;
    return AdminCompactScaffold(
      title: t.aSupportMcpConnectionsPageSupportMcp,
      subtitle: t.aSupportMcpConnectionsPageConnectAnAiAssistantToThe,
      backFallback: '/user/profile/operator',
      actions: [
        IconButton(
          tooltip: t.refresh,
          onPressed: _busy ? null : _load,
          icon: const Icon(Icons.refresh, size: 20),
        ),
        if (hasActive)
          IconButton(
            tooltip: t.aiMcpRevokeAll,
            onPressed: _busy ? null : _revokeAll,
            icon: const Icon(Icons.link_off, size: 20),
          ),
        IconButton(
          tooltip: t.aSupportMcpConnectionsPageNewConnection,
          onPressed: _busy ? null : _create,
          icon: const Icon(Icons.add, size: 20),
        ),
      ],
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Center(
                  child: Padding(
                    padding: const EdgeInsets.all(24),
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Text(_error!, textAlign: TextAlign.center),
                        const SizedBox(height: 16),
                        FilledButton(onPressed: _load, child: Text(t.retry)),
                      ],
                    ),
                  ),
                )
              : RefreshIndicator(
                  onRefresh: _load,
                  child: ListView(
                    physics: const AlwaysScrollableScrollPhysics(),
                    padding: const EdgeInsets.all(16),
                    children: [
                      Text(t.aSupportMcpConnectionsPageAddThisServerUrlAsA),
                      const SizedBox(height: 12),
                      if ((data?.serverUrl ?? '').isNotEmpty)
                        Card(
                          child: Padding(
                            padding: const EdgeInsets.all(16),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(t.aiMcpServerUrlLabel, style: Theme.of(context).textTheme.labelLarge),
                                const SizedBox(height: 6),
                                SelectableText(data!.serverUrl),
                                Align(
                                  alignment: AlignmentDirectional.centerStart,
                                  child: TextButton.icon(
                                    onPressed: () => _copy(data.serverUrl, t.aiMcpUrlCopied),
                                    icon: const Icon(Icons.copy_outlined, size: 18),
                                    label: Text(t.aiMcpCopyUrl),
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                      const SizedBox(height: 16),
                      if (data == null || data.items.isEmpty)
                        Padding(
                          padding: const EdgeInsets.symmetric(vertical: 48),
                          child: Center(child: Text(t.aiMcpEmpty)),
                        )
                      else
                        ...data.items.map(_connectionCard),
                    ],
                  ),
                ),
    );
  }

  Widget _connectionCard(SupportMcpConnection item) {
    final t = appL10n();
    final lastUsed = item.lastUsedAt == null || item.lastUsedAt!.isEmpty
        ? t.aiMcpNeverUsed
        : t.aiMcpLastUsed(_formatWhen(item.lastUsedAt));
    final connected = item.createdAt == null ? '' : t.aiMcpConnectedAt(_formatWhen(item.createdAt));
    final expires = item.expiresAt == null ? '' : t.aiMcpExpiresAt(_formatWhen(item.expiresAt));
    final who = item.userName.isEmpty ? (item.userEmail ?? '') : item.userName;
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                Chip(label: Text(item.name)),
                Chip(label: Text(_clientLabel(t, item))),
                Chip(
                  label: Text(_statusLabel(t, item.status)),
                  avatar: Icon(Icons.circle, size: 10, color: _statusColor(context, item.status)),
                ),
                Chip(label: Text(item.writeEnabled ? t.aiMcpReadWrite : t.aiMcpReadOnly)),
              ],
            ),
            if (who.isNotEmpty) ...[
              const SizedBox(height: 8),
              Text(t.aiMcpConnectedBy(who), style: Theme.of(context).textTheme.titleSmall),
            ],
            const SizedBox(height: 4),
            Text(
              item.unrestrictedTools
                  ? t.aiMcpUnrestrictedTools
                  : t.aiMcpToolCount(item.toolCount ?? 0),
            ),
            const SizedBox(height: 4),
            Text([connected, lastUsed, expires].where((part) => part.isNotEmpty).join(' · ')),
            if (item.canManage && item.status != 'revoked') ...[
              const SizedBox(height: 12),
              Wrap(
                spacing: 8,
                children: [
                  if (item.isLive)
                    FilledButton.tonal(
                      onPressed: _busy ? null : () => _edit(item),
                      child: Text(t.aiMcpChangeAccess),
                    ),
                  OutlinedButton(
                    onPressed: _busy ? null : () => _revoke(item),
                    child: Text(t.aiMcpRevoke),
                  ),
                ],
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _SupportMcpPermissionsDialog extends StatefulWidget {
  final SupportMcpConnectionsService service;
  final SupportMcpConnection connection;

  const _SupportMcpPermissionsDialog({
    required this.service,
    required this.connection,
  });

  @override
  State<_SupportMcpPermissionsDialog> createState() => _SupportMcpPermissionsDialogState();
}

class _SupportMcpPermissionsDialogState extends State<_SupportMcpPermissionsDialog> {
  bool _loading = true;
  String? _error;
  AiMcpConnectionCatalog? _catalog;
  final Set<String> _selected = {};
  final Set<String> _original = {};
  bool _enableWrites = false;
  bool _originalWrites = false;
  String _query = '';
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final catalog = await widget.service.getCatalog(connectionId: widget.connection.id);
      if (!mounted) return;
      final initial = catalog.unrestrictedTools
          ? catalog.tools.map((tool) => tool.name)
          : catalog.selected;
      setState(() {
        _catalog = catalog;
        _selected
          ..clear()
          ..addAll(initial.where((name) => catalog.tools.any((tool) => tool.name == name)));
        _original
          ..clear()
          ..addAll(_selected);
        _enableWrites = catalog.writeEnabled;
        _originalWrites = catalog.writeEnabled;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = ErrorExtractor.forContext(e, context);
        _loading = false;
      });
    }
  }

  AiMcpTool? _toolNamed(String name) {
    final tools = _catalog?.tools;
    if (tools == null) return null;
    for (final tool in tools) {
      if (tool.name == name) return tool;
    }
    return null;
  }

  List<AiMcpTool> get _visible {
    final catalog = _catalog;
    if (catalog == null) return const [];
    final query = _query.trim().toLowerCase();
    return catalog.tools.where((tool) {
      if (!_enableWrites && !tool.readOnly) return false;
      if (query.isEmpty) return true;
      return tool.name.toLowerCase().contains(query) ||
          tool.description.toLowerCase().contains(query) ||
          tool.category.toLowerCase().contains(query);
    }).toList();
  }

  Map<String, List<AiMcpTool>> get _grouped {
    final grouped = <String, List<AiMcpTool>>{};
    for (final tool in _visible) {
      grouped.putIfAbsent(tool.category, () => []).add(tool);
    }
    return grouped;
  }

  void _setAllVisible(bool enabled) {
    setState(() {
      final names = _visible.map((tool) => tool.name);
      if (enabled) {
        _selected.addAll(names);
      } else {
        _selected.removeAll(names);
      }
    });
  }

  bool get _keepsUnrestricted => keepsUnrestrictedMcpGrant(
        originallyUnrestricted: widget.connection.unrestrictedTools,
        enableWrites: _enableWrites,
        tools: _catalog?.tools ?? const [],
        selected: _selected,
      );

  Future<void> _save() async {
    final t = appL10n();
    final added = _selected.difference(_original);
    final writeNewlyOn = _enableWrites && !_originalWrites;
    final denyAll = !_keepsUnrestricted && _selected.isEmpty;
    String? confirmBody;
    if (writeNewlyOn) {
      confirmBody = t.aiMcpWritesNeedConfirm;
    } else if (denyAll) {
      confirmBody = t.aiMcpDenyAllConfirm;
    } else if (added.isNotEmpty) {
      confirmBody = t.aiMcpWidenConfirm;
    }
    if (confirmBody != null) {
      final confirmed = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: Text(t.aiMcpChangeAccess),
          content: Text(confirmBody!),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context, false), child: Text(t.cancel)),
            FilledButton(onPressed: () => Navigator.pop(context, true), child: Text(t.aiMcpSaveAccess)),
          ],
        ),
      );
      if (confirmed != true) return;
    }
    setState(() => _saving = true);
    try {
      final selected = _enableWrites
          ? _selected.toList()
          : _selected.where((name) {
              final tool = _toolNamed(name);
              return tool == null || tool.readOnly;
            }).toList();
      await widget.service.updatePermissions(
        connectionId: widget.connection.id,
        toolPermissions: selected,
        enableWrites: _enableWrites,
        unrestrictedTools: _keepsUnrestricted,
      );
      if (!mounted) return;
      Navigator.pop(context, true);
    } catch (e) {
      if (!mounted) return;
      setState(() => _saving = false);
      SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    return AlertDialog(
      title: Text(t.aiMcpPermissionsTitle),
      content: SizedBox(
        width: 560,
        height: 520,
        child: _loading
            ? const Center(child: CircularProgressIndicator())
            : _error != null
                ? Center(child: Text(_error!))
                : Column(
                    children: [
                      SwitchListTile(
                        contentPadding: EdgeInsets.zero,
                        title: Text(t.aiMcpEnableWrites),
                        subtitle: Text(t.aiMcpEnableWritesHint),
                        value: _enableWrites,
                        onChanged: _saving
                            ? null
                            : (value) {
                                setState(() {
                                  _enableWrites = value;
                                  if (!value) {
                                    _selected.removeWhere((name) {
                                      final tool = _toolNamed(name);
                                      return tool != null && !tool.readOnly;
                                    });
                                  }
                                });
                              },
                      ),
                      TextField(
                        decoration: InputDecoration(
                          prefixIcon: const Icon(Icons.search),
                          hintText: t.aiMcpSearchTools,
                        ),
                        onChanged: (value) => setState(() => _query = value),
                      ),
                      Align(
                        alignment: AlignmentDirectional.centerStart,
                        child: Wrap(
                          spacing: 8,
                          children: [
                            TextButton(
                              onPressed: _saving ? null : () => _setAllVisible(true),
                              child: Text(t.aiMcpEnableAllTools),
                            ),
                            TextButton(
                              onPressed: _saving ? null : () => _setAllVisible(false),
                              child: Text(t.aiMcpDisableAllTools),
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 8),
                      Expanded(
                        child: _visible.isEmpty
                            ? Center(child: Text(t.aiMcpNoTools))
                            : ListView(
                                children: _grouped.entries.map((entry) {
                                  final names = entry.value.map((tool) => tool.name).toSet();
                                  final allOn = names.every(_selected.contains);
                                  return ExpansionTile(
                                    title: Text('${entry.key} (${entry.value.length})'),
                                    trailing: Checkbox(
                                      value: allOn,
                                      onChanged: _saving
                                          ? null
                                          : (value) {
                                              setState(() {
                                                if (value == true) {
                                                  _selected.addAll(names);
                                                } else {
                                                  _selected.removeAll(names);
                                                }
                                              });
                                            },
                                    ),
                                    children: entry.value
                                        .map(
                                          (tool) => CheckboxListTile(
                                            dense: true,
                                            value: _selected.contains(tool.name),
                                            title: Text(tool.name),
                                            subtitle: tool.description.isEmpty ? null : Text(tool.description),
                                            onChanged: _saving
                                                ? null
                                                : (value) {
                                                    setState(() {
                                                      if (value == true) {
                                                        _selected.add(tool.name);
                                                      } else {
                                                        _selected.remove(tool.name);
                                                      }
                                                    });
                                                  },
                                          ),
                                        )
                                        .toList(),
                                  );
                                }).toList(),
                              ),
                      ),
                    ],
                  ),
      ),
      actions: [
        TextButton(
          onPressed: _saving ? null : () => Navigator.pop(context, false),
          child: Text(t.cancel),
        ),
        FilledButton(
          onPressed: _saving || _loading || _error != null ? null : _save,
          child: _saving
              ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
              : Text(t.aiMcpSaveAccess),
        ),
      ],
    );
  }
}
