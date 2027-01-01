import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/models/ai_voice_models.dart';
import 'package:hesabix_ui/services/ai_service.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';
import 'admin_compact_scaffold.dart';
import '../../theme/tokens/extensions.dart';

class AIVoiceModelsAdminPage extends StatefulWidget {
  final bool embedded;
  const AIVoiceModelsAdminPage({super.key, this.embedded = false});

  @override
  State<AIVoiceModelsAdminPage> createState() => _AIVoiceModelsAdminPageState();
}

class _AIVoiceModelsAdminPageState extends State<AIVoiceModelsAdminPage> {
  late final AIService _aiService;
  bool _loading = true;
  String? _error;
  List<AIVoiceModelItem> _models = [];
  bool _allowCloud = false;
  String _conversationMode = 'pipeline';
  String _realtimeUpstream = 'auto';
  String _realtimeModel = 'gpt-realtime-2.1';
  bool _chatgptConfigured = false;
  String? _chatgptEmail;
  bool _openaiReady = false;
  final TextEditingController _cookieCtrl = TextEditingController();
  final TextEditingController _proxyCtrl = TextEditingController();
  final TextEditingController _rewriteCtrl = TextEditingController();
  final TextEditingController _upstreamCtrl = TextEditingController();

  @override
  void initState() {
    super.initState();
    _aiService = AIService(ApiClient());
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([
        _aiService.listAdminVoiceModels(),
        _aiService.getAdminVoicePolicy(),
      ]);
      if (!mounted) return;
      setState(() {
        _models = results[0] as List<AIVoiceModelItem>;
        final policy = results[1] as Map<String, dynamic>;
        _allowCloud = policy['allow_cloud_audio'] == true;
        _conversationMode = policy['conversation_mode'] as String? ?? 'pipeline';
        _realtimeUpstream = policy['realtime_upstream'] as String? ?? 'auto';
        _realtimeModel = policy['realtime_model_code'] as String? ?? 'gpt-realtime-2.1';
        _openaiReady = policy['openai_api_ready'] == true;
        _proxyCtrl.text = policy['voice_openai_proxy'] as String? ?? '';
        _rewriteCtrl.text = policy['voice_openai_rewrite_host'] as String? ?? '';
        _upstreamCtrl.text = policy['voice_openai_upstream_host'] as String? ?? '';
        final chatgpt = policy['chatgpt'];
        if (chatgpt is Map) {
          _chatgptConfigured = chatgpt['configured'] == true;
          _chatgptEmail = chatgpt['email'] as String?;
        }
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = ErrorExtractor.userMessage(e);
        _loading = false;
      });
    }
  }

  Future<void> _seed() async {
    try {
      final result = await _aiService.seedAdminVoiceModels();
      if (!mounted) return;
      final created = result['created'] ?? 0;
      SnackBarHelper.show(context, message: '$created مدل ایجاد شد');
      await _load();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    }
  }

  @override
  void dispose() {
    _cookieCtrl.dispose();
    _proxyCtrl.dispose();
    _rewriteCtrl.dispose();
    _upstreamCtrl.dispose();
    super.dispose();
  }

  Future<void> _saveConversation(String mode) async {
    try {
      await _aiService.updateAdminVoicePolicy({'conversation_mode': mode});
      if (!mounted) return;
      setState(() => _conversationMode = mode);
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    }
  }

  Future<void> _saveUpstream(String upstream) async {
    try {
      await _aiService.updateAdminVoicePolicy({'realtime_upstream': upstream});
      if (!mounted) return;
      setState(() => _realtimeUpstream = upstream);
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    }
  }

  Future<void> _saveRealtimeModel(String model) async {
    try {
      await _aiService.updateAdminVoicePolicy({'realtime_model_code': model});
      if (!mounted) return;
      setState(() => _realtimeModel = model);
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    }
  }

  Future<void> _saveCookie() async {
    final cookie = _cookieCtrl.text.trim();
    if (cookie.isEmpty) {
      SnackBarHelper.showError(context, message: 'کوکی نشست را وارد کنید');
      return;
    }
    try {
      final status = await _aiService.saveAdminChatGptVoiceSession(cookie);
      if (!mounted) return;
      _cookieCtrl.clear();
      setState(() {
        _chatgptConfigured = status['configured'] == true;
        _chatgptEmail = status['email'] as String?;
      });
      SnackBarHelper.show(context, message: 'نشست ChatGPT ذخیره شد');
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    }
  }

  Future<void> _toggleCloud(bool value) async {
    try {
      await _aiService.updateAdminVoicePolicy({'allow_cloud_audio': value});
      if (!mounted) return;
      setState(() => _allowCloud = value);
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    }
  }

  Future<void> _showEditor({AIVoiceModelItem? model}) async {
    final isEdit = model != null;
    final formKey = GlobalKey<FormState>();
    final codeCtrl = TextEditingController(text: model?.code ?? '');
    final nameCtrl = TextEditingController(text: model?.displayName ?? '');
    final modelIdCtrl = TextEditingController(text: model?.modelId ?? '');
    final voiceCtrl = TextEditingController(text: model?.voiceId ?? '');
    final descCtrl = TextEditingController(text: model?.description ?? '');
    final apiBaseCtrl = TextEditingController(
      text: model?.extra['api_base_url']?.toString() ?? '',
    );
    String kind = model?.kind ?? 'stt';
    String provider = model?.provider ?? 'local';
    String audioEndpoint =
        model?.extra['audio_endpoint']?.toString() ?? 'auto';
    bool isActive = model?.isActive ?? true;
    bool isDefault = model?.isDefault ?? false;

    await showDialog<void>(
      context: context,
      builder: (context) => StatefulBuilder(
        builder: (context, setDialogState) {
          final l10n = appL10n();
          return AlertDialog(
            title: Text(isEdit ? l10n.aiVoiceAdminEdit : l10n.aiVoiceAdminNew),
            content: SizedBox(
              width: 520,
              child: SingleChildScrollView(
                child: Form(
                  key: formKey,
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      TextFormField(
                        controller: codeCtrl,
                        enabled: !isEdit,
                        decoration: InputDecoration(labelText: l10n.aiVoiceAdminCode),
                        validator: (v) =>
                            v == null || v.trim().isEmpty ? l10n.aiVoiceAdminRequired : null,
                      ),
                      const SizedBox(height: 12),
                      TextFormField(
                        controller: nameCtrl,
                        decoration: InputDecoration(labelText: l10n.aiVoiceAdminName),
                        validator: (v) =>
                            v == null || v.trim().isEmpty ? l10n.aiVoiceAdminRequired : null,
                      ),
                      const SizedBox(height: 12),
                      DropdownButtonFormField<String>(
                        value: kind,
                        decoration: InputDecoration(labelText: l10n.aiVoiceAdminKind),
                        items: [
                          DropdownMenuItem(value: 'stt', child: Text(l10n.aiVoiceKindStt)),
                          DropdownMenuItem(value: 'tts', child: Text(l10n.aiVoiceKindTts)),
                        ],
                        onChanged: isEdit
                            ? null
                            : (v) => setDialogState(() => kind = v!),
                      ),
                      const SizedBox(height: 12),
                      DropdownButtonFormField<String>(
                        value: provider,
                        decoration: InputDecoration(labelText: l10n.aiVoiceAdminProvider),
                        items: const [
                          DropdownMenuItem(value: 'local', child: Text('Local')),
                          DropdownMenuItem(value: 'openai', child: Text('OpenAI')),
                          DropdownMenuItem(value: 'custom', child: Text('Custom / ParsPack')),
                          DropdownMenuItem(value: 'dummy', child: Text('Dummy')),
                        ],
                        onChanged: (v) => setDialogState(() => provider = v!),
                      ),
                      if (provider != 'local' && provider != 'dummy') ...[
                        const SizedBox(height: 8),
                        Text(
                          l10n.aiVoiceAdminCloudHint,
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                        const SizedBox(height: 12),
                        TextFormField(
                          controller: apiBaseCtrl,
                          decoration: InputDecoration(
                            labelText: l10n.aiVoiceAdminApiBaseUrl,
                            hintText: 'https://ai.parspack.com/v1',
                          ),
                        ),
                        const SizedBox(height: 8),
                        Text(
                          l10n.aiVoiceAdminApiKeyHint,
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                        if (kind == 'stt') ...[
                          const SizedBox(height: 12),
                          DropdownButtonFormField<String>(
                            value: ['auto', 'transcriptions', 'translations']
                                    .contains(audioEndpoint)
                                ? audioEndpoint
                                : 'auto',
                            decoration: InputDecoration(
                              labelText: l10n.aiVoiceAdminAudioEndpoint,
                            ),
                            items: [
                              DropdownMenuItem(
                                value: 'auto',
                                child: Text(l10n.aiVoiceAdminAudioAuto),
                              ),
                              DropdownMenuItem(
                                value: 'transcriptions',
                                child: Text(l10n.aiVoiceAdminAudioTranscriptions),
                              ),
                              DropdownMenuItem(
                                value: 'translations',
                                child: Text(l10n.aiVoiceAdminAudioTranslations),
                              ),
                            ],
                            onChanged: (v) =>
                                setDialogState(() => audioEndpoint = v ?? 'auto'),
                          ),
                        ],
                      ],
                      const SizedBox(height: 12),
                      TextFormField(
                        controller: modelIdCtrl,
                        decoration: InputDecoration(labelText: l10n.aiVoiceAdminModelId),
                      ),
                      const SizedBox(height: 12),
                      if (kind == 'tts')
                        TextFormField(
                          controller: voiceCtrl,
                          decoration: InputDecoration(labelText: l10n.aiVoiceAdminVoiceId),
                        ),
                      if (kind == 'tts') const SizedBox(height: 12),
                      TextFormField(
                        controller: descCtrl,
                        maxLines: 2,
                        decoration: InputDecoration(labelText: l10n.aiVoiceAdminDescription),
                      ),
                      SwitchListTile(
                        title: Text(l10n.aiVoiceAdminDefault),
                        value: isDefault,
                        onChanged: (v) => setDialogState(() => isDefault = v),
                      ),
                      SwitchListTile(
                        title: Text(l10n.aiVoiceAdminActive),
                        value: isActive,
                        onChanged: (v) => setDialogState(() => isActive = v),
                      ),
                    ],
                  ),
                ),
              ),
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(context),
                child: Text(l10n.aiVoiceAdminCancel),
              ),
              FilledButton(
                onPressed: () async {
                  if (!formKey.currentState!.validate()) return;
                  final payload = <String, dynamic>{
                    'code': codeCtrl.text.trim(),
                    'display_name': nameCtrl.text.trim(),
                    'kind': kind,
                    'provider': provider,
                    'model_id': modelIdCtrl.text.trim(),
                    'voice_id': voiceCtrl.text.trim().isEmpty
                        ? null
                        : voiceCtrl.text.trim(),
                    'description': descCtrl.text.trim().isEmpty
                        ? null
                        : descCtrl.text.trim(),
                    'is_active': isActive,
                    'is_default': isDefault,
                    'language': 'fa',
                    if (provider != 'local' && provider != 'dummy') ...{
                      'api_base_url': apiBaseCtrl.text.trim().isEmpty
                          ? null
                          : apiBaseCtrl.text.trim(),
                      'audio_endpoint': audioEndpoint,
                      'extra': {
                        if (apiBaseCtrl.text.trim().isNotEmpty)
                          'api_base_url': apiBaseCtrl.text.trim(),
                        'audio_endpoint': audioEndpoint,
                        'credential_provider':
                            provider == 'custom' ? 'custom' : provider,
                      },
                    },
                  };
                  try {
                    if (isEdit && model.id != null) {
                      await _aiService.updateAdminVoiceModel(model.id!, payload);
                    } else {
                      await _aiService.createAdminVoiceModel(payload);
                    }
                    if (!context.mounted) return;
                    Navigator.pop(context);
                    _load();
                  } catch (e) {
                    if (!context.mounted) return;
                    SnackBarHelper.showError(
                      context,
                      message: ErrorExtractor.forContext(e, context),
                    );
                  }
                },
                child: Text(isEdit ? l10n.aiVoiceAdminSave : l10n.aiVoiceAdminCreate),
              ),
            ],
          );
        },
      ),
    );
    codeCtrl.dispose();
    nameCtrl.dispose();
    modelIdCtrl.dispose();
    voiceCtrl.dispose();
    descCtrl.dispose();
    apiBaseCtrl.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final l10n = appL10n();
    return Scaffold(
      appBar: aiHubAppBar(
        embedded: widget.embedded,
        title: Text(l10n.settingsAIVoiceModels),
        actions: [
          IconButton(
            tooltip: l10n.aiVoiceAdminSeed,
            icon: const Icon(Icons.auto_fix_high, size: 20),
            onPressed: _seed,
          ),
          IconButton(
            tooltip: appL10n().workflowRefresh,
            icon: const Icon(Icons.refresh, size: 20),
            onPressed: _load,
          ),
          IconButton(
            tooltip: appL10n().aAiVoiceModelsAdminNewVoiceModel,
            icon: const Icon(Icons.add, size: 20),
            onPressed: () => _showEditor(),
          ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Center(child: Text(_error!))
              : ListView(
                  padding: context.settingsHub.pagePadding,
                  children: [
                    SwitchListTile(
                      title: Text(l10n.aiVoiceAdminAllowCloud),
                      subtitle: Text(l10n.aiVoiceAdminAllowCloudHint),
                      value: _allowCloud,
                      onChanged: _toggleCloud,
                    ),
                    const SizedBox(height: 8),
                    SwitchListTile(
                      title: const Text('گفت‌وگوی زنده'),
                      subtitle: Text(
                        _conversationMode == 'realtime'
                            ? 'Realtime روشن است. اگر نشست Cursor، ChatGPT یا کلید API نباشد، همان خط لولهٔ فعلی اجرا می‌شود.'
                            : 'خط لولهٔ فعلی (STT و TTS) روشن است.',
                      ),
                      value: _conversationMode == 'realtime',
                      onChanged: (value) => _saveConversation(value ? 'realtime' : 'pipeline'),
                    ),
                    if (_conversationMode == 'realtime') ...[
                      const SizedBox(height: 8),
                      DropdownButtonFormField<String>(
                        value: _realtimeUpstream,
                        decoration: const InputDecoration(
                          labelText: 'مسیر Realtime',
                          helperText: 'خودکار: اول نشست Cursor / Grok Voice، بعد ChatGPT، بعد کلید API',
                        ),
                        items: const [
                          DropdownMenuItem(value: 'auto', child: Text('خودکار (Cursor سپس ChatGPT سپس GPT API)')),
                          DropdownMenuItem(value: 'cursor', child: Text('Grok Voice حساب Cursor')),
                          DropdownMenuItem(value: 'chatgpt', child: Text('فقط نشست ChatGPT')),
                          DropdownMenuItem(value: 'api', child: Text('فقط کلید API')),
                        ],
                        onChanged: (value) {
                          if (value != null) _saveUpstream(value);
                        },
                      ),
                      const SizedBox(height: 8),
                      DropdownButtonFormField<String>(
                        value: _realtimeModel,
                        decoration: const InputDecoration(labelText: 'مدل GPT Realtime'),
                        items: const [
                          DropdownMenuItem(value: 'gpt-realtime-2.1', child: Text('gpt-realtime-2.1')),
                          DropdownMenuItem(value: 'gpt-realtime-2.1-mini', child: Text('gpt-realtime-2.1-mini')),
                          DropdownMenuItem(value: 'gpt-realtime', child: Text('gpt-realtime')),
                        ],
                        onChanged: (value) {
                          if (value != null) _saveRealtimeModel(value);
                        },
                      ),
                      const SizedBox(height: 8),
                      Text(
                        'ChatGPT: ${_chatgptConfigured ? (_chatgptEmail ?? 'ذخیره شده') : 'نشست ندارد'}'
                        ' · API: ${_openaiReady ? 'آماده' : 'کلید OpenAI نیست'}',
                      ),
                      const SizedBox(height: 8),
                      TextField(
                        controller: _proxyCtrl,
                        decoration: const InputDecoration(
                          labelText: 'پروکسی خروج',
                          helperText: 'مثل socks5h://127.0.0.1:1080 یا http://127.0.0.1:10809',
                        ),
                      ),
                      const SizedBox(height: 8),
                      TextField(
                        controller: _rewriteCtrl,
                        decoration: const InputDecoration(
                          labelText: 'میزبان بازنویسی OpenAI',
                          helperText: 'اگر درگاه خودتان است، مثل openai.example.com. درخواست مستقیم به openai.com نمی‌رود.',
                        ),
                      ),
                      const SizedBox(height: 8),
                      TextField(
                        controller: _upstreamCtrl,
                        decoration: const InputDecoration(
                          labelText: 'Host بالادست',
                          helperText: 'فقط وقتی درگاه به هدر Host اصلی نیاز دارد.',
                        ),
                      ),
                      Align(
                        alignment: AlignmentDirectional.centerStart,
                        child: TextButton(
                          onPressed: () async {
                            try {
                              await _aiService.updateAdminVoicePolicy({
                                'voice_openai_proxy': _proxyCtrl.text.trim(),
                                'voice_openai_rewrite_host': _rewriteCtrl.text.trim(),
                                'voice_openai_upstream_host': _upstreamCtrl.text.trim(),
                              });
                              if (!mounted) return;
                              SnackBarHelper.show(context, message: 'پروکسی صوت ذخیره شد');
                            } catch (e) {
                              if (!mounted) return;
                              SnackBarHelper.showError(
                                context,
                                message: ErrorExtractor.forContext(e, context),
                              );
                            }
                          },
                          child: const Text('ذخیرهٔ پروکسی'),
                        ),
                      ),
                      const SizedBox(height: 8),
                      TextField(
                        controller: _cookieCtrl,
                        obscureText: true,
                        decoration: const InputDecoration(
                          labelText: 'کوکی نشست ChatGPT',
                          helperText: 'فقط وقتی می‌خواهید هزینه از اشتراک ChatGPT کم شود. کلید API مدل GPT جداگانه در تنظیمات هوش مصنوعی است.',
                        ),
                      ),
                      Align(
                        alignment: AlignmentDirectional.centerStart,
                        child: Wrap(
                          spacing: 8,
                          children: [
                            TextButton(onPressed: _saveCookie, child: const Text('ذخیرهٔ نشست')),
                            if (_chatgptConfigured)
                              TextButton(
                                onPressed: () async {
                                  try {
                                    final status = await _aiService.saveAdminChatGptVoiceSession('');
                                    if (!mounted) return;
                                    setState(() {
                                      _chatgptConfigured = status['configured'] == true;
                                      _chatgptEmail = status['email'] as String?;
                                    });
                                  } catch (e) {
                                    if (!mounted) return;
                                    SnackBarHelper.showError(
                                      context,
                                      message: ErrorExtractor.forContext(e, context),
                                    );
                                  }
                                },
                                child: const Text('پاک کردن نشست'),
                              ),
                          ],
                        ),
                      ),
                    ],
                    const SizedBox(height: 8),
                    if (_models.isEmpty)
                      Padding(
                        padding: const EdgeInsets.all(24),
                        child: Center(child: Text(l10n.aiVoiceAdminEmpty)),
                      )
                    else
                      ..._models.map((m) {
                        return Card(
                          child: ListTile(
                            leading: CircleAvatar(
                              backgroundColor: m.isActive
                                  ? theme.colorScheme.primaryContainer
                                  : theme.colorScheme.surfaceContainerHighest,
                              child: Icon(
                                m.kind == 'tts' ? Icons.graphic_eq : Icons.mic_none,
                              ),
                            ),
                            title: Text(m.displayName),
                            subtitle: Text(
                              '${m.kind} · ${m.code} · ${m.provider} · ${m.modelId}' +
                              '${m.isCloud ? ' · cloud' : ''}' +
                              '${m.isDefault ? ' · default' : ''}',
                            ),
                            trailing: Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                if (m.id != null)
                                  IconButton(
                                    tooltip: l10n.aiVoiceAdminTest,
                                    icon: const Icon(Icons.science_outlined),
                                    onPressed: () async {
                                      try {
                                        await _aiService.testAdminVoiceModel(m.id!);
                                        if (!context.mounted) return;
                                        SnackBarHelper.show(
                                          context,
                                          message: l10n.aiVoiceAdminTestOk,
                                        );
                                      } catch (e) {
                                        if (!context.mounted) return;
                                        SnackBarHelper.showError(
                                          context,
                                          message: ErrorExtractor.forContext(e, context),
                                        );
                                      }
                                    },
                                  ),
                                IconButton(
                                  icon: const Icon(Icons.edit_outlined),
                                  onPressed: () => _showEditor(model: m),
                                ),
                                IconButton(
                                  icon: const Icon(Icons.delete_outline),
                                  onPressed: m.id == null
                                      ? null
                                      : () async {
                                          try {
                                            await _aiService.deleteAdminVoiceModel(m.id!);
                                            _load();
                                          } catch (e) {
                                            if (!mounted) return;
                                            SnackBarHelper.showError(
                                              context,
                                              message: ErrorExtractor.forContext(e, context),
                                            );
                                          }
                                        },
                                ),
                              ],
                            ),
                          ),
                        );
                      }),
                  ],
                ),
    );
  }
}
