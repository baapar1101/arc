import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

import '../../core/api_client.dart';
import '../../services/system_settings_service.dart';
import '../../utils/error_extractor.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';
import 'admin_compact_scaffold.dart';
import '../../theme/tokens/extensions.dart';

class ShareLinkSettingsPage extends StatefulWidget {
  const ShareLinkSettingsPage({super.key});

  @override
  State<ShareLinkSettingsPage> createState() => _ShareLinkSettingsPageState();
}

class _ShareLinkSettingsPageState extends State<ShareLinkSettingsPage> {
  final _formKey = GlobalKey<FormState>();
  final _urlController = TextEditingController();
  final _feePercentController = TextEditingController();
  late final SystemSettingsService _service;

  bool _loading = true;
  bool _saving = false;
  String? _error;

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
      final data = await _service.getShareLinkSettings();
      _urlController.text = (data['public_app_url'] ?? '').toString();
      final fee = data['invoice_gateway_fee_percent'];
      if (fee != null) {
        _feePercentController.text = fee.toString();
      } else {
        _feePercentController.text = '0';
      }
    } catch (e) {
      if (mounted) {
        _error = ErrorExtractor.forContext(e, context);
      }
    } finally {
      if (mounted) {
        setState(() => _loading = false);
      }
    }
  }

  Future<void> _save() async {
    if (!(_formKey.currentState?.validate() ?? false)) return;
    setState(() => _saving = true);
    try {
      final feeText = _feePercentController.text.trim();
      double? feeVal;
      if (feeText.isEmpty) {
        feeVal = 0;
      } else {
        feeVal = double.tryParse(feeText.replaceAll(',', '.'));
        if (feeVal == null) {
          throw Exception(appL10n().aShareLinkSettingsPageInvalidFeePercent);
        }
      }
      await _service.updateShareLinkSettings(
        _urlController.text.trim(),
        invoiceGatewayFeePercent: feeVal,
      );
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(appL10n().saved), backgroundColor: SemanticColorResolver.positive(context)),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              '${appL10n().aShareLinkSettingsPageCouldNotSave}: ${ErrorExtractor.forContext(e, context)}',
            ),
            backgroundColor: SemanticColorResolver.negative(context),
          ),
        );
      }
    } finally {
      if (mounted) {
        setState(() => _saving = false);
      }
    }
  }

  @override
  void dispose() {
    _urlController.dispose();
    _feePercentController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return AdminCompactScaffold(
      title: appL10n().aShareLinkSettingsPageShareLinks,
      subtitle: appL10n().aShareLinkSettingsPageLimitsAndLifetimeOfFileShare,
      actions: [
        IconButton(
          tooltip: appL10n().save,
          onPressed: _saving ? null : _save,
          icon: _saving
              ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
              : const Icon(Icons.save_outlined, size: 20),
        ),
      ],
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Center(
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text(_error!, style: theme.textTheme.bodyLarge?.copyWith(color: theme.colorScheme.error)),
                      const SizedBox(height: 12),
                      FilledButton.icon(onPressed: _load, icon: const Icon(Icons.refresh), label: Text(appL10n().loanFacilityRetry)),
                    ],
                  ),
                )
              : Padding(
                  padding: context.settingsHub.pagePadding,
                  child: Form(
                    key: _formKey,
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          appL10n().aShareLinkSettingsPagePublicAppBaseUrl,
                          style: context.settingsHub.cardTitleStyle(theme.textTheme, color: theme.colorScheme.onSurface),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          appL10n().aShareLinkSettingsPageEnterTheDomainPublicIsAdded,
                          style: context.settingsHub.cardSubtitleStyle(theme.textTheme, color: theme.colorScheme.onSurfaceVariant),
                        ),
                        const SizedBox(height: 12),
                        TextFormField(
                          controller: _urlController,
                          decoration: InputDecoration(
                            labelText: appL10n().aShareLinkSettingsPageBaseUrl,
                            prefixIcon: const Icon(Icons.link),
                            border: const OutlineInputBorder(),
                            isDense: true,
                          ),
                          validator: (value) {
                            final text = (value ?? '').trim();
                            if (text.isEmpty) {
                              return appL10n().aShareLinkSettingsPageUrlIsRequired;
                            }
                            final lower = text.toLowerCase();
                            if (!lower.startsWith('http://') && !lower.startsWith('https://')) {
                              return appL10n().payPageDomainUrlInvalid;
                            }
                            if (lower.endsWith('/public')) {
                              return appL10n().aShareLinkSettingsPagePublicIsAddedAutomatically;
                            }
                            return null;
                          },
                        ),
                        const SizedBox(height: 20),
                        Text(
                          appL10n().aShareLinkSettingsPageInvoiceLinkPayment,
                          style: context.settingsHub.cardTitleStyle(theme.textTheme, color: theme.colorScheme.onSurface),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          appL10n().aShareLinkSettingsPageGatewayFeePercentWhenACustomer,
                          style: context.settingsHub.cardSubtitleStyle(theme.textTheme, color: theme.colorScheme.onSurfaceVariant),
                        ),
                        const SizedBox(height: 12),
                        TextFormField(
                          controller: _feePercentController,
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                          decoration: InputDecoration(
                            labelText: appL10n().aShareLinkSettingsPageFeePercent0100,
                            prefixIcon: const Icon(Icons.percent),
                            border: const OutlineInputBorder(),
                            isDense: true,
                          ),
                          validator: (value) {
                            final text = (value ?? '').trim();
                            if (text.isEmpty) return null;
                            final v = double.tryParse(text.replaceAll(',', '.'));
                            if (v == null) return appL10n().repairShopEnterValidNumber;
                            if (v < 0 || v > 100) return appL10n().aAiMarketplaceSettingsPageValueMustBeBetween0And;
                            return null;
                          },
                        ),
                        const SizedBox(height: 16),
                        FilledButton.icon(
                          onPressed: _saving ? null : _save,
                          icon: const Icon(Icons.save, size: 18),
                          label: Text(_saving ? appL10n().aShareLinkSettingsPageSaving : appL10n().save),
                        ),
                      ],
                    ),
                  ),
                ),
    );
  }
}

