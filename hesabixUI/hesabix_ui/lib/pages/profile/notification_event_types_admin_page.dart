import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import '../../core/api_client.dart';
import '../../services/admin_notification_event_types_service.dart';
import '../../utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';
import '../admin/admin_compact_scaffold.dart';
import '../../theme/tokens/extensions.dart';

class NotificationEventTypesAdminPage extends StatefulWidget {
  const NotificationEventTypesAdminPage({super.key});

  @override
  State<NotificationEventTypesAdminPage> createState() =>
      _NotificationEventTypesAdminPageState();
}

class _NotificationEventTypesAdminPageState
    extends State<NotificationEventTypesAdminPage> {
  final _svc = AdminNotificationEventTypesService(ApiClient());
  final _searchCtrl = TextEditingController();

  bool _loading = true;
  String? _error;
  List<Map<String, dynamic>> _items = [];
  String? _categoryFilter;

  String _categoryLabel(String key) {
    switch (key) {
      case 'sales':
        return AppLocalizations.of(context).sales;
      case 'purchases':
        return AppLocalizations.of(context).buy;
      case 'financial':
        return AppLocalizations.of(context).workflowCategoryFinancial;
      case 'crm':
        return 'CRM';
      case 'documents':
        return AppLocalizations.of(context).documents;
      case 'people':
        return AppLocalizations.of(context).people;
      case 'warehouse':
        return AppLocalizations.of(context).advancedProductionColWarehouse;
      case 'distribution':
        return AppLocalizations.of(context).aNotificationEventTypesAdminDistribution;
      case 'repair_shop':
        return AppLocalizations.of(context).repairShopMenu;
      case 'warranty':
        return AppLocalizations.of(context).warranty;
      default:
        return key;
    }
  }

  static const _categoryKeys = [
    'sales',
    'purchases',
    'financial',
    'crm',
    'documents',
    'people',
    'warehouse',
    'distribution',
    'repair_shop',
    'warranty',
  ];

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final items = await _svc.list(
        category: _categoryFilter,
        search: _searchCtrl.text.trim().isEmpty ? null : _searchCtrl.text.trim(),
      );
      if (!mounted) return;
      setState(() {
        _items = items;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = ErrorExtractor.extractErrorMessage(e);
        _loading = false;
      });
    }
  }

  Future<void> _openEditor(Map<String, dynamic> item) async {
    final code = item['code'] as String? ?? '';
    final smsCtrl = TextEditingController(
      text: item['default_sms_template'] as String? ?? '',
    );
    final emailBodyCtrl = TextEditingController(
      text: item['default_email_template'] as String? ?? '',
    );
    final emailSubjectCtrl = TextEditingController(
      text: item['default_email_subject'] as String? ?? '',
    );

    final saved = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('${AppLocalizations.of(context).aNotificationEventTypesAdminDefaultTemplate} — ${item['name'] ?? code}'),
        content: SizedBox(
          width: 560,
          child: SingleChildScrollView(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text('${AppLocalizations.of(context).aNotificationEventTypesAdminEventCode}: $code', style: Theme.of(ctx).textTheme.bodySmall),
                const SizedBox(height: 8),
                TextField(
                  controller: smsCtrl,
                  decoration: InputDecoration(
                    isDense: true,
                    labelText: AppLocalizations.of(context).aNotificationEventTypesAdminDefaultSmsTemplate,
                    border: const OutlineInputBorder(),
                  ),
                  maxLines: 4,
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: emailSubjectCtrl,
                  decoration: InputDecoration(
                    isDense: true,
                    labelText: AppLocalizations.of(context).aNotificationEventTypesAdminDefaultEmailSubject,
                    border: const OutlineInputBorder(),
                  ),
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: emailBodyCtrl,
                  decoration: InputDecoration(
                    isDense: true,
                    labelText: AppLocalizations.of(context).aNotificationEventTypesAdminDefaultEmailBody,
                    border: const OutlineInputBorder(),
                  ),
                  maxLines: 8,
                ),
              ],
            ),
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(AppLocalizations.of(context).cancel)),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: Text(AppLocalizations.of(context).save),
          ),
        ],
      ),
    );

    if (saved != true) {
      smsCtrl.dispose();
      emailBodyCtrl.dispose();
      emailSubjectCtrl.dispose();
      return;
    }

    try {
      await _svc.updateDefaults(
        code: code,
        defaultSmsTemplate: smsCtrl.text,
        defaultEmailTemplate: emailBodyCtrl.text,
        defaultEmailSubject: emailSubjectCtrl.text,
      );
      smsCtrl.dispose();
      emailBodyCtrl.dispose();
      emailSubjectCtrl.dispose();
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).aNotificationEventTypesAdminDefaultTemplatesSaved);
      await _load();
    } catch (e) {
      smsCtrl.dispose();
      emailBodyCtrl.dispose();
      emailSubjectCtrl.dispose();
      if (!mounted) return;
      SnackBarHelper.showError(context, message: ErrorExtractor.extractErrorMessage(e));
    }
  }

  @override
  Widget build(BuildContext context) {
    return AdminCompactScaffold(
      title: AppLocalizations.of(context).aNotificationEventTypesAdminDefaultTemplates,
      subtitle: AppLocalizations.of(context).aNotificationEventTypesAdminSmsAndEmailUseTheseTexts,
      body: Padding(
        padding: context.settingsHub.pagePadding,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _searchCtrl,
                    decoration: InputDecoration(
                      hintText: AppLocalizations.of(context).aNotificationEventTypesAdminSearchByEventNameOrCode,
                      prefixIcon: const Icon(Icons.search),
                      border: const OutlineInputBorder(),
                      suffixIcon: IconButton(
                        icon: const Icon(Icons.clear),
                        onPressed: () {
                          _searchCtrl.clear();
                          _load();
                        },
                      ),
                    ),
                    onSubmitted: (_) => _load(),
                  ),
                ),
                const SizedBox(width: 12),
                DropdownButton<String?>(
                  value: _categoryFilter,
                  hint: Text(AppLocalizations.of(context).procCategory),
                  items: [
                    DropdownMenuItem(value: null, child: Text(AppLocalizations.of(context).productCategoryFilterBrowseAll)),
                    ..._categoryKeys.map(
                      (key) => DropdownMenuItem(value: key, child: Text(_categoryLabel(key))),
                    ),
                  ],
                  onChanged: (v) {
                    setState(() => _categoryFilter = v);
                    _load();
                  },
                ),
                const SizedBox(width: 8),
                IconButton(onPressed: _load, icon: const Icon(Icons.refresh)),
              ],
            ),
            const SizedBox(height: 16),
            Expanded(
              child: _loading
                  ? const Center(child: CircularProgressIndicator())
                  : _error != null
                      ? Center(child: Text(_error!))
                      : _items.isEmpty
                          ? Center(child: Text(AppLocalizations.of(context).aNotificationEventTypesAdminNoEventsFound))
                          : ListView.separated(
                              itemCount: _items.length,
                              separatorBuilder: (_, __) => const Divider(height: 1),
                              itemBuilder: (context, index) {
                                final item = _items[index];
                                final hasSms = item['has_sms_default'] == true;
                                final hasEmail = item['has_email_default'] == true;
                                return ListTile(
                                  title: Text(item['name'] as String? ?? ''),
                                  subtitle: Text(
                                    '${item['code']} — ${_categoryLabel('${item['category'] ?? ''}')}',
                                  ),
                                  trailing: Row(
                                    mainAxisSize: MainAxisSize.min,
                                    children: [
                                      if (hasSms)
                                        Tooltip(
                                          message: AppLocalizations.of(context).notificationsChannelSms,
                                          child: Icon(Icons.sms, size: 18, color: SemanticColorResolver.positive(context)),
                                        ),
                                      if (hasEmail)
                                        Padding(
                                          padding: EdgeInsets.only(left: 6),
                                          child: Tooltip(
                                            message: AppLocalizations.of(context).email,
                                            child: Icon(Icons.email, size: 18, color: SemanticColorResolver.info(context)),
                                          ),
                                        ),
                                      const SizedBox(width: 8),
                                      const Icon(Icons.chevron_left),
                                    ],
                                  ),
                                  onTap: () => _openEditor(item),
                                );
                              },
                            ),
            ),
          ],
        ),
      ),
    );
  }
}
