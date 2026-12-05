import 'package:hesabix_ui/theme/glass.dart';
import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/services/ai_service.dart';
import 'package:hesabix_ui/models/ai_models.dart';
import '../../utils/snackbar_helper.dart';
import 'admin_compact_scaffold.dart';

class AIPromptsAdminPage extends StatefulWidget {
  final bool embedded;
  const AIPromptsAdminPage({super.key, this.embedded = false});

  @override
  State<AIPromptsAdminPage> createState() => _AIPromptsAdminPageState();
}

class _AIPromptsAdminPageState extends State<AIPromptsAdminPage> {
  late final AIService _aiService;
  bool _loading = true;
  String? _error;
  List<AIPrompt> _prompts = [];
  String? _selectedCategory;

  static const _categoryKeys = [
    'chat',
    'auxiliary',
    'support',
    'crm',
    'moderation',
    'scheduled',
    'insight',
    'memory',
  ];

  String _categoryLabel(String? key) {
    switch (key) {
      case 'chat':
        return appL10n().aAiPromptsAdminPageMainChat;
      case 'auxiliary':
        return appL10n().aAiPromptsAdminPageAuxiliary;
      case 'support':
        return appL10n().support;
      case 'crm':
        return 'CRM';
      case 'moderation':
        return appL10n().aAiPromptsAdminPageModeration;
      case 'scheduled':
        return appL10n().aAiPromptsAdminPageScheduled;
      case 'insight':
        return appL10n().aAiPromptsAdminPageInsight;
      case 'memory':
        return appL10n().aAiPromptsAdminPageMemory;
      default:
        return key ?? '—';
    }
  }

  @override
  void initState() {
    super.initState();
    final api = ApiClient();
    _aiService = AIService(api);
    _load();
  }

  Future<void> _load({String? category}) async {
    setState(() {
      _loading = true;
      _error = null;
      _selectedCategory = category;
    });
    try {
      final prompts = await _aiService.listDefaultPrompts(category: category);
      setState(() {
        _prompts = prompts;
        _loading = false;
      });
    } catch (e) {
      setState(() {
        _error = ErrorExtractor.forContext(e, context);
        _loading = false;
      });
    }
  }

  Future<void> _showPromptFormDialog(AIPrompt prompt) async {
    final formKey = GlobalKey<FormState>();
    final contentController = TextEditingController(text: prompt.content);
    final promptKey = prompt.promptKey;
    if (promptKey == null) return;

    await showGlassDialog(
      context: context,
      builder: (context) => Dialog(
        child: Container(
          width: MediaQuery.of(context).size.width * 0.9,
          constraints: const BoxConstraints(maxWidth: 900, maxHeight: 760),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                padding: const EdgeInsets.all(20),
                decoration: BoxDecoration(
                  color: Theme.of(context).colorScheme.primary,
                  borderRadius: const BorderRadius.only(
                    topLeft: Radius.circular(12),
                    topRight: Radius.circular(12),
                  ),
                ),
                child: Row(
                  children: [
                    Expanded(
                      child: Text(
                        prompt.title ?? promptKey,
                        style: Theme.of(context).textTheme.titleLarge?.copyWith(
                              color: Theme.of(context).colorScheme.onPrimary,
                            ),
                      ),
                    ),
                    IconButton(
                      icon: const Icon(Icons.close),
                      color: Theme.of(context).colorScheme.onPrimary,
                      onPressed: () => Navigator.pop(context),
                    ),
                  ],
                ),
              ),
              Flexible(
                child: SingleChildScrollView(
                  padding: const EdgeInsets.all(24),
                  child: Form(
                    key: formKey,
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Text('${appL10n().columnKey}: $promptKey'),
                        const SizedBox(height: 8),
                        Text('${appL10n().procCategory}: ${_categoryLabel(prompt.category)}'),
                        const SizedBox(height: 8),
                        Text(
                          '${appL10n().aAiPromptsAdminPageSource}: ${prompt.source == 'database' ? appL10n().aAiPromptsAdminPageDatabase : appL10n().aAiPromptsAdminPageCodeDefault}',
                        ),
                        const SizedBox(height: 12),
                        TextFormField(
                          controller: contentController,
                          decoration: InputDecoration(
                            isDense: true,
                            labelText: appL10n().aAiPromptsAdminPagePromptText,
                            alignLabelWithHint: true,
                            border: const OutlineInputBorder(),
                          ),
                          maxLines: 18,
                          validator: (v) => (v?.isEmpty ?? true) ? appL10n().aAiPlansAdminPageRequired : null,
                        ),
                      ],
                    ),
                  ),
                ),
              ),
              Container(
                padding: const EdgeInsets.all(16),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.end,
                  children: [
                    TextButton(
                      onPressed: () => Navigator.pop(context),
                      child: Text(appL10n().aiVoiceAdminCancel),
                    ),
                    const SizedBox(width: 12),
                    OutlinedButton(
                      onPressed: () async {
                        try {
                          await _aiService.resetDefaultPrompt(promptKey);
                          if (!context.mounted) return;
                          Navigator.pop(context);
                          _load(category: _selectedCategory);
                          SnackBarHelper.showSuccess(context, message: appL10n().aAiPromptsAdminPageRestoredToTheCodeDefault);
                        } catch (e) {
                          if (!context.mounted) return;
                          SnackBarHelper.showError(
                            context,
                            message: '${appL10n().error}: ${ErrorExtractor.forContext(e, context)}',
                          );
                        }
                      },
                      child: Text(appL10n().aAiPromptsAdminPageRestoreDefault),
                    ),
                    const SizedBox(width: 12),
                    FilledButton(
                      onPressed: () async {
                        if (!formKey.currentState!.validate()) return;
                        try {
                          await _aiService.updateDefaultPromptByKey(
                            promptKey,
                            contentController.text.trim(),
                          );
                          if (!context.mounted) return;
                          Navigator.pop(context);
                          _load(category: _selectedCategory);
                          SnackBarHelper.showSuccess(context, message: appL10n().saved);
                        } catch (e) {
                          if (!context.mounted) return;
                          SnackBarHelper.showError(
                            context,
                            message: '${appL10n().error}: ${ErrorExtractor.forContext(e, context)}',
                          );
                        }
                      },
                      child: Text(appL10n().save),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    if (_loading) {
      return Scaffold(
        appBar: aiHubAppBar(
          embedded: widget.embedded,
          title: Text(appL10n().aAiPromptsAdminPageDefaultPrompts),
        ),
        body: const Center(child: CircularProgressIndicator()),
      );
    }

    return Scaffold(
      appBar: aiHubAppBar(
        embedded: widget.embedded,
        title: Text(appL10n().aAiPromptsAdminPageDefaultPrompts),
      ),
      body: Column(
        children: [
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              border: Border(bottom: BorderSide(color: theme.dividerColor)),
            ),
            child: Wrap(
              spacing: 8,
              runSpacing: 8,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                Text(appL10n().procCategory),
                ChoiceChip(
                  label: Text(appL10n().expiryReportAllStatuses),
                  visualDensity: VisualDensity.compact,
                  selected: _selectedCategory == null,
                  onSelected: (_) => _load(),
                ),
                ..._categoryKeys.map(
                  (key) => ChoiceChip(
                    label: Text(_categoryLabel(key)),
                    visualDensity: VisualDensity.compact,
                    selected: _selectedCategory == key,
                    onSelected: (_) => _load(category: key),
                  ),
                ),
              ],
            ),
          ),
          Expanded(
            child: _error != null && _prompts.isEmpty
                ? Center(
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        Text('${appL10n().error}: $_error'),
                        const SizedBox(height: 12),
                        FilledButton(
                          onPressed: () => _load(category: _selectedCategory),
                          child: Text(appL10n().loanFacilityRetry),
                        ),
                      ],
                    ),
                  )
                : RefreshIndicator(
                    onRefresh: () => _load(category: _selectedCategory),
                    child: ListView.builder(
                      padding: const EdgeInsets.all(16),
                      itemCount: _prompts.length,
                      itemBuilder: (context, index) {
                        final prompt = _prompts[index];
                        final sourceLabel =
                            prompt.source == 'database'
                                ? appL10n().aAiPromptsAdminPageDatabase
                                : appL10n().aAiPromptsAdminPageCodeDefault;
                        return Card(
                          margin: const EdgeInsets.only(bottom: 12),
                          child: ExpansionTile(
                            title: Text(prompt.title ?? prompt.promptKey ?? '-'),
                            subtitle: Text(
                              '${_categoryLabel(prompt.category)} • $sourceLabel • ${prompt.promptKey ?? ''}',
                            ),
                            trailing: IconButton(
                              icon: const Icon(Icons.edit),
                              onPressed: () => _showPromptFormDialog(prompt),
                            ),
                            children: [
                              Padding(
                                padding: const EdgeInsets.all(16),
                                child: Text(
                                  prompt.content,
                                  style: theme.textTheme.bodyMedium,
                                ),
                              ),
                            ],
                          ),
                        );
                      },
                    ),
                  ),
          ),
        ],
      ),
    );
  }
}
