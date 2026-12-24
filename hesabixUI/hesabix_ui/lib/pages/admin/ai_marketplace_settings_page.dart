import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:flutter/services.dart';

import '../../core/api_client.dart';
import '../../services/system_settings_service.dart';
import '../../utils/error_extractor.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';
import 'admin_compact_scaffold.dart';
import '../../theme/tokens/extensions.dart';

/// تنظیمات مارکت‌پلیس مهارت‌های AI (سهم ناشر و …)
class AIMarketplaceSettingsPage extends StatefulWidget {
  final bool embedded;
  const AIMarketplaceSettingsPage({super.key, this.embedded = false});

  @override
  State<AIMarketplaceSettingsPage> createState() => _AIMarketplaceSettingsPageState();
}

class _AIMarketplaceSettingsPageState extends State<AIMarketplaceSettingsPage> {
  final _formKey = GlobalKey<FormState>();
  final _sharePercentCtrl = TextEditingController();
  late final SystemSettingsService _service;

  bool _loading = true;
  bool _saving = false;
  String? _error;
  double _defaultShare = 70;

  @override
  void initState() {
    super.initState();
    _service = SystemSettingsService(ApiClient());
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final data = await _service.getMarketplaceSettings();
      _defaultShare = (data['default_publisher_share_percent'] as num?)?.toDouble() ?? 70;
      final share = data['publisher_share_percent'];
      _sharePercentCtrl.text = share?.toString() ?? _defaultShare.toString();
    } catch (e) {
      if (mounted) {
        _error = ErrorExtractor.forContext(e, context);
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _save() async {
    if (!(_formKey.currentState?.validate() ?? false)) return;
    setState(() => _saving = true);
    try {
      final share = double.parse(_sharePercentCtrl.text.trim().replaceAll(',', '.'));
      await _service.updateMarketplaceSettings(publisherSharePercent: share);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(appL10n().saved), backgroundColor: SemanticColorResolver.positive(context)),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(ErrorExtractor.forContext(e, context)),
            backgroundColor: SemanticColorResolver.negative(context),
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  void dispose() {
    _sharePercentCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final share = double.tryParse(_sharePercentCtrl.text.replaceAll(',', '.')) ?? _defaultShare;
    final platformShare = (100 - share).clamp(0, 100);

    return Scaffold(
      appBar: aiHubAppBar(
        embedded: widget.embedded,
        title: Text(appL10n().aAiMarketplaceSettingsPageSkillsMarketplace),
        actions: [
          IconButton(
            tooltip: appL10n().save,
            onPressed: _saving ? null : _save,
            icon: _saving
                ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                : const Icon(Icons.save_outlined, size: 20),
          ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Center(
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text(_error!, style: theme.textTheme.bodyLarge?.copyWith(color: theme.colorScheme.error)),
                      const SizedBox(height: 12),
                      FilledButton.icon(
                        onPressed: _load,
                        icon: const Icon(Icons.refresh),
                        label: Text(appL10n().loanFacilityRetry),
                      ),
                    ],
                  ),
                )
              : Padding(
                  padding: context.settingsHub.pagePadding,
                  child: Form(
                    key: _formKey,
                    child: ListView(
                      children: [
                        Text(
                          appL10n().aAiMarketplaceSettingsPageSkillPublisherRevenueShare,
                          style: context.settingsHub.cardTitleStyle(theme.textTheme, color: theme.colorScheme.onSurface),
                        ),
                        const SizedBox(height: 6),
                        Text(
                          appL10n().aAiMarketplaceSettingsPageOnAPaidSkillPurchaseThis('${_defaultShare}'),
                          style: context.settingsHub.cardSubtitleStyle(theme.textTheme, color: theme.colorScheme.onSurfaceVariant),
                        ),
                        const SizedBox(height: 10),
                        TextFormField(
                          controller: _sharePercentCtrl,
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                          inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[\d.,]'))],
                          decoration: InputDecoration(
                            isDense: true,
                            labelText: appL10n().aAiMarketplaceSettingsPagePublisherSharePercent0To100,
                            prefixIcon: const Icon(Icons.percent),
                            border: const OutlineInputBorder(),
                          ),
                          validator: (value) {
                            final text = (value ?? '').trim();
                            if (text.isEmpty) return appL10n().aiVoiceAdminRequired;
                            final v = double.tryParse(text.replaceAll(',', '.'));
                            if (v == null) return appL10n().repairShopEnterValidNumber;
                            if (v < 0 || v > 100) return appL10n().aAiMarketplaceSettingsPageValueMustBeBetween0And;
                            return null;
                          },
                          onChanged: (_) => setState(() {}),
                        ),
                        const SizedBox(height: 10),
                        Card(
                          child: Padding(
                            padding: const EdgeInsets.all(12),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  appL10n().aAiMarketplaceSettingsPageSplitPreviewForA100000,
                                  style: context.settingsHub.cardTitleStyle(theme.textTheme, color: theme.colorScheme.onSurface),
                                ),
                                const SizedBox(height: 6),
                                Text('${appL10n().aAiMarketplaceSettingsPagePublisher}: ${(100000 * share / 100).toStringAsFixed(0)}'),
                                Text('${appL10n().personSocialPlatform}: ${(100000 * platformShare / 100).toStringAsFixed(0)}'),
                              ],
                            ),
                          ),
                        ),
                        const SizedBox(height: 12),
                        FilledButton.icon(
                          onPressed: _saving ? null : _save,
                          icon: const Icon(Icons.save, size: 18),
                          label: Text(_saving ? appL10n().adminStorageSaveInProgress : appL10n().save),
                        ),
                      ],
                    ),
                  ),
                ),
    );
  }
}
