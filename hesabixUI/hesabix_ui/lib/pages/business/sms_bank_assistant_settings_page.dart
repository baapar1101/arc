import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/utils/number_formatters.dart' show formatWithThousands;

import '../../core/android_sms_bank_platform.dart';
import '../../core/api_client.dart';
import '../../services/sms_bank/sms_bank_assistant_service.dart';
import '../../services/sms_bank/sms_bank_models.dart';
import '../../services/sms_bank/sms_bank_pattern_engine.dart';
import '../../services/sms_bank/sms_bank_seed_patterns.dart';
import '../../services/system_notifications/system_notifications_service.dart';
import '../../utils/snackbar_helper.dart';
import '../../widgets/invoice/bank_account_combobox_widget.dart';
import '../../widgets/business_subpage_back_leading.dart';

/// Android-only settings for SMS bank assistant.
class SmsBankAssistantSettingsPage extends StatefulWidget {
  final int businessId;

  const SmsBankAssistantSettingsPage({super.key, required this.businessId});

  @override
  State<SmsBankAssistantSettingsPage> createState() => _SmsBankAssistantSettingsPageState();
}

class _SmsBankAssistantSettingsPageState extends State<SmsBankAssistantSettingsPage> {
  final _service = createSmsBankAssistantService();
  bool _loading = true;
  bool _saving = false;
  bool _smsGranted = false;
  SmsBankSettings _settings = const SmsBankSettings();
  List<SmsBankPattern> _patterns = [];
  List<SmsBankEvent> _events = [];
  final _minAmountController = TextEditingController();
  final _sampleController = TextEditingController();
  final _sampleSenderController = TextEditingController(text: 'Tejarat');

  String? get _businessName {
    final current = ApiClient.getAuthStore()?.currentBusiness;
    if (current?.id == widget.businessId) return current?.name;
    return null;
  }

  bool get _enabledForThisBusiness => _settings.isBusinessEnabled(widget.businessId);

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _minAmountController.dispose();
    _sampleController.dispose();
    _sampleSenderController.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    final settings = await _service.getSettings();
    await _service.ensureSeedPatternsForBusiness(
      businessId: widget.businessId,
      businessName: _businessName,
    );
    final patterns = await _service.getPatterns(businessId: widget.businessId);
    final events = await _service.listEvents();
    final scopedEvents = events
        .where((e) => e.businessId == null || e.businessId == widget.businessId || e.needsBusinessChoice)
        .toList();
    final granted = await _service.hasSmsPermission();
    if (!mounted) return;
    setState(() {
      _settings = settings.copyWith(activeBusinessId: widget.businessId);
      _patterns = patterns;
      _events = scopedEvents;
      _smsGranted = granted;
      _minAmountController.text =
          settings.minAmount > 0 ? settings.minAmount.toStringAsFixed(0) : '';
      _loading = false;
    });
    // Keep soft hint without enabling this business automatically.
    if (settings.activeBusinessId != widget.businessId) {
      await _service.saveSettings(_settings);
    }
  }

  Future<void> _persistSettings(SmsBankSettings next) async {
    setState(() {
      _settings = next;
      _saving = true;
    });
    try {
      await _service.saveSettings(next);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _toggleEnabled(bool value) async {
    if (value) {
      final ok = await _service.ensureSmsPermission(requestIfNeeded: true);
      if (!ok) {
        if (mounted) {
          SnackBarHelper.showError(
            context,
            message: AppLocalizations.of(context).smsBankSmsPermissionIsRequiredToEnable,
          );
        }
        setState(() => _smsGranted = false);
        return;
      }
      setState(() => _smsGranted = true);
      try {
        await createSystemNotificationsService().ensurePermission(requestIfNeeded: true);
      } catch (_) {}
      await _service.ensureSeedPatternsForBusiness(
        businessId: widget.businessId,
        businessName: _businessName,
      );
      await _persistSettings(
        _settings.withBusinessEnabled(widget.businessId, true).copyWith(
              activeBusinessId: widget.businessId,
            ),
      );
      await _load();
      if (mounted) {
        SnackBarHelper.show(
          context,
          message: AppLocalizations.of(context).smsBankTheSmsAssistantWasEnabledFor,
        );
      }
    } else {
      await _persistSettings(_settings.withBusinessEnabled(widget.businessId, false));
      if (mounted) {
        SnackBarHelper.show(
          context,
          message: AppLocalizations.of(context).smsBankSmsDetectionWasTurnedOffFor,
        );
      }
    }
  }

  Future<void> _savePatterns(List<SmsBankPattern> patterns) async {
    final scoped = patterns
        .map(
          (p) => p.copyWith(
            businessId: widget.businessId,
            businessName: p.businessName ?? _businessName,
          ),
        )
        .toList();
    setState(() => _patterns = scoped);
    await _service.savePatternsForBusiness(widget.businessId, scoped);
  }

  Future<void> _openPatternEditor({SmsBankPattern? existing}) async {
    final result = await showDialog<SmsBankPattern>(
      context: context,
      builder: (ctx) => SmsBankPatternEditorDialog(
        businessId: widget.businessId,
        businessName: _businessName,
        initial: existing,
      ),
    );
    if (result == null) return;
    final list = List<SmsBankPattern>.from(_patterns);
    final idx = list.indexWhere((e) => e.id == result.id);
    if (idx >= 0) {
      list[idx] = result;
    } else {
      list.insert(0, result);
    }
    await _savePatterns(list);
  }

  Future<void> _testSample() async {
    final body = _sampleController.text.trim();
    if (body.isEmpty) {
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).smsBankEnterASampleSms);
      return;
    }
    final sender = _sampleSenderController.text.trim();
    final match = await _service.testMatch(
      body: body,
      sender: sender,
      patterns: _patterns,
      preferredBusinessId: widget.businessId,
    );
    if (!mounted) return;
    if (!match.matched) {
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).smsBankNoPatternMatchedThisSms);
      return;
    }
    final dir = match.direction == SmsBankDirection.credit
        ? AppLocalizations.of(context).smsBankDeposit
        : match.direction == SmsBankDirection.debit
            ? AppLocalizations.of(context).smsBankWithdrawal
            : AppLocalizations.of(context).taxVatUnknown;
    final amb = match.needsBusinessChoice ? AppLocalizations.of(context).smsBankBusinessSelectionRequired : '';
    SnackBarHelper.show(
      context,
      message:
          '${AppLocalizations.of(context).smsBankMatchP0P1Irr('${dir}', '${formatWithThousands(match.amount)}')}${match.patternName != null ? ' · ${match.patternName}' : ''}${match.bankAccountName != null ? ' · ${match.bankAccountName}' : ''}$amb',
    );
  }

  Future<void> _simulateSample() async {
    final body = _sampleController.text.trim();
    if (body.isEmpty) return;
    if (!_enabledForThisBusiness) {
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).smsBankEnableTheFeatureForThisBusiness);
      return;
    }
    final event = await _service.processIncomingSms(
      sender: _sampleSenderController.text.trim().isEmpty
          ? 'Tejarat'
          : _sampleSenderController.text.trim(),
      body: body,
      notify: true,
      preferredBusinessId: widget.businessId,
    );
    if (!mounted) return;
    if (event == null) {
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).smsBankSimulationReturnedNothingPatternMinimumAmount);
      return;
    }
    await _load();
    if (!mounted) return;
    SnackBarHelper.show(context, message: AppLocalizations.of(context).smsBankEventCreatedPostItFromThe);
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    if (!supportsAndroidSmsBankAssistant) {
      return Scaffold(
        appBar: AppBar(
          title: Text(AppLocalizations.of(context).smsBankBankSmsAssistant),
          leading: hesabixBackAppBarLeading(context, businessId: widget.businessId),
        ),
        body: Center(
          child: Padding(
            padding: EdgeInsets.all(24),
            child: Text(
              AppLocalizations.of(context).smsBankThisFeatureIsOnlyAvailableOn,
              textAlign: TextAlign.center,
            ),
          ),
        ),
      );
    }

    return Scaffold(
      appBar: AppBar(
        title: Text(AppLocalizations.of(context).smsBankBankSmsAssistant),
        leading: hesabixBackAppBarLeading(context, businessId: widget.businessId),
        actions: [
          if (_saving)
            const Padding(
              padding: EdgeInsets.all(16),
              child: SizedBox(
                width: 18,
                height: 18,
                child: CircularProgressIndicator(strokeWidth: 2),
              ),
            ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
              children: [
                Card(
                  child: SwitchListTile(
                    value: _enabledForThisBusiness,
                    onChanged: _toggleEnabled,
                    title: Text(AppLocalizations.of(context).smsBankEnableForThisBusiness),
                    subtitle: Text(
                      _smsGranted
                          ? '${AppLocalizations.of(context).smsBankOnlyThisBusinessSPatternsAnd}${_settings.enabledBusinessIds.length > 1 ? ' · ${_settings.enabledBusinessIds.length} ${AppLocalizations.of(context).smsBankSeveralBusinessesAreActive}' : ''}'
                          : AppLocalizations.of(context).smsBankSmsPermissionIsNotGrantedYet,
                    ),
                    secondary: Icon(
                      Icons.sms_outlined,
                      color: _enabledForThisBusiness ? theme.colorScheme.primary : null,
                    ),
                  ),
                ),
                if (_settings.enabledBusinessIds.length > 1) ...[
                  const SizedBox(height: 8),
                  Card(
                    color: theme.colorScheme.secondaryContainer.withValues(alpha: 0.35),
                    child: ListTile(
                      leading: Icon(Icons.info_outline),
                      title: Text(AppLocalizations.of(context).smsBankSeveralBusinessesAreActive),
                      subtitle: Text(
                        AppLocalizations.of(context).smsBankIfAnSmsMatchesSeveralBusinesses,
                      ),
                    ),
                  ),
                ],
                const SizedBox(height: 12),
                Card(
                  child: Column(
                    children: [
                      ListTile(
                        title: Text(AppLocalizations.of(context).smsBankHowYouAreNotified),
                        subtitle: Text(AppLocalizations.of(context).smsBankEventsAreProcessedInTheBackground),
                      ),
                      RadioListTile<SmsBankInterruptMode>(
                        value: SmsBankInterruptMode.notification,
                        groupValue: _settings.interruptMode,
                        onChanged: !_enabledForThisBusiness
                            ? null
                            : (v) {
                                if (v == null) return;
                                _persistSettings(_settings.copyWith(interruptMode: v));
                              },
                        title: Text(AppLocalizations.of(context).smsBankNotificationWithAQuickPostButton),
                      ),
                      RadioListTile<SmsBankInterruptMode>(
                        value: SmsBankInterruptMode.autoOpen,
                        groupValue: _settings.interruptMode,
                        onChanged: !_enabledForThisBusiness
                            ? null
                            : (v) {
                                if (v == null) return;
                                _persistSettings(_settings.copyWith(interruptMode: v));
                              },
                        title: Text(AppLocalizations.of(context).smsBankOpenThePostingPageAutomaticallyAfter),
                      ),
                      SwitchListTile(
                        value: _settings.vibrate,
                        onChanged: !_enabledForThisBusiness
                            ? null
                            : (v) => _persistSettings(_settings.copyWith(vibrate: v)),
                        title: Text(AppLocalizations.of(context).smsBankVibrateSoundWithTheNotification),
                      ),
                      Padding(
                        padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
                        child: TextField(
                          controller: _minAmountController,
                          enabled: _enabledForThisBusiness,
                          keyboardType: TextInputType.number,
                          decoration: InputDecoration(
                            labelText: AppLocalizations.of(context).smsBankMinimumAmountToNotifyIrr,
                            helperText: AppLocalizations.of(context).smsBankEmptyAllAmounts,
                            border: OutlineInputBorder(),
                          ),
                          onEditingComplete: () {
                            final v = double.tryParse(
                                  _minAmountController.text.replaceAll(',', ''),
                                ) ??
                                0;
                            _persistSettings(_settings.copyWith(minAmount: v));
                          },
                        ),
                      ),
                      SwitchListTile(
                        value: _settings.quietHoursEnabled,
                        onChanged: !_enabledForThisBusiness
                            ? null
                            : (v) {
                                if (v) {
                                  _persistSettings(
                                    _settings.copyWith(quietStartHour: 23, quietEndHour: 7),
                                  );
                                } else {
                                  _persistSettings(_settings.copyWith(clearQuiet: true));
                                }
                              },
                        title: Text(AppLocalizations.of(context).smsBankQuietHours),
                        subtitle: Text(
                          _settings.quietHoursEnabled
                              ? AppLocalizations.of(context).smsBankFromP000ToP100('${_settings.quietStartHour}', '${_settings.quietEndHour}')
                              : AppLocalizations.of(context).basalamReportsOverviewStateOff,
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 16),
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        AppLocalizations.of(context).smsBankThisBusinessSPatterns,
                        style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700),
                      ),
                    ),
                    TextButton.icon(
                      onPressed: _openPatternEditor,
                      icon: const Icon(Icons.add),
                      label: Text(AppLocalizations.of(context).smsBankNewPattern),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                ..._patterns.map((p) {
                  return Card(
                    child: ListTile(
                      leading: Icon(
                        p.enabled ? Icons.pattern : Icons.pattern_outlined,
                        color: p.enabled ? theme.colorScheme.primary : null,
                      ),
                      title: Text(p.name),
                      subtitle: Text(
                        [
                          if (p.bankAccountName != null) p.bankAccountName!,
                          if (p.senderHints.isNotEmpty) AppLocalizations.of(context).smsBankSenderP0('${p.senderHints.join('، ')}'),
                          if (p.isSeed) AppLocalizations.of(context).reportTemplateDefaultBadge,
                        ].where((e) => e.isNotEmpty).join(' · '),
                      ),
                      trailing: Switch(
                        value: p.enabled,
                        onChanged: (v) async {
                          final list = List<SmsBankPattern>.from(_patterns);
                          final i = list.indexWhere((e) => e.id == p.id);
                          if (i < 0) return;
                          list[i] = p.copyWith(enabled: v, updatedAt: DateTime.now());
                          await _savePatterns(list);
                        },
                      ),
                      onTap: () => _openPatternEditor(existing: p),
                      onLongPress: () async {
                        final ok = await showDialog<bool>(
                          context: context,
                          builder: (ctx) => AlertDialog(
                            title: Text(AppLocalizations.of(context).smsBankDeletePattern),
                            content: Text(AppLocalizations.of(context).smsBankDeleteP0('${p.name}')),
                            actions: [
                              TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(AppLocalizations.of(context).cancel)),
                              FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text(AppLocalizations.of(context).reportTemplateDelete)),
                            ],
                          ),
                        );
                        if (ok == true) {
                          await _savePatterns(_patterns.where((e) => e.id != p.id).toList());
                        }
                      },
                    ),
                  );
                }),
                const SizedBox(height: 16),
                Text(
                  AppLocalizations.of(context).smsBankTestWithASampleSms,
                  style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700),
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: _sampleSenderController,
                  decoration: InputDecoration(
                    labelText: AppLocalizations.of(context).smsBankSenderForAMoreRealisticTest,
                    hintText: AppLocalizations.of(context).smsBankEGTejaratOrBankMellat,
                    border: OutlineInputBorder(),
                  ),
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: _sampleController,
                  maxLines: 6,
                  decoration: InputDecoration(
                    hintText: AppLocalizations.of(context).smsBankPasteABankSmsHere,
                    border: OutlineInputBorder(),
                  ),
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: OutlinedButton(
                        onPressed: _testSample,
                        child: Text(AppLocalizations.of(context).smsBankTestMatch),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: FilledButton(
                        onPressed: _simulateSample,
                        child: Text(AppLocalizations.of(context).smsBankSimulateEvent),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 20),
                Text(
                  AppLocalizations.of(context).smsBankEventInbox,
                  style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700),
                ),
                const SizedBox(height: 8),
                if (_events.isEmpty)
                  Card(
                    child: ListTile(
                      title: Text(AppLocalizations.of(context).smsBankNoEventsRecorded),
                      subtitle: Text(AppLocalizations.of(context).smsBankItAppearsHereAfterABank),
                    ),
                  )
                else
                  ..._events.take(30).map((e) {
                    final dir = e.direction == SmsBankDirection.credit
                        ? AppLocalizations.of(context).smsBankDeposit
                        : e.direction == SmsBankDirection.debit
                            ? AppLocalizations.of(context).smsBankWithdrawal
                            : AppLocalizations.of(context).rptLeftTransaction;
                    final biz = e.needsBusinessChoice
                        ? AppLocalizations.of(context).smsBankBusinessSelectionRequired2
                        : (e.businessName ?? (e.businessId != null ? AppLocalizations.of(context).smsBankBusinessP0('${e.businessId}') : ''));
                    return Card(
                      child: ListTile(
                        title: Text(AppLocalizations.of(context).smsBankP0P1Irr('${dir}', '${formatWithThousands(e.amount)}')),
                        subtitle: Text(
                          [
                            if (biz.isNotEmpty) biz,
                            e.bankAccountName ?? e.patternName ?? e.sender,
                            e.status.wireName,
                          ].where((x) => x.toString().isNotEmpty).join(' · '),
                        ),
                        dense: true,
                      ),
                    );
                  }),
              ],
            ),
    );
  }
}

class SmsBankPatternEditorDialog extends StatefulWidget {
  final int businessId;
  final String? businessName;
  final SmsBankPattern? initial;

  const SmsBankPatternEditorDialog({
    super.key,
    required this.businessId,
    this.businessName,
    this.initial,
  });

  @override
  State<SmsBankPatternEditorDialog> createState() => _SmsBankPatternEditorDialogState();
}

class _SmsBankPatternEditorDialogState extends State<SmsBankPatternEditorDialog> {
  late final TextEditingController _name;
  late final TextEditingController _hints;
  late final TextEditingController _template;
  late final TextEditingController _sample;
  String? _bankId;
  String? _bankName;
  String? _testResult;

  @override
  void initState() {
    super.initState();
    final i = widget.initial;
    _name = TextEditingController(text: i?.name ?? '');
    _hints = TextEditingController(text: i?.senderHints.join('، ') ?? '');
    _template = TextEditingController(text: i?.template ?? '');
    _sample = TextEditingController();
    _bankId = i?.bankAccountId?.toString();
    _bankName = i?.bankAccountName;
  }

  @override
  void dispose() {
    _name.dispose();
    _hints.dispose();
    _template.dispose();
    _sample.dispose();
    super.dispose();
  }

  void _runTest() {
    final match = SmsBankPatternEngine.testTemplate(
      template: _template.text,
      sampleBody: _sample.text,
      senderHints: _parseHints(_hints.text),
    );
    setState(() {
      if (!match.matched) {
        _testResult = AppLocalizations.of(context).smsBankNoMatchAdjustThePatternOr;
      } else {
        final dir = match.direction == SmsBankDirection.credit
            ? AppLocalizations.of(context).smsBankDeposit
            : match.direction == SmsBankDirection.debit
                ? AppLocalizations.of(context).smsBankWithdrawal
                : AppLocalizations.of(context).taxVatUnknown;
        _testResult =
            '${AppLocalizations.of(context).smsBankMatchedP0P1Irr('${dir}', '${formatWithThousands(match.amount)}')}${match.accountMask != null ? ' · ${match.accountMask}' : ''}';
      }
    });
  }

  void _learnFromSample() {
    final sample = _sample.text;
    if (sample.trim().isEmpty) {
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).smsBankEnterASampleSmsFirst);
      return;
    }
    // Auto-detect amount-like numbers and suggest wrapping first big number as {amount}
    final amountRe = RegExp(r'[+\-]?\d{1,3}(?:,\d{3})+|[+\-]?\d{4,}');
    final matches = amountRe.allMatches(sample).toList();
    if (matches.isEmpty) {
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).smsBankNoAmountWasFoundInThe);
      return;
    }
    final markers = <String, String>{
      'amount': matches.first.group(0)!,
    };
    // Optional balance: last amount-like if different
    if (matches.length > 1) {
      markers['balance'] = matches.last.group(0)!;
    }
    for (final word in [AppLocalizations.of(context).smsBankWithdrawal, AppLocalizations.of(context).smsBankDeposit, AppLocalizations.of(context).smsBankDeposit2]) {
      if (sample.contains(word)) {
        markers['direction'] = word;
        break;
      }
    }
    final accountRe = RegExp(r'[\d×xX*]{4,}[\d×xX*\-.]*');
    final acc = accountRe.firstMatch(sample);
    if (acc != null) markers['account'] = acc.group(0)!;

    final template = SmsBankPatternEngine.buildTemplateFromMarkers(sample, markers);
    setState(() {
      _template.text = template;
      _testResult = AppLocalizations.of(context).smsBankAPatternWasBuiltFromThe;
    });
  }

  List<String> _parseHints(String raw) {
    return raw
        .split(RegExp(r'[،,]'))
        .map((e) => e.trim())
        .where((e) => e.isNotEmpty)
        .toList();
  }

  void _save() {
    final name = _name.text.trim();
    if (name.isEmpty) {
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).smsBankPatternNameIsRequired);
      return;
    }
    if (_template.text.trim().isEmpty) {
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).smsBankThePatternTemplateIsEmpty);
      return;
    }
    final pattern = SmsBankPattern(
      id: widget.initial?.id ?? SmsBankSeedPatterns.newId(),
      name: name,
      enabled: widget.initial?.enabled ?? true,
      senderHints: _parseHints(_hints.text),
      template: _template.text,
      bankAccountId: int.tryParse(_bankId ?? ''),
      bankAccountName: _bankName,
      businessId: widget.businessId,
      businessName: widget.businessName ?? widget.initial?.businessName,
      isSeed: widget.initial?.isSeed ?? false,
      updatedAt: DateTime.now(),
    );
    Navigator.pop(context, pattern);
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Text(widget.initial == null ? AppLocalizations.of(context).smsBankNewPattern : AppLocalizations.of(context).smsBankEditPattern),
      content: SizedBox(
        width: 520,
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              TextField(
                controller: _name,
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).smsBankPatternName,
                  border: OutlineInputBorder(),
                ),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _hints,
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).smsBankSenderHintsCommaSeparated,
                  hintText: AppLocalizations.of(context).smsBankEGTejarat,
                  border: OutlineInputBorder(),
                ),
              ),
              const SizedBox(height: 12),
              BankAccountComboboxWidget(
                businessId: widget.businessId,
                selectedAccountId: _bankId,
                label: AppLocalizations.of(context).smsBankLinkedBankAccount,
                hintText: AppLocalizations.of(context).smsBankWhichAccountIsThisSmsType,
                onChanged: (opt) {
                  setState(() {
                    _bankId = opt?.id;
                    _bankName = opt?.name;
                  });
                },
              ),
              const SizedBox(height: 4),
              Text(
                _bankName == null
                    ? AppLocalizations.of(context).smsBankSelectTheDestinationBankAccountFor
                    : AppLocalizations.of(context).smsBankSelectedP0('${_bankName}'),
                style: const TextStyle(fontSize: 12),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _sample,
                maxLines: 5,
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).smsBankSampleSmsToBuildTestThe,
                  border: OutlineInputBorder(),
                ),
              ),
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                children: [
                  OutlinedButton.icon(
                    onPressed: _learnFromSample,
                    icon: const Icon(Icons.auto_awesome),
                    label: Text(AppLocalizations.of(context).smsBankBuildPatternFromSample),
                  ),
                  OutlinedButton(
                    onPressed: _runTest,
                    child: Text(AppLocalizations.of(context).smsBankTestTemplate),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _template,
                maxLines: 8,
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).smsBankPatternTemplate,
                  helperText:
                      AppLocalizations.of(context).smsBankSlotsHint,
                  border: OutlineInputBorder(),
                ),
              ),
              if (_testResult != null) ...[
                const SizedBox(height: 8),
                Text(_testResult!, style: Theme.of(context).textTheme.bodySmall),
              ],
            ],
          ),
        ),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context), child: Text(AppLocalizations.of(context).cancel)),
        FilledButton(onPressed: _save, child: Text(AppLocalizations.of(context).save)),
      ],
    );
  }
}
