import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';
import 'admin_compact_scaffold.dart';
import '../../theme/tokens/extensions.dart';

/// تأیید/رد مهارت‌های AI در انتظار بررسی (مدیر سیستم).
class AISkillsAdminPage extends StatefulWidget {
  final bool embedded;
  const AISkillsAdminPage({super.key, this.embedded = false});

  @override
  State<AISkillsAdminPage> createState() => _AISkillsAdminPageState();
}

class _AISkillsAdminPageState extends State<AISkillsAdminPage> {
  final ApiClient _api = ApiClient();
  bool _loading = true;
  bool _busy = false;
  List<Map<String, dynamic>> _items = [];

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final res = await _api.get<Map<String, dynamic>>('/api/v1/admin/ai/skills/pending');
      final data = res.data?['data'] as Map<String, dynamic>? ?? {};
      final list = (data['items'] as List?)?.map((e) => Map<String, dynamic>.from(e as Map)).toList() ?? [];
      if (mounted) setState(() => _items = list);
    } catch (e) {
      if (mounted) {
        SnackBarHelper.show(context, message: ErrorExtractor.forContext(e, context), isError: true);
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _seedOfficial() async {
    setState(() => _busy = true);
    try {
      final res = await _api.post<Map<String, dynamic>>('/api/v1/admin/ai/skills/seed-official');
      final created = res.data?['data']?['created'] ?? 0;
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).aAiSkillsAdminPageP0OfficialSkillsAdded('${created}'));
      await _load();
    } catch (e) {
      if (mounted) {
        SnackBarHelper.show(context, message: ErrorExtractor.forContext(e, context), isError: true);
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _approve(int packageId) async {
    setState(() => _busy = true);
    try {
      await _api.post('/api/v1/admin/ai/skills/packages/$packageId/approve');
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).aAiSkillsAdminPageSkillApprovedAndPublished);
      await _load();
    } catch (e) {
      if (mounted) {
        SnackBarHelper.show(context, message: ErrorExtractor.forContext(e, context), isError: true);
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _reject(int packageId) async {
    final reasonCtrl = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(AppLocalizations.of(context).aAiSkillsAdminPageRejectSkill),
        content: TextField(
          controller: reasonCtrl,
          decoration: InputDecoration(
            isDense: true,
            labelText: AppLocalizations.of(context).aAiSkillsAdminPageReasonOptional,
          ),
          maxLines: 3,
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(AppLocalizations.of(context).cancel)),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text(AppLocalizations.of(context).firewallActionDeny)),
        ],
      ),
    );
    if (ok != true) return;
    setState(() => _busy = true);
    try {
      await _api.post(
        '/api/v1/admin/ai/skills/packages/$packageId/reject',
        data: {'reason': reasonCtrl.text.trim()},
      );
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).aAiSkillsAdminPageSkillRejected);
      await _load();
    } catch (e) {
      if (mounted) {
        SnackBarHelper.show(context, message: ErrorExtractor.forContext(e, context), isError: true);
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: aiHubAppBar(
        embedded: widget.embedded,
        title: Text(AppLocalizations.of(context).aAiSkillsAdminPageSkillReview),
        actions: [
          IconButton(
            onPressed: _busy ? null : _seedOfficial,
            tooltip: AppLocalizations.of(context).aAiSkillsAdminPageAddOfficialSkills,
            icon: const Icon(Icons.cloud_download_outlined, size: 20),
          ),
          IconButton(
            onPressed: _busy ? null : _load,
            tooltip: AppLocalizations.of(context).workflowRefresh,
            icon: const Icon(Icons.refresh, size: 20),
          ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _items.isEmpty
              ? Center(child: Text(AppLocalizations.of(context).aAiSkillsAdminPageNoSkillsWaitingForReview))
              : ListView.separated(
                  padding: context.settingsHub.pagePadding,
                  itemCount: _items.length,
                  separatorBuilder: (_, __) => const Divider(height: 1),
                  itemBuilder: (context, i) {
                    final item = _items[i];
                    final id = item['id'];
                    final packageId = id is int ? id : int.tryParse('$id');
                    final mod = item['compatibility_report'] is Map
                        ? Map<String, dynamic>.from(item['compatibility_report'] as Map)
                        : <String, dynamic>{};
                    final moderation = mod['moderation'] is Map
                        ? Map<String, dynamic>.from(mod['moderation'] as Map)
                        : null;
                    return ListTile(
                      dense: true,
                      title: Text(
                        item['title']?.toString() ?? '',
                        style: context.settingsHub.cardTitleStyle(
                          Theme.of(context).textTheme,
                          color: Theme.of(context).colorScheme.onSurface,
                        ),
                      ),
                      subtitle: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(item['description']?.toString() ?? '', maxLines: 2, overflow: TextOverflow.ellipsis),
                          if (item['price_amount'] != null)
                            Text('${AppLocalizations.of(context).price}: ${item['price_amount']}'),
                          if (moderation != null)
                            Text(
                              '${AppLocalizations.of(context).aAiSkillsAdminPageReview}: ${moderation['decision']} (${AppLocalizations.of(context).aAiSkillsAdminPageSpam}: ${moderation['spam_score']})',
                              style: Theme.of(context).textTheme.bodySmall,
                            ),
                        ],
                      ),
                      isThreeLine: true,
                      trailing: packageId == null
                          ? null
                          : Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                IconButton(
                                  tooltip: AppLocalizations.of(context).businessConfirmation,
                                  icon: Icon(Icons.check_circle_outline, color: SemanticColorResolver.positive(context)),
                                  onPressed: _busy ? null : () => _approve(packageId),
                                ),
                                IconButton(
                                  tooltip: AppLocalizations.of(context).firewallActionDeny,
                                  icon: Icon(Icons.cancel_outlined, color: SemanticColorResolver.negative(context)),
                                  onPressed: _busy ? null : () => _reject(packageId),
                                ),
                              ],
                            ),
                    );
                  },
                ),
    );
  }
}
