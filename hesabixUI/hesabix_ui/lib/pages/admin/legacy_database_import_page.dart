import 'dart:async';
import 'dart:convert';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/services/admin_legacy_import_service.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';
import 'admin_compact_scaffold.dart';
import 'package:hesabix_ui/theme/tokens/extensions.dart';

class LegacyDatabaseImportPage extends StatefulWidget {
  const LegacyDatabaseImportPage({super.key});

  @override
  State<LegacyDatabaseImportPage> createState() => _LegacyDatabaseImportPageState();
}

class _LegacyDatabaseImportPageState extends State<LegacyDatabaseImportPage> {
  final _service = AdminLegacyImportService(ApiClient());
  final _targetBusinessIdController = TextEditingController();
  final _ownerUserIdController = TextEditingController();
  final _rewriteConfirmationController = TextEditingController();

  List<int>? _fileBytes;
  String? _filename;
  Map<String, dynamic>? _analysis;
  String? _jobId;
  Map<String, dynamic>? _jobStatus;
  Timer? _jobTimer;

  bool _loading = false;
  String? _loadingAction;

  String _importMode = 'new_business';
  bool _dryRun = true;
  bool _importUsers = true;
  bool _importMaster = true;
  bool _importInvoices = true;
  bool _importReceipts = true;
  bool _importExpenseIncome = true;
  bool _importWarehouses = true;
  bool _importTransfers = true;
  bool _importOpeningBalance = true;
  bool _importChecks = true;

  @override
  void dispose() {
    _targetBusinessIdController.dispose();
    _ownerUserIdController.dispose();
    _rewriteConfirmationController.dispose();
    _jobTimer?.cancel();
    super.dispose();
  }

  Future<void> _pickFile() async {
    final result = await FilePicker.platform.pickFiles(
      type: FileType.custom,
      allowedExtensions: ['sql', 'gz', 'zip', 'hs60'],
      withData: true,
    );
    if (result == null || result.files.isEmpty) return;
    final f = result.files.first;
    final bytes = f.bytes;
    final name = f.name;
    if (bytes == null || bytes.isEmpty || name == null) {
      if (mounted) SnackBarHelper.showError(context, message: AppLocalizations.of(context).aDatabaseBackupPageCouldNotReadTheFile);
      return;
    }
    final lower = name.toLowerCase();
    if (!lower.endsWith('.sql') &&
        !lower.endsWith('.sql.gz') &&
        !lower.endsWith('.gz') &&
        !lower.endsWith('.zip') &&
        !lower.endsWith('.hs60')) {
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message: AppLocalizations.of(context).aLegacyDatabaseImportPageFileMustBeSqlSqlGz,
        );
      }
      return;
    }
    setState(() {
      _fileBytes = bytes;
      _filename = name;
      _analysis = null;
      _jobId = null;
      _jobStatus = null;
    });
  }

  int? _parseOptionalInt(String text) {
    final t = text.trim();
    if (t.isEmpty) return null;
    return int.tryParse(t);
  }

  LegacyImportRunParams _buildParams({required bool dryRun}) {
    return LegacyImportRunParams(
      importMode: _importMode,
      targetBusinessId: _parseOptionalInt(_targetBusinessIdController.text),
      ownerUserId: _parseOptionalInt(_ownerUserIdController.text),
      dryRun: dryRun,
      importUsers: _importUsers,
      importMasterData: _importMaster,
      importInvoices: _importInvoices,
      importReceiptsPayments: _importReceipts,
      importExpenseIncome: _importExpenseIncome,
      importWarehouses: _importWarehouses,
      importTransfers: _importTransfers,
      importOpeningBalance: _importOpeningBalance,
      importChecks: _importChecks,
      rewriteConfirmation: _importMode == 'rewrite_business'
          ? _rewriteConfirmationController.text.trim()
          : null,
      runConfirmation: dryRun ? null : 'IMPORT',
    );
  }

  Future<void> _analyze() async {
    final bytes = _fileBytes;
    final name = _filename;
    if (bytes == null || name == null) {
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).aLegacyDatabaseImportPageChooseAnSqlFileFirst);
      return;
    }
    setState(() {
      _loading = true;
      _loadingAction = 'analyze';
    });
    try {
      final report = await _service.analyzeLegacySql(fileBytes: bytes, filename: name);
      if (mounted) setState(() => _analysis = report);
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(context, message: ErrorExtractor.extractErrorMessage(e, null));
      }
    } finally {
      if (mounted) {
        setState(() {
          _loading = false;
          _loadingAction = null;
        });
      }
    }
  }

  void _pollJob() {
    final id = _jobId;
    if (id == null) return;
    _service.getJobStatus(id).then((status) {
      if (!mounted) return;
      setState(() => _jobStatus = status);
      final state = status['state'] as String?;
      if (state == 'succeeded' || state == 'failed') {
        _jobTimer?.cancel();
        _jobTimer = null;
        if (state == 'succeeded') {
          SnackBarHelper.showSuccess(context, message: AppLocalizations.of(context).aLegacyDatabaseImportPageImportCompleted);
        } else {
          final err = status['error'];
          final msg = err is Map ? (err['message'] as String?) : err?.toString();
          SnackBarHelper.showError(context, message: '${AppLocalizations.of(context).aLegacyDatabaseImportPageImportFailed}: ${msg ?? AppLocalizations.of(context).error}');
        }
      }
    }).catchError((_) {
      _jobTimer?.cancel();
    });
  }

  Future<bool> _confirmRealImport() async {
    final controller = TextEditingController();
    final accepted = await showDialog<bool>(
      context: context,
      builder: (dialogContext) {
        var phraseError = '';
        return StatefulBuilder(
          builder: (context, setLocal) {
            return AlertDialog(
              title: Text(AppLocalizations.of(context).aLegacyDatabaseImportPageConfirmARealImport),
              content: TextField(
                controller: controller,
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).aLegacyDatabaseImportPageTypeImportOr,
                  errorText: phraseError.isEmpty ? null : phraseError,
                ),
              ),
              actions: [
                TextButton(
                  onPressed: () => Navigator.pop(dialogContext, false),
                  child: Text(AppLocalizations.of(context).cancel),
                ),
                FilledButton(
                  onPressed: () {
                    final text = controller.text.trim();
                    if (text != 'IMPORT' && text != 'ایمپورت') {
                      setLocal(() => phraseError = AppLocalizations.of(context).aLegacyDatabaseImportPageTypeImportOr2);
                      return;
                    }
                    Navigator.pop(dialogContext, true);
                  },
                  child: Text(AppLocalizations.of(context).authContinue),
                ),
              ],
            );
          },
        );
      },
    );
    controller.dispose();
    return accepted == true;
  }

  Future<void> _startImport() async {
    final bytes = _fileBytes;
    final name = _filename;
    if (bytes == null || name == null) {
      SnackBarHelper.showError(context, message: AppLocalizations.of(context).aLegacyDatabaseImportPageChooseAnSqlFileFirst);
      return;
    }
    if (_importMode != 'new_business') {
      if (_parseOptionalInt(_targetBusinessIdController.text) == null) {
        SnackBarHelper.showError(context, message: AppLocalizations.of(context).aLegacyDatabaseImportPageEnterTheTargetBusinessId);
        return;
      }
    }
    if (_importMode == 'rewrite_business') {
      final c = _rewriteConfirmationController.text.trim();
      if (c != 'بازنویسی' && c != 'REWRITE') {
        SnackBarHelper.showError(context, message: AppLocalizations.of(context).aLegacyDatabaseImportPageTypeOrRewriteToRewrite);
        return;
      }
    }
    if (!_dryRun) {
      final confirmed = await _confirmRealImport();
      if (!confirmed || !mounted) return;
    }

    setState(() {
      _loading = true;
      _loadingAction = 'import';
      _jobId = null;
      _jobStatus = null;
    });
    try {
      final jobId = await _service.startLegacyImport(
        fileBytes: bytes,
        filename: name,
        params: _buildParams(dryRun: _dryRun),
      );
      if (!mounted) return;
      setState(() => _jobId = jobId);
      _jobTimer?.cancel();
      _jobTimer = Timer.periodic(const Duration(seconds: 2), (_) => _pollJob());
      _pollJob();
      SnackBarHelper.showSuccess(
        context,
        message: _dryRun
            ? AppLocalizations.of(context).aLegacyDatabaseImportPageDryRunQueued
            : AppLocalizations.of(context).aLegacyDatabaseImportPageImportStartedInTheBackground,
      );
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(context, message: ErrorExtractor.extractErrorMessage(e, null));
      }
    } finally {
      if (mounted) {
        setState(() {
          _loading = false;
          _loadingAction = null;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final hub = context.settingsHub;
    return AdminCompactScaffold(
      title: AppLocalizations.of(context).settingsLegacyDatabaseImport,
      body: SingleChildScrollView(
        padding: hub.pagePadding,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            _infoCard(theme),
            const SizedBox(height: 8),
            _fileCard(theme),
            const SizedBox(height: 8),
            _optionsCard(theme),
            if (_analysis != null) ...[
              const SizedBox(height: 8),
              _analysisCard(theme, _analysis!),
            ],
            if (_jobStatus != null) ...[
              const SizedBox(height: 8),
              _jobCard(theme, _jobStatus!),
            ],
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: _loading ? null : _analyze,
                    icon: _loadingAction == 'analyze'
                        ? const SizedBox(
                            width: 18,
                            height: 18,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : const Icon(Icons.analytics_outlined),
                    label: Text(AppLocalizations.of(context).aLegacyDatabaseImportPageAnalyzeFile),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: FilledButton.icon(
                    onPressed: _loading ? null : _startImport,
                    icon: _loadingAction == 'import'
                        ? const SizedBox(
                            width: 18,
                            height: 18,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : const Icon(Icons.cloud_upload_outlined),
                    label: Text(_dryRun
                        ? AppLocalizations.of(context).dryRun
                        : AppLocalizations.of(context).aLegacyDatabaseImportPageStartImport),
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _infoCard(ThemeData theme) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Text(
          AppLocalizations.of(context).aLegacyDatabaseImportPageUploadAnOldHesabixMysqlDump,
          style: context.settingsHub.cardSubtitleStyle(theme.textTheme, color: theme.colorScheme.onSurface),
        ),
      ),
    );
  }

  Widget _fileCard(ThemeData theme) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              AppLocalizations.of(context).aLegacyDatabaseImportPageSqlFile,
              style: context.settingsHub.cardTitleStyle(theme.textTheme, color: theme.colorScheme.onSurface),
            ),
            const SizedBox(height: 12),
            OutlinedButton.icon(
              onPressed: _loading ? null : _pickFile,
              icon: const Icon(Icons.upload_file),
              label: Text(_filename ?? AppLocalizations.of(context).aLegacyDatabaseImportPageChooseSqlHs60Zip),
            ),
          ],
        ),
      ),
    );
  }

  Widget _optionsCard(ThemeData theme) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              AppLocalizations.of(context).aLegacyDatabaseImportPageImportOptions,
              style: context.settingsHub.cardTitleStyle(theme.textTheme, color: theme.colorScheme.onSurface),
            ),
            const SizedBox(height: 8),
            DropdownButtonFormField<String>(
              value: _importMode,
              decoration: InputDecoration(
                isDense: true,
                labelText: AppLocalizations.of(context).aLegacyDatabaseImportPageImportMode,
                border: const OutlineInputBorder(),
              ),
              items: [
                DropdownMenuItem(value: 'new_business', child: Text(AppLocalizations.of(context).newBusiness)),
                DropdownMenuItem(value: 'merge_into_business', child: Text(AppLocalizations.of(context).aLegacyDatabaseImportPageMergeIntoAnExistingBusiness)),
                DropdownMenuItem(value: 'rewrite_business', child: Text(AppLocalizations.of(context).aLegacyDatabaseImportPageRewriteAnExistingBusiness)),
              ],
              onChanged: _loading ? null : (v) => setState(() => _importMode = v ?? 'new_business'),
            ),
            const SizedBox(height: 8),
            TextField(
              controller: _targetBusinessIdController,
              decoration: InputDecoration(
                isDense: true,
                labelText: AppLocalizations.of(context).aLegacyDatabaseImportPageTargetBusinessId,
                border: const OutlineInputBorder(),
              ),
              keyboardType: TextInputType.number,
            ),
            const SizedBox(height: 8),
            TextField(
              controller: _ownerUserIdController,
              decoration: InputDecoration(
                isDense: true,
                labelText: AppLocalizations.of(context).aLegacyDatabaseImportPageOwnerUserIdOptional,
                border: const OutlineInputBorder(),
              ),
              keyboardType: TextInputType.number,
            ),
            if (_importMode == 'rewrite_business') ...[
              const SizedBox(height: 8),
              TextField(
                controller: _rewriteConfirmationController,
                decoration: InputDecoration(
                  isDense: true,
                  labelText: AppLocalizations.of(context).aLegacyDatabaseImportPageTypeOrRewrite,
                  border: const OutlineInputBorder(),
                  prefixIcon: const Icon(Icons.warning_amber),
                ),
              ),
            ],
            SwitchListTile(
              dense: true,
              contentPadding: EdgeInsets.zero,
              title: Text(AppLocalizations.of(context).aLegacyDatabaseImportPageDryRunNothingIsSaved),
              value: _dryRun,
              onChanged: _loading ? null : (v) => setState(() => _dryRun = v),
            ),
            const Divider(),
            _scopeSwitch(AppLocalizations.of(context).users, _importUsers, (v) => _importUsers = v),
            _scopeSwitch(AppLocalizations.of(context).aLegacyDatabaseImportPageMasterData, _importMaster, (v) => _importMaster = v),
            _scopeSwitch(AppLocalizations.of(context).invoices, _importInvoices, (v) => _importInvoices = v),
            _scopeSwitch(AppLocalizations.of(context).receiptsAndPayments, _importReceipts, (v) => _importReceipts = v),
            _scopeSwitch(AppLocalizations.of(context).expenseAndIncome, _importExpenseIncome, (v) => _importExpenseIncome = v),
            _scopeSwitch(AppLocalizations.of(context).aLegacyDatabaseImportPageWarehousesAndTransfers, _importWarehouses, (v) => _importWarehouses = v),
            _scopeSwitch(AppLocalizations.of(context).aLegacyDatabaseImportPageMoneyTransfers, _importTransfers, (v) => _importTransfers = v),
            _scopeSwitch(AppLocalizations.of(context).openingBalance, _importOpeningBalance, (v) => _importOpeningBalance = v),
            _scopeSwitch(AppLocalizations.of(context).reportsChecksTitle, _importChecks, (v) => _importChecks = v),
          ],
        ),
      ),
    );
  }

  Widget _scopeSwitch(String title, bool value, ValueChanged<bool> onChanged) {
    return SwitchListTile(
      title: Text(title),
      value: value,
      dense: true,
      onChanged: _loading ? null : onChanged,
    );
  }

  Widget _analysisCard(ThemeData theme, Map<String, dynamic> report) {
    final valid = report['valid'] == true;
    final analysis = report['analysis'] as Map<String, dynamic>? ?? {};
    final errors = (report['errors'] as List?)?.cast<String>() ?? [];
    final docTypes = analysis['document_types'] as Map<String, dynamic>? ?? {};
    return Card(
      color: valid ? null : theme.colorScheme.errorContainer.withValues(alpha: 0.2),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              AppLocalizations.of(context).aLegacyDatabaseImportPageAnalysis,
              style: context.settingsHub.cardTitleStyle(theme.textTheme, color: theme.colorScheme.onSurface),
            ),
            const SizedBox(height: 8),
            if (!valid)
              ...errors.map((e) => Text('• $e', style: TextStyle(color: theme.colorScheme.error))),
            Text('${AppLocalizations.of(context).mobileLauncherBusinessFallback}: ${analysis['business_count'] ?? 0}'),
            Text('${AppLocalizations.of(context).user}: ${analysis['user_count'] ?? 0}'),
            Text('${AppLocalizations.of(context).documents}: ${analysis['document_count'] ?? 0}'),
            Text('${AppLocalizations.of(context).docDlgDocumentLines}: ${analysis['document_row_count'] ?? 0}'),
            if (docTypes.isNotEmpty) ...[
              const SizedBox(height: 8),
              Text(AppLocalizations.of(context).aLegacyDatabaseImportPageDocumentTypes, style: theme.textTheme.labelLarge),
              ...docTypes.entries.map((e) => Text('  ${e.key}: ${e.value}')),
            ],
          ],
        ),
      ),
    );
  }

  Widget _jobCard(ThemeData theme, Map<String, dynamic> status) {
    final state = status['state'] as String?;
    final result = status['result'] as Map<String, dynamic>?;
    final meta = status['meta'] as Map<String, dynamic>?;
    final progress = (meta?['progress'] ?? status['progress']) as num? ?? 0;
    final message = (result?['message'] ?? meta?['message'] ?? status['message']) as String? ?? '';
    final stats = result?['stats'];
    String statsText = '';
    if (stats != null) {
      statsText = const JsonEncoder.withIndent('  ').convert(stats);
    }
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '${AppLocalizations.of(context).aLegacyDatabaseImportPageJob}: ${state ?? "—"}',
              style: context.settingsHub.cardTitleStyle(theme.textTheme, color: theme.colorScheme.onSurface),
            ),
            if (message.isNotEmpty) Text(message),
            if (state == 'running' || state == 'queued') ...[
              const SizedBox(height: 8),
              LinearProgressIndicator(value: progress > 0 ? progress / 100 : null),
            ],
            if (statsText.isNotEmpty) ...[
              const SizedBox(height: 8),
              SelectableText(statsText, style: theme.textTheme.bodySmall),
            ],
          ],
        ),
      ),
    );
  }
}
