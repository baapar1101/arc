import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/services/admin_fx_providers_service.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/utils/number_normalizer.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';
import 'admin_compact_scaffold.dart';
import '../../theme/tokens/extensions.dart';

/// مدیریت ارائه‌دهندگان نرخ ارز در سطح سیستم + مشاهده اسنپ‌شات مرکزی.
class FxProvidersAdminPage extends StatefulWidget {
  const FxProvidersAdminPage({super.key});

  @override
  State<FxProvidersAdminPage> createState() => _FxProvidersAdminPageState();
}

class _FxProvidersAdminPageState extends State<FxProvidersAdminPage> {
  late final AdminFxProvidersService _service;
  bool _loading = true;
  String? _error;
  List<Map<String, dynamic>> _providers = [];
  List<Map<String, dynamic>> _rates = [];
  bool _loadingRates = false;
  String? _busyCode;

  @override
  void initState() {
    super.initState();
    _service = AdminFxProvidersService(ApiClient());
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final items = await _service.listProviders();
      if (!mounted) return;
      setState(() {
        _providers = items;
        _loading = false;
      });
      await _loadRates();
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = ErrorExtractor.forContext(e, context);
        _loading = false;
      });
    }
  }

  Future<void> _loadRates() async {
    setState(() => _loadingRates = true);
    try {
      final items = await _service.listGlobalRates();
      if (!mounted) return;
      setState(() {
        _rates = items;
        _loadingRates = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() => _loadingRates = false);
    }
  }

  Future<void> _edit(Map<String, dynamic> p) async {
    final code = '${p['code']}';
    final nameCtrl = TextEditingController(text: '${p['display_name'] ?? ''}');
    final urlCtrl = TextEditingController(text: '${p['api_base_url'] ?? ''}');
    final keyCtrl = TextEditingController();
    final intervalCtrl = TextEditingController(
      text: '${p['fetch_interval_seconds'] ?? 900}',
    );
    final providerConfig = p['config'] is Map
        ? Map<String, dynamic>.from(p['config'] as Map)
        : <String, dynamic>{};
    var quoteUnit = '${providerConfig['quote_unit'] ?? 'IRT'}'.toUpperCase();
    var isActive = p['is_active'] == true;
    final hasKey = p['has_api_key'] == true;

    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) {
        return StatefulBuilder(
          builder: (context, setLocal) {
            return AlertDialog(
              title: Text('${AppLocalizations.of(context).reportTemplateEdit} $code'),
              content: SizedBox(
                width: 480,
                child: SingleChildScrollView(
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      TextField(
                        controller: nameCtrl,
                        decoration: InputDecoration(
                          isDense: true,
                          labelText: AppLocalizations.of(context).displayName,
                          border: const OutlineInputBorder(),
                        ),
                      ),
                      const SizedBox(height: 8),
                      TextField(
                        controller: urlCtrl,
                        decoration: InputDecoration(
                          isDense: true,
                          labelText: AppLocalizations.of(context).aiVoiceAdminApiBaseUrl,
                          border: const OutlineInputBorder(),
                        ),
                      ),
                      if (code == 'navasan') ...[
                        const SizedBox(height: 8),
                        DropdownButtonFormField<String>(
                          value: quoteUnit == 'IRR' ? 'IRR' : 'IRT',
                          decoration: InputDecoration(
                            isDense: true,
                            labelText: AppLocalizations.of(context).aFxProvidersAdminPageNavasanQuoteUnit,
                            helperText: AppLocalizations.of(context).aFxProvidersAdminPageDefaultIsTomanChangeThisOnly,
                            border: const OutlineInputBorder(),
                          ),
                          items: [
                            DropdownMenuItem(value: 'IRT', child: Text(AppLocalizations.of(context).aFxProvidersAdminPageTomanIrt)),
                            DropdownMenuItem(value: 'IRR', child: Text(AppLocalizations.of(context).aFxProvidersAdminPageRialIrr)),
                          ],
                          onChanged: (value) {
                            if (value != null) setLocal(() => quoteUnit = value);
                          },
                        ),
                      ],
                      const SizedBox(height: 8),
                      TextField(
                        controller: keyCtrl,
                        obscureText: true,
                        decoration: InputDecoration(
                          isDense: true,
                          labelText: hasKey
                              ? AppLocalizations.of(context).aFxProvidersAdminPageApiKeyEmptyKeepsTheCurrent
                              : AppLocalizations.of(context).notificationsFieldSmsApiKey,
                          border: const OutlineInputBorder(),
                          helperText: hasKey ? AppLocalizations.of(context).aFxProvidersAdminPageAKeyIsAlreadySaved : null,
                        ),
                      ),
                      const SizedBox(height: 8),
                      TextField(
                        controller: intervalCtrl,
                        keyboardType: TextInputType.number,
                        decoration: InputDecoration(
                          isDense: true,
                          labelText: AppLocalizations.of(context).aFxProvidersAdminPageFetchIntervalSeconds,
                          helperText: AppLocalizations.of(context).aFxProvidersAdminPageDefaultIs900Every15Minutes,
                          border: const OutlineInputBorder(),
                        ),
                      ),
                      SwitchListTile(
                        dense: true,
                        contentPadding: EdgeInsets.zero,
                        title: Text(AppLocalizations.of(context).aFxProvidersAdminPageEnabledForAutomaticFetch),
                        value: isActive,
                        onChanged: (v) => setLocal(() => isActive = v),
                      ),
                    ],
                  ),
                ),
              ),
              actions: [
                TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(AppLocalizations.of(context).cancel)),
                FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text(AppLocalizations.of(context).save)),
              ],
            );
          },
        );
      },
    );
    if (ok != true || !mounted) return;

    final interval = int.tryParse(intervalCtrl.text.trim()) ?? 900;
    try {
      await _service.upsertProvider(
        code: code,
        body: {
          'display_name': nameCtrl.text.trim(),
          'api_base_url': urlCtrl.text.trim().isEmpty ? null : urlCtrl.text.trim(),
          'is_active': isActive,
          'fetch_interval_seconds': interval,
          if (code == 'navasan')
            'config': {...providerConfig, 'quote_unit': quoteUnit},
          if (keyCtrl.text.trim().isNotEmpty) 'api_key': keyCtrl.text.trim(),
        },
      );
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).saved);
      await _load();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    }
  }

  Future<void> _run(String code, Future<Map<String, dynamic>> Function() action, String okMsg) async {
    setState(() => _busyCode = code);
    try {
      final r = await action();
      if (!mounted) return;
      final n = r['rates_upserted'];
      SnackBarHelper.show(
        context,
        message: n != null ? AppLocalizations.of(context).aFxProvidersAdminPageP0P1Rates('${okMsg}', '${n}') : okMsg,
      );
      await _load();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    } finally {
      if (mounted) setState(() => _busyCode = null);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return AdminCompactScaffold(
      title: AppLocalizations.of(context).settingsFxProvidersAdmin,
      subtitle: AppLocalizations.of(context).aFxProvidersAdminPageRateSourceAndTheCentralSnapshot,
      actions: [
        IconButton(
          tooltip: AppLocalizations.of(context).workflowRefresh,
          onPressed: _loading ? null : _load,
          icon: const Icon(Icons.refresh, size: 20),
        ),
      ],
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Center(child: Text(_error!))
              : RefreshIndicator(
                  onRefresh: _load,
                  child: ListView(
                    padding: context.settingsHub.pagePadding,
                    children: [
                      Text(
                        AppLocalizations.of(context).aFxProvidersAdminPageRatesAreFetchedCentrallySoApi,
                        style: theme.textTheme.bodyMedium,
                      ),
                      const SizedBox(height: 16),
                      ..._providers.map((p) {
                        final code = '${p['code']}';
                        final busy = _busyCode == code;
                        final status = p['last_fetch_status']?.toString();
                        return Card(
                          margin: const EdgeInsets.only(bottom: 12),
                          child: Padding(
                            padding: const EdgeInsets.all(12),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.stretch,
                              children: [
                                Row(
                                  children: [
                                    Expanded(
                                      child: Text(
                                        '${p['display_name'] ?? code} ($code)',
                                        style: theme.textTheme.titleMedium,
                                      ),
                                    ),
                                    if (p['is_active'] == true)
                                      Chip(label: Text(AppLocalizations.of(context).isActive), visualDensity: VisualDensity.compact)
                                    else
                                      Chip(label: Text(AppLocalizations.of(context).authChannelUnavailable), visualDensity: VisualDensity.compact),
                                  ],
                                ),
                                const SizedBox(height: 4),
                                Text(
                                  '${AppLocalizations.of(context).firewallReportsPeriod}: ${p['fetch_interval_seconds'] ?? 900} ${AppLocalizations.of(context).aFxProvidersAdminPageSec} · '
                                  '${AppLocalizations.of(context).columnKey}: ${p['has_db_api_key'] == true ? AppLocalizations.of(context).aAiPromptsAdminPageDatabase : (p['api_key_source'] == 'env' ? 'env' : AppLocalizations.of(context).advancedProductionNoFigure)} · '
                                  '${AppLocalizations.of(context).loanFacilitySummaryStatus}: ${status ?? '—'}'
                                  '${p['last_fetch_at'] != null ? ' · ${p['last_fetch_at']}' : ''}',
                                  style: theme.textTheme.bodySmall,
                                ),
                                if (p['last_fetch_error'] != null)
                                  Padding(
                                    padding: const EdgeInsets.only(top: 4),
                                    child: Text(
                                      '${p['last_fetch_error']}',
                                      style: theme.textTheme.bodySmall?.copyWith(
                                        color: theme.colorScheme.error,
                                      ),
                                    ),
                                  ),
                                const SizedBox(height: 8),
                                Wrap(
                                  spacing: 8,
                                  runSpacing: 8,
                                  children: [
                                    OutlinedButton(
                                      onPressed: busy ? null : () => _edit(p),
                                      child: Text(AppLocalizations.of(context).reportTemplateEdit),
                                    ),
                                    FilledButton.tonal(
                                      onPressed: busy
                                          ? null
                                          : () => _run(code, () => _service.testProvider(code), AppLocalizations.of(context).aFxProvidersAdminPageTestSucceeded),
                                      child: busy
                                          ? const SizedBox(
                                              width: 16,
                                              height: 16,
                                              child: CircularProgressIndicator(strokeWidth: 2),
                                            )
                                          : Text(AppLocalizations.of(context).aFxProvidersAdminPageTestAndSave),
                                    ),
                                    FilledButton(
                                      onPressed: busy
                                          ? null
                                          : () => _run(code, () => _service.fetchNow(code), AppLocalizations.of(context).aFxProvidersAdminPageFetchCompleted),
                                      child: Text(AppLocalizations.of(context).aFxProvidersAdminPageFetchNow),
                                    ),
                                  ],
                                ),
                              ],
                            ),
                          ),
                        );
                      }),
                      const SizedBox(height: 8),
                      Text(AppLocalizations.of(context).aFxProvidersAdminPageStoredRates, style: context.settingsHub.cardTitleStyle(theme.textTheme, color: theme.colorScheme.onSurface)),
                      const SizedBox(height: 8),
                      if (_loadingRates)
                        const Padding(
                          padding: EdgeInsets.all(24),
                          child: Center(child: CircularProgressIndicator()),
                        )
                      else if (_rates.isEmpty)
                        Text(AppLocalizations.of(context).aFxProvidersAdminPageNoRatesHaveBeenFetchedYet)
                      else
                        ..._rates.take(40).map((r) {
                          return ListTile(
                            dense: true,
                            title: Text(
                              '${r['currency_code']} (${r['symbol']}) — ${r['name_fa'] ?? ''}',
                            ),
                            subtitle: Text(
                              '${AppLocalizations.of(context).aFxProvidersAdminPageQuote}: ${formatFxRateForDisplay(r['price_quote'])} ${r['quote_unit']} · '
                              '${AppLocalizations.of(context).taxCurrencyRial}: ${formatFxRateForDisplay(r['price_irr'])}',
                            ),
                          );
                        }),
                      if (_rates.length > 40)
                        Padding(
                          padding: const EdgeInsets.only(top: 8),
                          child: Text(AppLocalizations.of(context).aFxProvidersAdminPageAndP0More('${_rates.length - 40}')),
                        ),
                    ],
                  ),
                ),
    );
  }
}
