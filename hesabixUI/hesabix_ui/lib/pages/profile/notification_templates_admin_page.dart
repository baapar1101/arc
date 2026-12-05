import 'package:hesabix_ui/theme/glass.dart';
import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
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
      title: appL10n().aNotificationTemplatesAdminPageNotificationTemplates,
      subtitle: appL10n().aNotificationTemplatesAdminPageEventTemplatesForDeliveryChannels,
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
          appL10n().workflowFieldPersonId,
          width: ColumnWidth.small,
          textAlign: TextAlign.center,
          formatter: (item) {
            final template = item as NotificationTemplate;
            return template.id.toString();
          },
        ),
        TextColumn(
          'event_key',
          appL10n().aNotificationTemplatesAdminPageEventKey,
          width: ColumnWidth.medium,
          filterType: ColumnFilterType.text,
          formatter: (item) {
            final template = item as NotificationTemplate;
            return template.eventKey;
          },
        ),
        TextColumn(
          'channel',
          appL10n().aNotificationModerationQueuePageChannel,
          width: ColumnWidth.small,
          filterType: ColumnFilterType.multiSelect,
          filterOptions: [
            FilterOption(value: 'telegram', label: appL10n().notificationsChannelTelegram, icon: Icons.send),
            FilterOption(value: 'email', label: appL10n().email, icon: Icons.email),
            FilterOption(value: 'sms', label: appL10n().notificationsChannelSms, icon: Icons.sms),
            FilterOption(value: 'inapp', label: appL10n().aNotificationTemplatesAdminPageInApp, icon: Icons.notifications),
          ],
          formatter: (item) {
            final template = item as NotificationTemplate;
            return template.channel;
          },
        ),
        TextColumn(
          'locale',
          appL10n().language,
          width: ColumnWidth.small,
          filterType: ColumnFilterType.multiSelect,
          filterOptions: [
            FilterOption(value: 'fa', label: appL10n().persian),
            FilterOption(value: 'en', label: appL10n().aNotificationTemplatesAdminPageEnglish),
            FilterOption(value: 'ar', label: appL10n().languageArabic),
            FilterOption(value: 'tr', label: appL10n().languageTurkish),
          ],
          formatter: (item) => item.locale ?? '-',
        ),
        TextColumn(
          'subject',
          appL10n().workflowConfigFieldSubject,
          width: ColumnWidth.medium,
          formatter: (item) => item.subject ?? '-',
        ),
        CustomColumn(
          'body',
          appL10n().aNotificationTemplatesAdminPageBody,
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
                message: appL10n().aNotificationTemplatesAdminPageTapToReadTheFullText,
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
          appL10n().loanFacilitySummaryStatus,
          width: ColumnWidth.small,
          formatter: (item) => item.isActive ? appL10n().isActive : appL10n().authChannelUnavailable,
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
                  item.isActive ? appL10n().isActive : appL10n().authChannelUnavailable,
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
          appL10n().ticketCreatedAt,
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
          appL10n().updatedAt,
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
          appL10n().reportTemplateRowActions,
          width: ColumnWidth.small,
          actions: [
            DataTableAction(
              icon: Icons.edit,
              label: appL10n().reportTemplateEdit,
              onTap: (item) => _openEditDialog(item: item as NotificationTemplate),
            ),
            DataTableAction(
              icon: Icons.delete_outline,
              label: appL10n().reportTemplateDelete,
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
          label: Text(appL10n().ntfAdmCreateTemplate),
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
    final eventKeys = eventKeysFor(appL10n());
    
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
      {'value': 'telegram', 'label': appL10n().notificationsChannelTelegram, 'icon': Icons.send},
      {'value': 'email', 'label': appL10n().email, 'icon': Icons.email},
      {'value': 'sms', 'label': appL10n().notificationsChannelSms, 'icon': Icons.sms},
      {'value': 'inapp', 'label': appL10n().aNotificationTemplatesAdminPageInApp, 'icon': Icons.notifications},
    ];
    
    // تابع برای دریافت کلید رویداد نهایی
    String getEventKey() {
      if (eventKeyMode == EventKeyInputMode.selection) {
        return selectedEventKey ?? '';
      } else {
        return customEventKeyCtrl.text.trim();
      }
    }

    await showGlassDialog<bool>(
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
                          item == null ? appL10n().oaNewTemplate : appL10n().aNotificationTemplatesAdminPageEditTemplate,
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
                                  labelText: appL10n().aNotificationTemplatesAdminPageEventKey2,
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
                                  DropdownMenuItem<String>(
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
                                        Text(appL10n().ntfAdmCustom),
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
                                        ? appL10n().ntfAdmPleaseSelectAnEventKey
                                        : null;
                                  } else {
                                    return customEventKeyCtrl.text.trim().isEmpty
                                        ? appL10n().ntfAdmPleaseEnterTheEventKey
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
                                    labelText: appL10n().aNotificationTemplatesAdminPageCustomEventKey,
                                    hintText: appL10n().ntfAdmExampleInvoicePaymentReceived,
                                    prefixIcon: Icon(Icons.edit),
                                    border: OutlineInputBorder(),
                                    helperText: appL10n().aNotificationTemplatesAdminPageFormatCategoryEventName,
                                  ),
                                  textDirection: TextDirection.ltr,
                                  textAlign: TextAlign.left,
                                  validator: (v) {
                                    if (v == null || v.trim().isEmpty) {
                                      return appL10n().aiVoiceAdminRequired;
                                    }
                                    final trimmed = v.trim();
                                    if (trimmed.length > 100) {
                                      return appL10n().aNotificationTemplatesAdminPageAtMost100Characters;
                                    }
                                    if (!trimmed.contains('.')) {
                                      return appL10n().aNotificationTemplatesAdminPageMustLookLikeCategoryEventName;
                                    }
                                    if (!RegExp(r'^[a-z0-9_]+\.[a-z0-9_]+$').hasMatch(trimmed)) {
                                      return appL10n().aNotificationTemplatesAdminPageOnlyLowercaseLettersNumbersAndUnderscore;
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
                                            '${appL10n().ntfAdmNoteCustomKeysHaveNoBuilt}${appL10n().ntfAdmMakeSureYouEnteredTheKey}${appL10n().ntfAdmYouKnowTheRequiredParameters}',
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
                                                  appL10n().invTxNotes,
                                                  style: TextStyle(fontWeight: FontWeight.bold),
                                                ),
                                                Text(info.description),
                                                const SizedBox(height: 12),
                                                Text(
                                                  appL10n().ntfAdmSendTime,
                                                  style: TextStyle(fontWeight: FontWeight.bold),
                                                ),
                                                Text(info.when),
                                                const SizedBox(height: 12),
                                                Text(
                                                  appL10n().ntfAdmRecipient,
                                                  style: TextStyle(fontWeight: FontWeight.bold),
                                                ),
                                                Text(info.recipient),
                                                if (info.availableParams.isNotEmpty) ...[
                                                  const SizedBox(height: 12),
                                                  Text(
                                                    appL10n().ntfAdmAvailableParameters,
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
                                                                        appL10n().ntfAdmNoExample,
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
                                                    appL10n().ntfAdmExampleInATemplate,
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
                                                      buildExampleTemplate(info, appL10n()),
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
                                        labelText: appL10n().aNotificationTemplatesAdminPageChannel,
                                        hintText: appL10n().aNotificationTemplatesAdminPageChooseAChannel,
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
                                        if (v == null || v.isEmpty) return appL10n().aiVoiceAdminRequired;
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
                                        labelText: appL10n().aNotificationTemplatesAdminPageLanguageOptional,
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
                                        labelText: appL10n().aNotificationTemplatesAdminPageSubjectOptional,
                                        hintText: appL10n().ntfAdmNotificationSubject,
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
                                  labelText: appL10n().aNotificationTemplatesAdminPageBody2,
                                  hintText: appL10n().aNotificationTemplatesAdminPageTextUsingAJinja2Template,
                                  prefixIcon: Icon(Icons.text_fields),
                                  border: OutlineInputBorder(),
                                  alignLabelWithHint: true,
                                ),
                                minLines: 6,
                                maxLines: 12,
                                validator: (v) => (v == null || v.isEmpty) ? appL10n().aiVoiceAdminRequired : null,
                              ),
                              const SizedBox(height: 16),
                              Card(
                                color: Theme.of(context).colorScheme.surfaceVariant,
                                child: SwitchListTile(
                                  title: Text(appL10n().isActive),
                                  subtitle: Text(appL10n().aNotificationTemplatesAdminPageThisTemplateIsUsedForSending),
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
                                title: Text(appL10n().aNotificationTemplatesAdminPagePreviewParameters),
                                subtitle: Text(appL10n().aNotificationTemplatesAdminPageTryTheTemplateWithSampleValues),
                                leading: const Icon(Icons.settings_input_component, size: 20),
                                initiallyExpanded: false,
                                children: [
                                  Padding(
                                    padding: const EdgeInsets.all(16.0),
                                    child: Column(
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: [
                                        Text(
                                          appL10n().ntfAdmParametersJson,
                                          style: TextStyle(fontWeight: FontWeight.bold),
                                        ),
                                        const SizedBox(height: 8),
                                        TextFormField(
                                          controller: contextCtrl,
                                          decoration: InputDecoration(
                                            hintText: appL10n().ntfAdmCode31524UserNameAli,
                                            prefixIcon: const Icon(Icons.code),
                                            border: const OutlineInputBorder(),
                                            helperText: appL10n().ntfAdmExampleCode31524UserNameAli,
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
                                            appL10n().ntfAdmJsonFormatErrorP0('${ErrorExtractor.forContext(e, context)}'),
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
                                          appL10n().ntfLeftPreviewErrorP0('${ErrorExtractor.forContext(e, context)}'),
                                    );
                                  }
                                },
                                icon: const Icon(Icons.visibility, size: 18),
                                label: Text(appL10n().reportTemplatePreviewTitle),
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
                          child: Text(appL10n().cancel),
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
                                  message: item == null ? appL10n().ntfAdmTemplateCreated : appL10n().ntfAdmTemplateUpdated,
                                );
                                // Refresh table by calling refresh method
                                final state = _tableKey.currentState;
                                if (state != null) {
                                  (state as dynamic).refresh();
                                }
                              }
                            } catch (e) {
                              if (!context.mounted) return;
                              SnackBarHelper.showError(context, message: appL10n().docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'));
                            }
                          },
                          icon: const Icon(Icons.save, size: 18),
                          label: Text(appL10n().save),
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
    final confirmed = await showGlassDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        icon: Icon(Icons.warning_amber_rounded, color: SemanticColorResolver.warning(dialogContext), size: 40),
        title: Text(appL10n().reportTemplateDeleteConfirmTitle),
        content: Text(appL10n().aNotificationTemplatesAdminPageDeleteTheP0P1TemplateThis('${item.eventKey}', '${item.channel}')),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: Text(appL10n().cancel),
          ),
          FilledButton(
            onPressed: () => Navigator.of(dialogContext).pop(true),
            style: FilledButton.styleFrom(backgroundColor: SemanticColorResolver.negative(dialogContext)),
            child: Text(appL10n().reportTemplateDelete),
          ),
        ],
      ),
    );

    if (confirmed != true) return;

    try {
      await _svc.delete(item.id);
      if (mounted) {
        SnackBarHelper.showSuccess(context, message: appL10n().aNotificationTemplatesAdminPageTemplateDeleted);
        // Refresh table by calling refresh method
        final state = _tableKey.currentState;
        if (state != null) {
          (state as dynamic).refresh();
        }
      }
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(context, message: appL10n().docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'));
      }
    }
  }

  Future<void> _showBodyDialog(NotificationTemplate item) async {
    await showGlassDialog(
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
                    appL10n().aNotificationTemplatesAdminPageBody,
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
                  appL10n().ntfLeftSubject2,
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
                appL10n().aNotificationModerationQueuePageContent,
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
                    child: Text(appL10n().close),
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
    await showGlassDialog(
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
                    appL10n().reportTemplatePreviewTitle,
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
                appL10n().ntfAdmChannelP0('${preview['channel'] ?? ''}'),
                style: Theme.of(context).textTheme.titleMedium,
              ),
              const SizedBox(height: 16),
              if ((preview['subject'] ?? '').toString().isNotEmpty) ...[
                Text(
                  appL10n().ntfLeftSubject2,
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
                appL10n().aNotificationModerationQueuePageContent,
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
                    child: Text(appL10n().close),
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
