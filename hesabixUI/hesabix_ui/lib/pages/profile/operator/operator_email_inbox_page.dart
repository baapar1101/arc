import 'package:material_ui/material_ui.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/services/support_service.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';

class OperatorEmailInboxPage extends StatefulWidget {
  const OperatorEmailInboxPage({super.key});

  @override
  State<OperatorEmailInboxPage> createState() => _OperatorEmailInboxPageState();
}

class _OperatorEmailInboxPageState extends State<OperatorEmailInboxPage> {
  final SupportService _supportService = SupportService(ApiClient());
  final TextEditingController _replyController = TextEditingController();
  bool _loading = true;
  bool _sending = false;
  String _folder = 'open';
  String? _error;
  List<Map<String, dynamic>> _threads = [];
  Map<String, dynamic>? _selected;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _replyController.dispose();
    super.dispose();
  }

  Future<void> _load({int? keepThreadId}) async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final threads = await _supportService.listGuestEmailThreads(status: _folder);
      Map<String, dynamic>? selected;
      final keepId = keepThreadId ?? _selected?['id'];
      if (keepId is int) {
        try {
          selected = await _supportService.getEmailThread(keepId);
        } catch (_) {
          selected = null;
        }
      }
      if (!mounted) return;
      setState(() {
        _threads = threads;
        _selected = selected;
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

  Future<void> _openThread(int threadId) async {
    try {
      final detail = await _supportService.getEmailThread(threadId);
      if (!mounted) return;
      setState(() => _selected = detail);
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(ErrorExtractor.forContext(e, context))),
      );
    }
  }

  Future<void> _reply() async {
    final thread = _selected;
    final content = _replyController.text.trim();
    if (thread == null || content.isEmpty) return;
    final id = thread['id'];
    if (id is! int) return;
    setState(() => _sending = true);
    try {
      await _supportService.replyGuestEmailThread(id, content);
      if (!mounted) return;
      _replyController.clear();
      await _load(keepThreadId: id);
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(ErrorExtractor.forContext(e, context))),
      );
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  Future<void> _markSpam() async {
    final id = _selected?['id'];
    if (id is! int) return;
    setState(() => _sending = true);
    try {
      await _supportService.markGuestEmailThreadSpam(id);
      if (!mounted) return;
      setState(() => _selected = null);
      await _load();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(ErrorExtractor.forContext(e, context))),
      );
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  Future<void> _allowSender() async {
    final id = _selected?['id'];
    if (id is! int) return;
    setState(() => _sending = true);
    try {
      await _supportService.allowGuestEmailSender(id);
      if (!mounted) return;
      setState(() {
        _folder = 'open';
        _selected = null;
      });
      await _load();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(ErrorExtractor.forContext(e, context))),
      );
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  Future<void> _handoff() async {
    final id = _selected?['id'];
    if (id is! int) return;
    setState(() => _sending = true);
    try {
      await _supportService.handoffGuestEmailThread(id);
      if (!mounted) return;
      await _load(keepThreadId: id);
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(ErrorExtractor.forContext(e, context))),
      );
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(
        title: Text(t.opEmailGuestInbox),
        actions: [
          IconButton(onPressed: _loading ? null : _load, icon: const Icon(Icons.refresh)),
        ],
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
            child: SegmentedButton<String>(
              segments: [
                ButtonSegment(value: 'open', label: Text(t.opEmailInbox)),
                ButtonSegment(value: 'spam', label: Text(t.opEmailSpam)),
              ],
              selected: {_folder},
              onSelectionChanged: (value) {
                final next = value.isEmpty ? _folder : value.first;
                setState(() {
                  _folder = next;
                  _selected = null;
                });
                _load();
              },
            ),
          ),
          Expanded(
            child: _loading
                ? const Center(child: CircularProgressIndicator())
                : _error != null
                    ? Center(child: Text(_error!))
                    : LayoutBuilder(
                        builder: (context, constraints) {
                          final wide = constraints.maxWidth >= 960;
                          final list = _buildList(theme, t);
                          final detail = _buildDetail(theme, t);
                          if (!wide) {
                            return _selected == null ? list : detail;
                          }
                          return Row(
                            children: [
                              SizedBox(width: 360, child: list),
                              const VerticalDivider(width: 1),
                              Expanded(child: detail),
                            ],
                          );
                        },
                      ),
          ),
        ],
      ),
    );
  }

  Widget _buildList(ThemeData theme, AppLocalizations t) {
    if (_threads.isEmpty) {
      return Center(child: Text(_folder == 'spam' ? t.opEmailNoSpam : t.opEmailNoThreads));
    }
    return ListView.separated(
      itemCount: _threads.length,
      separatorBuilder: (context, index) => const Divider(height: 1),
      itemBuilder: (context, index) {
        final thread = _threads[index];
        final id = thread['id'];
        final selected = id == _selected?['id'];
        return ListTile(
          selected: selected,
          title: Text((thread['subject'] ?? '').toString()),
          subtitle: Text('${thread['peer_email'] ?? ''} · ${thread['status'] ?? ''}'),
          onTap: id is int ? () => _openThread(id) : null,
        );
      },
    );
  }

  Widget _buildDetail(ThemeData theme, AppLocalizations t) {
    final thread = _selected;
    if (thread == null) {
      return Center(child: Text(t.opEmailNoThreads));
    }
    final messages = (thread['messages'] as List?) ?? const [];
    final ticketId = thread['ticket_id'];
    final waiting = thread['status'] == 'waiting_human';
    final spam = thread['status'] == 'spam' || thread['suppressed'] == true;
    return Column(
      children: [
        ListTile(
          title: Text((thread['subject'] ?? '').toString()),
          subtitle: Text('${thread['peer_name'] ?? ''} ${thread['peer_email'] ?? ''}'.trim()),
          trailing: spam
              ? Chip(label: Text(t.opEmailSpam))
              : waiting
                  ? Chip(label: Text(t.opEmailWaitingHuman))
                  : null,
          leading: IconButton(
            onPressed: () => setState(() => _selected = null),
            icon: const Icon(Icons.arrow_back),
          ),
        ),
        if (ticketId is int)
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: Align(
              alignment: AlignmentDirectional.centerStart,
              child: TextButton(
                onPressed: () => context.push('/user/profile/operator/tickets/$ticketId'),
                child: Text(t.opEmailThreadClosedUseTicket),
              ),
            ),
          ),
        Expanded(
          child: ListView.builder(
            padding: const EdgeInsets.all(16),
            itemCount: messages.length,
            itemBuilder: (context, index) {
              final row = Map<String, dynamic>.from(messages[index] as Map);
              final inbound = row['direction'] == 'in';
              return Align(
                alignment: inbound ? AlignmentDirectional.centerStart : AlignmentDirectional.centerEnd,
                child: Container(
                  margin: const EdgeInsets.only(bottom: 12),
                  padding: const EdgeInsets.all(12),
                  constraints: const BoxConstraints(maxWidth: 640),
                  decoration: BoxDecoration(
                    color: inbound
                        ? theme.colorScheme.surfaceContainerHighest
                        : theme.colorScheme.primaryContainer,
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: SelectableText((row['body_text'] ?? '').toString()),
                ),
              );
            },
          ),
        ),
        if (thread['user_id'] == null)
          Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              children: [
                TextField(
                  controller: _replyController,
                  minLines: 2,
                  maxLines: 6,
                  decoration: InputDecoration(
                    border: const OutlineInputBorder(),
                    hintText: t.opEmailReply,
                  ),
                ),
                const SizedBox(height: 8),
                if (spam)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Text(t.opEmailSuppressedHint),
                  ),
                Row(
                  children: [
                    if (spam)
                      FilledButton(
                        onPressed: _sending ? null : _allowSender,
                        child: Text(t.opEmailAllowSender),
                      )
                    else ...[
                      OutlinedButton(
                        onPressed: _sending ? null : _handoff,
                        child: Text(t.opEmailHandoff),
                      ),
                      const SizedBox(width: 8),
                      OutlinedButton(
                        onPressed: _sending ? null : _markSpam,
                        child: Text(t.opEmailMarkSpam),
                      ),
                    ],
                    const Spacer(),
                    if (!spam)
                      FilledButton(
                        onPressed: _sending ? null : _reply,
                        child: _sending
                            ? const SizedBox(
                                width: 18,
                                height: 18,
                                child: CircularProgressIndicator(strokeWidth: 2),
                              )
                            : Text(t.opEmailReply),
                      ),
                  ],
                ),
              ],
            ),
          )
        else
          Padding(
            padding: const EdgeInsets.all(16),
            child: Text(t.opEmailThreadClosedUseTicket),
          ),
      ],
    );
  }
}
