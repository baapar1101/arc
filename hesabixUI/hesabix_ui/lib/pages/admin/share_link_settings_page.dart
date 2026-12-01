import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';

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
          throw Exception(AppLocalizations.of(context).aShareLinkSettingsPageInvalidFeePercent);
        }
      }
      await _service.updateShareLinkSettings(
        _urlController.text.trim(),
        invoiceGatewayFeePercent: feeVal,
      );
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(AppLocalizations.of(context).saved), backgroundColor: SemanticColorResolver.positive(context)),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              '${AppLocalizations.of(context).aShareLinkSettingsPageCouldNotSave}: ${ErrorExtractor.forContext(e, context)}',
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
      title: AppLocalizations.of(context).aShareLinkSettingsPageShareLinks,
      subtitle: AppLocalizations.of(context).aShareLinkSettingsPageLimitsAndLifetimeOfFileShare,
      actions: [
        IconButton(
          tooltip: AppLocalizations.of(context).save,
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
                      FilledButton.icon(onPressed: _load, icon: const Icon(Icons.refresh), label: Text(AppLocalizations.of(context).loanFacilityRetry)),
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
                          AppLocalizations.of(context).aShareLinkSettingsPagePublicAppBaseUrl,
                          style: context.settingsHub.cardTitleStyle(theme.textTheme, color: theme.colorScheme.onSurface),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          AppLocalizations.of(context).aShareLinkSettingsPageEnterTheDomainPublicIsAdded,
                          style: context.settingsHub.cardSubtitleStyle(theme.textTheme, color: theme.colorScheme.onSurfaceVariant),
                        ),
                        const SizedBox(height: 12),
                        TextFormField(
                          controller: _urlController,
                          decoration: InputDecoration(
                            labelText: AppLocalizations.of(context).aShareLinkSettingsPageBaseUrl,
                            prefixIcon: const Icon(Icons.link),
                            border: const OutlineInputBorder(),
                            isDense: true,
                          ),
                          validator: (value) {
                            final text = (value ?? '').trim();
                            if (text.isEmpty) {
                              return AppLocalizations.of(context).aShareLinkSettingsPageUrlIsRequired;
                            }
                            final lower = text.toLowerCase();
                            if (!lower.startsWith('http://') && !lower.startsWith('https://')) {
                              return AppLocalizations.of(context).payPageDomainUrlInvalid;
                            }
                            if (lower.endsWith('/public')) {
                              return AppLocalizations.of(context).aShareLinkSettingsPagePublicIsAddedAutomatically;
                            }
                            return null;
                          },
                        ),
                        const SizedBox(height: 20),
                        Text(
                          AppLocalizations.of(context).aShareLinkSettingsPageInvoiceLinkPayment,
                          style: context.settingsHub.cardTitleStyle(theme.textTheme, color: theme.colorScheme.onSurface),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          AppLocalizations.of(context).aShareLinkSettingsPageGatewayFeePercentWhenACustomer,
                          style: context.settingsHub.cardSubtitleStyle(theme.textTheme, color: theme.colorScheme.onSurfaceVariant),
                        ),
                        const SizedBox(height: 12),
                        TextFormField(
                          controller: _feePercentController,
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                          decoration: InputDecoration(
                            labelText: AppLocalizations.of(context).aShareLinkSettingsPageFeePercent0100,
                            prefixIcon: const Icon(Icons.percent),
                            border: const OutlineInputBorder(),
                            isDense: true,
                          ),
                          validator: (value) {
                            final text = (value ?? '').trim();
                            if (text.isEmpty) return null;
                            final v = double.tryParse(text.replaceAll(',', '.'));
                            if (v == null) return AppLocalizations.of(context).repairShopEnterValidNumber;
                            if (v < 0 || v > 100) return AppLocalizations.of(context).aAiMarketplaceSettingsPageValueMustBeBetween0And;
                            return null;
                          },
                        ),
                        const SizedBox(height: 16),
                        FilledButton.icon(
                          onPressed: _saving ? null : _save,
                          icon: const Icon(Icons.save, size: 18),
                          label: Text(_saving ? AppLocalizations.of(context).aShareLinkSettingsPageSaving : AppLocalizations.of(context).save),
                        ),
                      ],
                    ),
                  ),
                ),
    );
  }
}

