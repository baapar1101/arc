import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import '../../core/api_client.dart';
import '../../services/admin_notification_templates_service.dart';
import '../../utils/snackbar_helper.dart';
import '../../widgets/data_table/data_table_widget.dart';
import '../../widgets/data_table/data_table_config.dart';
import '../../widgets/data_table/helpers/data_table_utils.dart';
import '../../models/notification_template_model.dart';
import '../../models/event_key_info.dart';
import '../../utils/error_extractor.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';
import '../admin/admin_compact_scaffold.dart';

class NotificationTemplatesAdminPage extends StatefulWidget {
  const NotificationTemplatesAdminPage({super.key});

  @override
  State<NotificationTemplatesAdminPage> createState() => _NotificationTemplatesAdminPageState();
}

class _NotificationTemplatesAdminPageState extends State<NotificationTemplatesAdminPage> {
  final _svc = AdminNotificationTemplatesService(ApiClient());
  final GlobalKey<State<DataTableWidget<NotificationTemplate>>> _tableKey = GlobalKey();

  @override
  Widget build(BuildContext context) {
    return AdminCompactScaffold(
      title: AppLocalizations.of(context).aNotificationTemplatesAdminPageNotificationTemplates,
      subtitle: AppLocalizations.of(context).aNotificationTemplatesAdminPageEventTemplatesForDeliveryChannels,
      body: DataTableWidget<NotificationTemplate>(
        key: _tableKey,
        config: _buildDataTableConfig(),
        fromJson: NotificationTemplate.fromJson,
      ),
    );
  }

  DataTableConfig<NotificationTemplate> _buildDataTableConfig() {
    return DataTableConfig<NotificationTemplate>(
      endpoint: '/api/v1/admin/notification-templates/list',
      showBackButton: false,
      showTableIcon: false,
      showSearch: true,
      showFilters: true,
      showPagination: true,
      showColumnSearch: true,
      enableSorting: true,
      enableGlobalSearch: true,
      defaultPageSize: 20,
      expandBodyHeightToFitRows: true,
      pageSizeOptions: [10, 20, 50, 100],
      searchFields: ['event_key', 'channel', 'subject', 'body'],
      filterFields: ['event_key', 'channel', 'is_active'],
      columns: [
        NumberColumn(
          'id',
          AppLocalizations.of(context).workflowFieldPersonId,
          width: ColumnWidth.small,
          textAlign: TextAlign.center,
          formatter: (item) {
            final template = item as NotificationTemplate;
            return template.id.toString();
          },
        ),
        TextColumn(
          'event_key',
          AppLocalizations.of(context).aNotificationTemplatesAdminPageEventKey,
          width: ColumnWidth.medium,
          filterType: ColumnFilterType.text,
          formatter: (item) {
            final template = item as NotificationTemplate;
            return template.eventKey;
          },
        ),
        TextColumn(
          'channel',
          AppLocalizations.of(context).aNotificationModerationQueuePageChannel,
          width: ColumnWidth.small,
          filterType: ColumnFilterType.multiSelect,
          filterOptions: [
            FilterOption(value: 'telegram', label: AppLocalizations.of(context).notificationsChannelTelegram, icon: Icons.send),
            FilterOption(value: 'email', label: AppLocalizations.of(context).email, icon: Icons.email),
            FilterOption(value: 'sms', label: AppLocalizations.of(context).notificationsChannelSms, icon: Icons.sms),
            FilterOption(value: 'inapp', label: AppLocalizations.of(context).aNotificationTemplatesAdminPageInApp, icon: Icons.notifications),
          ],
          formatter: (item) {
            final template = item as NotificationTemplate;
            return template.channel;
          },
        ),
        TextColumn(
          'locale',
          AppLocalizations.of(context).language,
          width: ColumnWidth.small,
          filterType: ColumnFilterType.multiSelect,
          filterOptions: [
            FilterOption(value: 'fa', label: AppLocalizations.of(context).persian),
            FilterOption(value: 'en', label: AppLocalizations.of(context).aNotificationTemplatesAdminPageEnglish),
            FilterOption(value: 'ar', label: AppLocalizations.of(context).languageArabic),
            FilterOption(value: 'tr', label: AppLocalizations.of(context).languageTurkish),
          ],
          formatter: (item) => item.locale ?? '-',
        ),
        TextColumn(
          'subject',
          AppLocalizations.of(context).workflowConfigFieldSubject,
          width: ColumnWidth.medium,
          formatter: (item) => item.subject ?? '-',
        ),
        CustomColumn(
          'body',
          AppLocalizations.of(context).aNotificationTemplatesAdminPageBody,
          width: ColumnWidth.large,
          formatter: (item) {
            final body = item.body;
            return body.length > 100 ? '${body.substring(0, 100)}...' : body;
          },
          builder: (item, index) {
            final body = item.body;
            final preview = body.length > 100 ? '${body.substring(0, 100)}...' : body;
            return InkWell(
              onTap: () => _showBodyDialog(item),
              child: Tooltip(
                message: AppLocalizations.of(context).aNotificationTemplatesAdminPageTapToReadTheFullText,
                child: Text(
                  preview,
                  style: TextStyle(
                    color: SemanticColorResolver.info(context),
                    decoration: TextDecoration.underline,
                  ),
                ),
              ),
            );
          },
        ),
        CustomColumn(
          'is_active',
          AppLocalizations.of(context).loanFacilitySummaryStatus,
          width: ColumnWidth.small,
          formatter: (item) => item.isActive ? AppLocalizations.of(context).isActive : AppLocalizations.of(context).authChannelUnavailable,
          builder: (item, index) {
            return Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(
                  item.isActive ? Icons.check_circle : Icons.cancel,
                  color: item.isActive ? SemanticColorResolver.positive(context) : SemanticColorResolver.negative(context),
                  size: 20,
                ),
                SizedBox(width: 4),
                Text(
                  item.isActive ? AppLocalizations.of(context).isActive : AppLocalizations.of(context).authChannelUnavailable,
                  style: TextStyle(
                    color: item.isActive ? SemanticColorResolver.positive(context) : SemanticColorResolver.negative(context),
                    fontWeight: FontWeight.w500,
                  ),
                ),
              ],
            );
          },
        ),
        DateColumn(
          'created_at',
          AppLocalizations.of(context).ticketCreatedAt,
          width: ColumnWidth.medium,
          showTime: true,
          formatter: (item) {
            final template = item as NotificationTemplate;
            return DataTableUtils.formatDate(
              template.createdAt,
              showTime: true,
            );
          },
        ),
        DateColumn(
          'updated_at',
          AppLocalizations.of(context).updatedAt,
          width: ColumnWidth.medium,
          showTime: true,
          formatter: (item) {
            final template = item as NotificationTemplate;
            return DataTableUtils.formatDate(
              template.updatedAt,
              showTime: true,
            );
          },
        ),
        ActionColumn(
          'actions',
          AppLocalizations.of(context).reportTemplateRowActions,
          width: ColumnWidth.small,
          actions: [
            DataTableAction(
              icon: Icons.edit,
              label: AppLocalizations.of(context).reportTemplateEdit,
              onTap: (item) => _openEditDialog(item: item as NotificationTemplate),
            ),
            DataTableAction(
              icon: Icons.delete_outline,
              label: AppLocalizations.of(context).reportTemplateDelete,
              onTap: (item) => _deleteTemplate(item as NotificationTemplate),
              isDestructive: true,
            ),
          ],
        ),
      ],
      customHeaderActions: [
        FilledButton.icon(
          onPressed: () => _openEditDialog(),
          icon: const Icon(Icons.add, size: 18),
          label: Text(AppLocalizations.of(context).ntfAdmCreateTemplate),
          style: FilledButton.styleFrom(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
          ),
        ),
      ],
      onRefresh: () {
        // Refresh callback - called after data is fetched
      },
    );
  }

  Future<void> _openEditDialog({NotificationTemplate? item}) async {
    final formKey = GlobalKey<FormState>();
    final eventKeys = eventKeysFor(AppLocalizations.of(context));
    
    // تعیین حالت اولیه بر اساس اینکه آیا کلید در لیست است یا نه
    EventKeyInfo? existingInfo;
    if (item?.eventKey != null) {
      try {
        existingInfo = eventKeys.firstWhere(
          (e) => e.key == item!.eventKey,
        );
      } catch (e) {
        existingInfo = null;
      }
    }
    
    EventKeyInputMode eventKeyMode = existingInfo != null
        ? EventKeyInputMode.selection
        : EventKeyInputMode.custom;
    String? selectedEventKey = existingInfo?.key;
    EventKeyInfo? selectedEventKeyInfo = existingInfo;
    final customEventKeyCtrl = TextEditingController(
      text: existingInfo == null ? (item?.eventKey ?? '') : '',
    );
    
    String? selectedChannel = item?.channel;
    final localeCtrl = TextEditingController(text: item?.locale ?? '');
    final subjectCtrl = TextEditingController(text: item?.subject ?? '');
    final bodyCtrl = TextEditingController(text: item?.body ?? '');
    final contextCtrl = TextEditingController(text: '{}'); // برای پیش‌نمایش پارامترها
    bool isActive = item?.isActive ?? true;
    
    // گزینه‌های کانال
    final channelOptions = [
      {'value': 'telegram', 'label': AppLocalizations.of(context).notificationsChannelTelegram, 'icon': Icons.send},
      {'value': 'email', 'label': AppLocalizations.of(context).email, 'icon': Icons.email},
      {'value': 'sms', 'label': AppLocalizations.of(context).notificationsChannelSms, 'icon': Icons.sms},
      {'value': 'inapp', 'label': AppLocalizations.of(context).aNotificationTemplatesAdminPageInApp, 'icon': Icons.notifications},
    ];
    
    // تابع برای دریافت کلید رویداد نهایی
    String getEventKey() {
      if (eventKeyMode == EventKeyInputMode.selection) {
        return selectedEventKey ?? '';
      } else {
        return customEventKeyCtrl.text.trim();
      }
    }

    await showDialog<bool>(
      context: context,
      builder: (context) {
        return StatefulBuilder(
          builder: (context, setState) {
            return Dialog(
              child: Container(
                width: 700,
                constraints: const BoxConstraints(maxHeight: 800),
                padding: const EdgeInsets.all(24),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Icon(
                          item == null ? Icons.add_circle_outline : Icons.edit_outlined,
                          color: Theme.of(context).colorScheme.primary,
                          size: 28,
                        ),
                        const SizedBox(width: 12),
                        Text(
                          item == null ? AppLocalizations.of(context).oaNewTemplate : AppLocalizations.of(context).aNotificationTemplatesAdminPageEditTemplate,
                          style: Theme.of(context).textTheme.titleLarge?.copyWith(
                                fontWeight: FontWeight.bold,
                              ),
                        ),
                        const Spacer(),
                        IconButton(
                          icon: const Icon(Icons.close),
                          onPressed: () => Navigator.of(context).pop(false),
                        ),
                      ],
                    ),
                    const Divider(height: 32),
                    Expanded(
                      child: SingleChildScrollView(
                        child: Form(
                          key: formKey,
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              // فیلد کلید رویداد
                              DropdownButtonFormField<String>(
                                value: eventKeyMode == EventKeyInputMode.selection
                                    ? selectedEventKey
                                    : 'custom',
                                decoration: InputDecoration(
                                  labelText: AppLocalizations.of(context).aNotificationTemplatesAdminPageEventKey2,
                                  prefixIcon: Icon(Icons.key),
                                  border: OutlineInputBorder(),
                                ),
                                items: [
                                  // کلیدهای از پیش تعریف‌شده
                                  ...eventKeys.map((info) {
                                    return DropdownMenuItem<String>(
                                      value: info.key,
                                      child: Row(
                                        children: [
                                          Icon(info.icon, size: 20),
                                          const SizedBox(width: 8),
                                          Expanded(
                                            child: Column(
                                              crossAxisAlignment: CrossAxisAlignment.start,
                                              mainAxisSize: MainAxisSize.min,
                                              children: [
                                                Text(info.title),
                                                Text(
                                                  info.key,
                                                  style: const TextStyle(
                                                    fontSize: 12,
                                                    color: Colors.grey,
                                                  ),
                                                ),
                                              ],
                                            ),
                                          ),
                                        ],
                                      ),
                                    );
                                  }),
                                  // جداکننده
                                  const DropdownMenuItem<String>(
                                    value: 'separator',
                                    enabled: false,
                                    child: Divider(),
                                  ),
                                  // گزینه کاستوم
                                  DropdownMenuItem<String>(
                                    value: 'custom',
                                    child: Row(
                                      children: [
                                        const Icon(Icons.edit, size: 20),
                                        const SizedBox(width: 8),
                                        Text(AppLocalizations.of(context).ntfAdmCustom),
                                      ],
                                    ),
                                  ),
                                ],
                                onChanged: (value) {
                                  setState(() {
                                    if (value == 'custom') {
                                      eventKeyMode = EventKeyInputMode.custom;
                                      selectedEventKey = null;
                                      selectedEventKeyInfo = null;
                                    } else if (value != null && value != 'separator') {
                                      eventKeyMode = EventKeyInputMode.selection;
                                      selectedEventKey = value;
                                      selectedEventKeyInfo = eventKeys.firstWhere(
                                        (e) => e.key == value,
                                      );
                                      customEventKeyCtrl.clear();
                                    }
                                  });
                                },
                                validator: (v) {
                                  if (eventKeyMode == EventKeyInputMode.selection) {
                                    return selectedEventKey == null || selectedEventKey!.isEmpty
                                        ? AppLocalizations.of(context).ntfAdmPleaseSelectAnEventKey
                                        : null;
                                  } else {
                                    return customEventKeyCtrl.text.trim().isEmpty
                                        ? AppLocalizations.of(context).ntfAdmPleaseEnterTheEventKey
                                        : null;
                                  }
                                },
                              ),
                              // TextField برای حالت کاستوم
                              if (eventKeyMode == EventKeyInputMode.custom) ...[
                                const SizedBox(height: 16),
                                TextFormField(
                                  controller: customEventKeyCtrl,
                                  decoration: InputDecoration(
                                    labelText: AppLocalizations.of(context).aNotificationTemplatesAdminPageCustomEventKey,
                                    hintText: AppLocalizations.of(context).ntfAdmExampleInvoicePaymentReceived,
                                    prefixIcon: Icon(Icons.edit),
                                    border: OutlineInputBorder(),
                                    helperText: AppLocalizations.of(context).aNotificationTemplatesAdminPageFormatCategoryEventName,
                                  ),
                                  textDirection: TextDirection.ltr,
                                  textAlign: TextAlign.left,
                                  validator: (v) {
                                    if (v == null || v.trim().isEmpty) {
                                      return AppLocalizations.of(context).aiVoiceAdminRequired;
                                    }
                                    final trimmed = v.trim();
                                    if (trimmed.length > 100) {
                                      return AppLocalizations.of(context).aNotificationTemplatesAdminPageAtMost100Characters;
                                    }
                                    if (!trimmed.contains('.')) {
                                      return AppLocalizations.of(context).aNotificationTemplatesAdminPageMustLookLikeCategoryEventName;
                                    }
                                    if (!RegExp(r'^[a-z0-9_]+\.[a-z0-9_]+$').hasMatch(trimmed)) {
                                      return AppLocalizations.of(context).aNotificationTemplatesAdminPageOnlyLowercaseLettersNumbersAndUnderscore;
                                    }
                                    return null;
                                  },
                                ),
                                const SizedBox(height: 16),
                                Card(
                                  color: Theme.of(context).colorScheme.errorContainer.withOpacity(0.3),
                                  child: Padding(
                                    padding: const EdgeInsets.all(12),
                                    child: Row(
                                      children: [
                                        Icon(
                                          Icons.info_outline,
                                          color: Theme.of(context).colorScheme.error,
                                        ),
                                        const SizedBox(width: 8),
                                        Expanded(
                                          child: Text(
                                            '${AppLocalizations.of(context).ntfAdmNoteCustomKeysHaveNoBuilt}${AppLocalizations.of(context).ntfAdmMakeSureYouEnteredTheKey}${AppLocalizations.of(context).ntfAdmYouKnowTheRequiredParameters}',
                                            style: TextStyle(
                                              color: Theme.of(context).colorScheme.onErrorContainer,
                                            ),
                                          ),
                                        ),
                                      ],
                                    ),
                                  ),
                                ),
                              ],
                              // کارت راهنمایی برای کلیدهای از پیش تعریف‌شده
                              if (eventKeyMode == EventKeyInputMode.selection &&
                                  selectedEventKeyInfo != null)
                                Builder(
                                  builder: (context) {
                                    final info = selectedEventKeyInfo!;
                                    return Column(
                                      children: [
                                        const SizedBox(height: 16),
                                        Card(
                                          color: Theme.of(context).colorScheme.surfaceVariant,
                                          child: Padding(
                                            padding: const EdgeInsets.all(16),
                                            child: Column(
                                              crossAxisAlignment: CrossAxisAlignment.start,
                                              children: [
                                                Row(
                                                  children: [
                                                    Icon(
                                                      info.icon,
                                                      color: Theme.of(context).colorScheme.primary,
                                                    ),
                                                    const SizedBox(width: 8),
                                                    Expanded(
                                                      child: Text(
                                                        info.title,
                                                        style: Theme.of(context)
                                                            .textTheme
                                                            .titleMedium
                                                            ?.copyWith(
                                                          fontWeight: FontWeight.bold,
                                                        ),
                                                      ),
                                                    ),
                                                  ],
                                                ),
                                                const SizedBox(height: 12),
                                                Text(
                                                  AppLocalizations.of(context).invTxNotes,
                                                  style: TextStyle(fontWeight: FontWeight.bold),
                                                ),
                                                Text(info.description),
                                                const SizedBox(height: 12),
                                                Text(
                                                  AppLocalizations.of(context).ntfAdmSendTime,
                                                  style: TextStyle(fontWeight: FontWeight.bold),
                                                ),
                                                Text(info.when),
                                                const SizedBox(height: 12),
                                                Text(
                                                  AppLocalizations.of(context).ntfAdmRecipient,
                                                  style: TextStyle(fontWeight: FontWeight.bold),
                                                ),
                                                Text(info.recipient),
                                                if (info.availableParams.isNotEmpty) ...[
                                                  const SizedBox(height: 12),
                                                  Text(
                                                    AppLocalizations.of(context).ntfAdmAvailableParameters,
                                                    style: TextStyle(fontWeight: FontWeight.bold),
                                                  ),
                                                  ...info.availableParams.map((param) {
                                                    return Padding(
                                                      padding: const EdgeInsets.only(left: 16, top: 4),
                                                      child: Row(
                                                        crossAxisAlignment: CrossAxisAlignment.start,
                                                        children: [
                                                          const Text('• '),
                                                          Expanded(
                                                            child: RichText(
                                                              text: TextSpan(
                                                                style: DefaultTextStyle.of(context).style,
                                                                children: [
                                                                  TextSpan(
                                                                    text: '$param: ',
                                                                    style: const TextStyle(
                                                                      fontWeight: FontWeight.w500,
                                                                    ),
                                                                  ),
                                                                  TextSpan(
                                                                    text: info.paramExamples[param] ??
                                                                        AppLocalizations.of(context).ntfAdmNoExample,
                                                                    style: TextStyle(
                                                                      fontFamily: 'monospace',
                                                                      color: Theme.of(context)
                                                                          .colorScheme
                                                                          .primary,
                                                                    ),
                                                                  ),
                                                                ],
                                                              ),
                                                            ),
                                                          ),
                                                        ],
                                                      ),
                                                    );
                                                  }),
                                                  const SizedBox(height: 12),
                                                  Text(
                                                    AppLocalizations.of(context).ntfAdmExampleInATemplate,
                                                    style: TextStyle(fontWeight: FontWeight.bold),
                                                  ),
                                                  const SizedBox(height: 8),
                                                  Container(
                                                    padding: const EdgeInsets.all(12),
                                                    decoration: BoxDecoration(
                                                      color: Theme.of(context).colorScheme.surface,
                                                      borderRadius: BorderRadius.circular(8),
                                                      border: Border.all(
                                                        color: Theme.of(context)
                                                            .colorScheme
                                                            .outline
                                                            .withOpacity(0.3),
                                                      ),
                                                    ),
                                                    child: SelectableText(
                                                      buildExampleTemplate(info, AppLocalizations.of(context)),
                                                      style: const TextStyle(fontFamily: 'monospace'),
                                                    ),
                                                  ),
                                                ],
                                              ],
                                            ),
                                          ),
                                        ),
                                      ],
                                    );
                                  },
                                ),
                              const SizedBox(height: 16),
                              // فیلد کانال
                              Row(
                                children: [
                                  Expanded(
                                    child: DropdownButtonFormField<String>(
                                      value: selectedChannel,
                                      decoration: InputDecoration(
                                        labelText: AppLocalizations.of(context).aNotificationTemplatesAdminPageChannel,
                                        hintText: AppLocalizations.of(context).aNotificationTemplatesAdminPageChooseAChannel,
                                        prefixIcon: Icon(Icons.send),
                                        border: OutlineInputBorder(),
                                      ),
                                      items: channelOptions.map((option) {
                                        return DropdownMenuItem<String>(
                                          value: option['value'] as String,
                                          child: Row(
                                            children: [
                                              Icon(
                                                option['icon'] as IconData,
                                                size: 20,
                                              ),
                                              const SizedBox(width: 8),
                                              Text(option['label'] as String),
                                            ],
                                          ),
                                        );
                                      }).toList(),
                                      onChanged: (value) {
                                        setState(() {
                                          selectedChannel = value;
                                        });
                                      },
                                      validator: (v) {
                                        if (v == null || v.isEmpty) return AppLocalizations.of(context).aiVoiceAdminRequired;
                                        return null;
                                      },
                                    ),
                                  ),
                                ],
                              ),
                              const SizedBox(height: 16),
                              Row(
                                children: [
                                  Expanded(
                                    child: TextFormField(
                                      controller: localeCtrl,
                                      decoration: InputDecoration(
                                        labelText: AppLocalizations.of(context).aNotificationTemplatesAdminPageLanguageOptional,
                                        hintText: 'fa|en|ar|tr',
                                        prefixIcon: Icon(Icons.language),
                                        border: OutlineInputBorder(),
                                      ),
                                    ),
                                  ),
                                  const SizedBox(width: 16),
                                  Expanded(
                                    child: TextFormField(
                                      controller: subjectCtrl,
                                      decoration: InputDecoration(
                                        labelText: AppLocalizations.of(context).aNotificationTemplatesAdminPageSubjectOptional,
                                        hintText: AppLocalizations.of(context).ntfAdmNotificationSubject,
                                        prefixIcon: Icon(Icons.subject),
                                        border: OutlineInputBorder(),
                                      ),
                                    ),
                                  ),
                                ],
                              ),
                              const SizedBox(height: 16),
                              TextFormField(
                                controller: bodyCtrl,
                                decoration: InputDecoration(
                                  labelText: AppLocalizations.of(context).aNotificationTemplatesAdminPageBody2,
                                  hintText: AppLocalizations.of(context).aNotificationTemplatesAdminPageTextUsingAJinja2Template,
                                  prefixIcon: Icon(Icons.text_fields),
                                  border: OutlineInputBorder(),
                                  alignLabelWithHint: true,
                                ),
                                minLines: 6,
                                maxLines: 12,
                                validator: (v) => (v == null || v.isEmpty) ? AppLocalizations.of(context).aiVoiceAdminRequired : null,
                              ),
                              const SizedBox(height: 16),
                              Card(
                                color: Theme.of(context).colorScheme.surfaceVariant,
                                child: SwitchListTile(
                                  title: Text(AppLocalizations.of(context).isActive),
                                  subtitle: Text(AppLocalizations.of(context).aNotificationTemplatesAdminPageThisTemplateIsUsedForSending),
                                  value: isActive,
                                  onChanged: (v) {
                                    setState(() {
                                      isActive = v;
                                    });
                                  },
                                  secondary: Icon(
                                    isActive ? Icons.check_circle : Icons.cancel,
                                    color: isActive ? SemanticColorResolver.positive(context) : SemanticColorResolver.negative(context),
                                  ),
                                ),
                              ),
                              const SizedBox(height: 16),
                              ExpansionTile(
                                title: Text(AppLocalizations.of(context).aNotificationTemplatesAdminPagePreviewParameters),
                                subtitle: Text(AppLocalizations.of(context).aNotificationTemplatesAdminPageTryTheTemplateWithSampleValues),
                                leading: const Icon(Icons.settings_input_component, size: 20),
                                initiallyExpanded: false,
                                children: [
                                  Padding(
                                    padding: const EdgeInsets.all(16.0),
                                    child: Column(
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: [
                                        Text(
                                          AppLocalizations.of(context).ntfAdmParametersJson,
                                          style: TextStyle(fontWeight: FontWeight.bold),
                                        ),
                                        const SizedBox(height: 8),
                                        TextFormField(
                                          controller: contextCtrl,
                                          decoration: InputDecoration(
                                            hintText: AppLocalizations.of(context).ntfAdmCode31524UserNameAli,
                                            prefixIcon: const Icon(Icons.code),
                                            border: const OutlineInputBorder(),
                                            helperText: AppLocalizations.of(context).ntfAdmExampleCode31524UserNameAli,
                                          ),
                                          minLines: 4,
                                          maxLines: 8,
                                          style: const TextStyle(fontFamily: 'monospace'),
                                          textDirection: TextDirection.ltr,
                                          textAlign: TextAlign.left,
                                        ),
                                      ],
                                    ),
                                  ),
                                ],
                              ),
                              const SizedBox(height: 16),
                              OutlinedButton.icon(
                                onPressed: () async {
                                  try {
                                    // Parse کردن JSON context
                                    Map<String, dynamic> previewContext = const <String, dynamic>{};
                                    try {
                                      if (contextCtrl.text.trim().isNotEmpty) {
                                        previewContext = Map<String, dynamic>.from(
                                          jsonDecode(contextCtrl.text.trim()) as Map,
                                        );
                                      }
                                    } catch (e) {
                                      if (!context.mounted) return;
                                      SnackBarHelper.showError(
                                        context,
                                        message:
                                            AppLocalizations.of(context).ntfAdmJsonFormatErrorP0('${ErrorExtractor.forContext(e, context)}'),
                                      );
                                      return;
                                    }

                                    final res = await _svc.preview(
                                      channel: selectedChannel ?? '',
                                      subject: subjectCtrl.text.trim().isEmpty
                                          ? null
                                          : subjectCtrl.text.trim(),
                                      body: bodyCtrl.text,
                                      context: previewContext,
                                    );
                                    if (!context.mounted) return;
                                    await _showPreviewDialog(res);
                                  } catch (e) {
                                    if (!context.mounted) return;
                                    SnackBarHelper.showError(
                                      context,
                                      message:
                                          AppLocalizations.of(context).ntfLeftPreviewErrorP0('${ErrorExtractor.forContext(e, context)}'),
                                    );
                                  }
                                },
                                icon: const Icon(Icons.visibility, size: 18),
                                label: Text(AppLocalizations.of(context).reportTemplatePreviewTitle),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                    const Divider(height: 32),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.end,
                      children: [
                        TextButton(
                          onPressed: () => Navigator.of(context).pop(false),
                          child: Text(AppLocalizations.of(context).cancel),
                        ),
                        const SizedBox(width: 8),
                        FilledButton.icon(
                          onPressed: () async {
                            if (!formKey.currentState!.validate()) return;
                            try {
                              final eventKey = getEventKey();
                              if (item == null) {
                                await _svc.create(
                                  eventKey: eventKey,
                                  channel: selectedChannel ?? '',
                                  locale: localeCtrl.text.trim().isEmpty
                                      ? null
                                      : localeCtrl.text.trim(),
                                  subject: subjectCtrl.text.trim().isEmpty
                                      ? null
                                      : subjectCtrl.text.trim(),
                                  body: bodyCtrl.text,
                                  isActive: isActive,
                                );
                              } else {
                                await _svc.update(
                                  id: item.id,
                                  eventKey: eventKey,
                                  channel: selectedChannel ?? '',
                                  locale: localeCtrl.text.trim().isEmpty
                                      ? null
                                      : localeCtrl.text.trim(),
                                  subject: subjectCtrl.text.trim().isEmpty
                                      ? null
                                      : subjectCtrl.text.trim(),
                                  body: bodyCtrl.text,
                                  isActive: isActive,
                                );
                              }
                              if (!context.mounted) return;
                              Navigator.of(context).pop(true);
                              if (mounted) {
                                SnackBarHelper.showSuccess(
                                  context,
                                  message: item == null ? AppLocalizations.of(context).ntfAdmTemplateCreated : AppLocalizations.of(context).ntfAdmTemplateUpdated,
                                );
                                // Refresh table by calling refresh method
                                final state = _tableKey.currentState;
                                if (state != null) {
                                  (state as dynamic).refresh();
                                }
                              }
                            } catch (e) {
                              if (!context.mounted) return;
                              SnackBarHelper.showError(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'));
                            }
                          },
                          icon: const Icon(Icons.save, size: 18),
                          label: Text(AppLocalizations.of(context).save),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            );
          },
        );
      },
    );
  }

  Future<void> _deleteTemplate(NotificationTemplate item) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        icon: Icon(Icons.warning_amber_rounded, color: SemanticColorResolver.warning(dialogContext), size: 40),
        title: Text(AppLocalizations.of(context).reportTemplateDeleteConfirmTitle),
        content: Text(AppLocalizations.of(context).aNotificationTemplatesAdminPageDeleteTheP0P1TemplateThis('${item.eventKey}', '${item.channel}')),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: Text(AppLocalizations.of(context).cancel),
          ),
          FilledButton(
            onPressed: () => Navigator.of(dialogContext).pop(true),
            style: FilledButton.styleFrom(backgroundColor: SemanticColorResolver.negative(dialogContext)),
            child: Text(AppLocalizations.of(context).reportTemplateDelete),
          ),
        ],
      ),
    );

    if (confirmed != true) return;

    try {
      await _svc.delete(item.id);
      if (mounted) {
        SnackBarHelper.showSuccess(context, message: AppLocalizations.of(context).aNotificationTemplatesAdminPageTemplateDeleted);
        // Refresh table by calling refresh method
        final state = _tableKey.currentState;
        if (state != null) {
          (state as dynamic).refresh();
        }
      }
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'));
      }
    }
  }

  Future<void> _showBodyDialog(NotificationTemplate item) async {
    await showDialog(
      context: context,
      builder: (context) => Dialog(
        child: Container(
          width: 700,
          constraints: const BoxConstraints(maxHeight: 600),
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  const Icon(Icons.description, size: 28),
                  const SizedBox(width: 12),
                  Text(
                    AppLocalizations.of(context).aNotificationTemplatesAdminPageBody,
                    style: Theme.of(context).textTheme.titleLarge?.copyWith(
                          fontWeight: FontWeight.bold,
                        ),
                  ),
                  const Spacer(),
                  IconButton(
                    icon: const Icon(Icons.close),
                    onPressed: () => Navigator.of(context).pop(),
                  ),
                ],
              ),
              const Divider(height: 32),
              if (item.subject != null && item.subject!.isNotEmpty) ...[
                Text(
                  AppLocalizations.of(context).ntfLeftSubject2,
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(
                        fontWeight: FontWeight.bold,
                      ),
                ),
                const SizedBox(height: 8),
                Container(
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: Theme.of(context).colorScheme.surfaceVariant,
                    borderRadius: BorderRadius.circular(8),
                  ),
                  child: Text(item.subject!),
                ),
                const SizedBox(height: 16),
              ],
              Text(
                AppLocalizations.of(context).aNotificationModerationQueuePageContent,
                style: Theme.of(context).textTheme.titleMedium?.copyWith(
                      fontWeight: FontWeight.bold,
                    ),
              ),
              const SizedBox(height: 8),
              Expanded(
                child: Container(
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: Theme.of(context).colorScheme.surfaceVariant,
                    borderRadius: BorderRadius.circular(8),
                  ),
                  child: SingleChildScrollView(
                    child: SelectableText(
                      item.body,
                      style: const TextStyle(fontFamily: 'monospace'),
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 16),
              Row(
                mainAxisAlignment: MainAxisAlignment.end,
                children: [
                  TextButton(
                    onPressed: () => Navigator.of(context).pop(),
                    child: Text(AppLocalizations.of(context).close),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }

  Future<void> _showPreviewDialog(Map<String, dynamic> preview) async {
    await showDialog(
      context: context,
      builder: (context) => Dialog(
        child: Container(
          width: 700,
          constraints: const BoxConstraints(maxHeight: 600),
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Icon(Icons.preview, size: 28, color: SemanticColorResolver.info(context)),
                  const SizedBox(width: 12),
                  Text(
                    AppLocalizations.of(context).reportTemplatePreviewTitle,
                    style: Theme.of(context).textTheme.titleLarge?.copyWith(
                          fontWeight: FontWeight.bold,
                        ),
                  ),
                  const Spacer(),
                  IconButton(
                    icon: const Icon(Icons.close),
                    onPressed: () => Navigator.of(context).pop(),
                  ),
                ],
              ),
              const Divider(height: 32),
              Text(
                AppLocalizations.of(context).ntfAdmChannelP0('${preview['channel'] ?? ''}'),
                style: Theme.of(context).textTheme.titleMedium,
              ),
              const SizedBox(height: 16),
              if ((preview['subject'] ?? '').toString().isNotEmpty) ...[
                Text(
                  AppLocalizations.of(context).ntfLeftSubject2,
                  style: Theme.of(context).textTheme.titleSmall?.copyWith(
                        fontWeight: FontWeight.bold,
                      ),
                ),
                const SizedBox(height: 8),
                Container(
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: Theme.of(context).colorScheme.surfaceVariant,
                    borderRadius: BorderRadius.circular(8),
                  ),
                  child: Text(preview['subject']?.toString() ?? ''),
                ),
                const SizedBox(height: 16),
              ],
              Text(
                AppLocalizations.of(context).aNotificationModerationQueuePageContent,
                style: Theme.of(context).textTheme.titleSmall?.copyWith(
                      fontWeight: FontWeight.bold,
                    ),
              ),
              const SizedBox(height: 8),
              Expanded(
                child: Container(
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: Theme.of(context).colorScheme.surfaceVariant,
                    borderRadius: BorderRadius.circular(8),
                  ),
                  child: SingleChildScrollView(
                    child: SelectableText(
                      preview['body']?.toString() ?? '',
                      style: const TextStyle(fontFamily: 'monospace'),
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 16),
              Row(
                mainAxisAlignment: MainAxisAlignment.end,
                children: [
                  TextButton(
                    onPressed: () => Navigator.of(context).pop(),
                    child: Text(AppLocalizations.of(context).close),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}
