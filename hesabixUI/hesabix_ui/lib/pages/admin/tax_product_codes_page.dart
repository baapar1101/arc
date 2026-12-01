import 'dart:async';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:intl/intl.dart';

import '../../l10n/app_localizations.dart';
import '../../services/tax_product_code_service.dart';
import 'admin_compact_scaffold.dart';
import '../../utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import '../../widgets/data_table/data_table_config.dart';
import '../../widgets/data_table/data_table_widget.dart';
import '../../widgets/person/file_picker_bridge.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

class TaxProductCodesPage extends StatefulWidget {
  const TaxProductCodesPage({super.key});

  @override
  State<TaxProductCodesPage> createState() => _TaxProductCodesPageState();
}

class _TaxProductCodesPageState extends State<TaxProductCodesPage> {
  final _service = TaxProductCodeService();
  bool _importing = false;
  double _uploadProgress = 0;
  String? _jobId;
  Map<String, dynamic>? _jobStatus;
  Timer? _jobTimer;
  int _tableRefreshToken = 0;

  @override
  void initState() {
    super.initState();
  }

  @override
  void dispose() {
    _jobTimer?.cancel();
    super.dispose();
  }

  Future<void> _pickAndImportFile() async {
    if (_importing) return;
    try {
      final picked = await FilePickerBridge.pickXml();
      if (picked == null) return;
      setState(() {
        _importing = true;
        _uploadProgress = 0;
      });
      final jobId = await _service.importFromXml(
        filename: picked.name,
        bytes: Uint8List.fromList(picked.bytes),
        onProgress: (sent, total) {
          if (!mounted) return;
          setState(() {
            _uploadProgress = total > 0 ? sent / total : 0;
          });
        },
      );
      if (!mounted) return;
      setState(() {
        _jobId = jobId;
        _jobStatus = {
          'state': 'queued',
          'message': AppLocalizations.of(context).aTaxProductCodesPageWaitingForTheBackgroundJob,
        };
      });
      SnackBarHelper.show(context, message: AppLocalizations.of(context).aTaxProductCodesPageImportStartedStatusIsShownIn);
      _startJobPolling();
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(
        context,
        message: '${AppLocalizations.of(context).aTaxProductCodesPageCouldNotUploadTheFile}: ${ErrorExtractor.forContext(e, context)}',
      );
      }
    } finally {
      if (mounted) {
        setState(() {
          _importing = false;
          _uploadProgress = 0;
        });
      }
    }
  }

  void _startJobPolling() {
    _jobTimer?.cancel();
    if (_jobId == null) return;
    _jobTimer = Timer.periodic(const Duration(seconds: 3), (_) => _pollJobStatus());
    _pollJobStatus();
  }

  Future<void> _pollJobStatus() async {
    if (_jobId == null) return;
    try {
      final status = await _service.getJobStatus(_jobId!);
      if (!mounted) return;
      setState(() {
        _jobStatus = status;
      });
      final state = status['state'];
      if (state == 'succeeded' || state == 'failed') {
        _jobTimer?.cancel();
        _jobTimer = null;
        if (state == 'succeeded') {
          SnackBarHelper.show(context, message: AppLocalizations.of(context).aTaxProductCodesPageImportFinished);
          setState(() {
            _tableRefreshToken++;
          });
        } else {
          final err = status['error'] ?? status['message'] ?? AppLocalizations.of(context).aTaxProductCodesPageImportFailed;
          SnackBarHelper.showError(context, message: err.toString());
        }
      }
    } catch (e) {
      _jobTimer?.cancel();
      _jobTimer = null;
      if (mounted) {
        SnackBarHelper.showError(
        context,
        message:
            '${AppLocalizations.of(context).aTaxProductCodesPageCouldNotReadTheJobStatus}: ${ErrorExtractor.forContext(e, context)}',
      );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final t = AppLocalizations.of(context);
    return AdminCompactScaffold(
      title: AppLocalizations.of(context).settingsTaxProductCodes,
      subtitle: AppLocalizations.of(context).aTaxProductCodesPageTaxAuthorityProductCodes,
      actions: [
        IconButton(
          tooltip: AppLocalizations.of(context).aTaxProductCodesPageImportXmlOrZip,
          onPressed: _importing ? null : _pickAndImportFile,
          icon: _importing
              ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
              : const Icon(Icons.upload_file_outlined, size: 20),
        ),
      ],
      body: Column(
        children: [
          if (_importing) _buildUploadProgressBanner(theme),
          if (_jobStatus != null) _buildJobStatusBanner(theme),
          Expanded(
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: _buildTable(t),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildJobStatusBanner(ThemeData theme) {
    final state = (_jobStatus?['state'] ?? '').toString();
    final message = _jobStatus?['message']?.toString() ?? '';
    final progress = _jobStatus?['progress'] is num ? (_jobStatus!['progress'] as num).toInt() : null;
    Color color;
    IconData icon;
    switch (state) {
      case 'succeeded':
        color = SemanticColorResolver.positive(context);
        icon = Icons.check_circle_outline;
        break;
      case 'failed':
        color = SemanticColorResolver.negative(context);
        icon = Icons.error_outline;
        break;
      case 'running':
        color = SemanticColorResolver.warning(context);
        icon = Icons.work_outline;
        break;
      default:
        color = theme.colorScheme.primary;
        icon = Icons.pending;
    }
    return Container(
      margin: const EdgeInsets.all(12),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.1),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Row(
        children: [
          Icon(icon, color: color),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('${AppLocalizations.of(context).aTaxProductCodesPageImportStatus}: ${_jobStateLabel(state)}', style: theme.textTheme.titleSmall?.copyWith(color: color, fontSize: 13)),
                if (progress != null) LinearProgressIndicator(value: progress.clamp(0, 100) / 100),
                if (message.isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.only(top: 4),
                    child: Text(message, style: theme.textTheme.bodySmall),
                  ),
              ],
            ),
          ),
          if (state == 'failed' && (_jobStatus?['error'] ?? '').toString().isNotEmpty)
            IconButton(
              icon: const Icon(Icons.info_outline),
              tooltip: AppLocalizations.of(context).aEmailSettingsPageErrorDetails,
              onPressed: () {
                final err = _jobStatus?['error'] ?? AppLocalizations.of(context).taxVatUnknown;
                showDialog(
                  context: context,
                  builder: (ctx) => AlertDialog(
                    title: Text(AppLocalizations.of(ctx).aEmailSettingsPageErrorDetails, style: const TextStyle(fontSize: 16)),
                    content: Text(err.toString()),
                    actions: [
                      TextButton(onPressed: () => Navigator.of(ctx).pop(), child: Text(AppLocalizations.of(ctx).close)),
                    ],
                  ),
                );
              },
            ),
        ],
      ),
    );
  }

  Widget _buildTable(AppLocalizations t) {
    final config = DataTableConfig<Map<String, dynamic>>(
      endpoint: '/api/v1/admin/tax/product-codes/search',
      columns: [
        TextColumn(
          'code',
          t.code,
          width: ColumnWidth.small,
          formatter: (item) => item['code']?.toString(),
        ),
        TextColumn(
          'description',
          t.description,
          width: ColumnWidth.extraLarge,
          maxLines: 3,
          formatter: (item) => item['description']?.toString(),
        ),
        TextColumn(
          'vat_rate',
          t.vatColumn,
          width: ColumnWidth.small,
          formatter: (item) => _formatVatValue(item, t),
        ),
        TextColumn(
          'taxable_status',
          AppLocalizations.of(context).taxStatus,
          width: ColumnWidth.medium,
          formatter: (item) => item['taxable_status']?.toString(),
        ),
        TextColumn(
          'run_date',
          AppLocalizations.of(context).aTaxProductCodesPageEffectiveDate,
          width: ColumnWidth.small,
          formatter: (item) => item['run_date']?.toString(),
        ),
        TextColumn(
          'last_edit_date',
          AppLocalizations.of(context).aTaxProductCodesPageLastEdit,
          width: ColumnWidth.small,
          formatter: (item) => item['last_edit_date']?.toString(),
        ),
      ],
      searchFields: const ['code', 'description', 'taxable_status'],
      defaultSortBy: 'code',
      defaultPageSize: 25,
      pageSizeOptions: const [25, 50, 100],
      showFilters: false,
      showFiltersButton: false,
      showColumnSearch: false,
      enableColumnSettings: true,
      showColumnSettingsButton: true,
      tableId: 'admin_tax_product_codes',
      showPagination: true,
      showSearch: true,
      showClearFiltersButton: true,
      customHeaderActions: const [],
    
        expandBodyHeightToFitRows: true,);

    return DataTableWidget<Map<String, dynamic>>(
      key: ValueKey(_tableRefreshToken),
      config: config,
      fromJson: (json) => json,
    );
  }

  Widget _buildUploadProgressBanner(ThemeData theme) {
    final percentage = (_uploadProgress * 100).clamp(0, 100);
    return Container(
      margin: const EdgeInsets.all(12),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: theme.colorScheme.primary.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Row(
        children: [
          const Icon(Icons.cloud_upload_outlined),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  AppLocalizations.of(context).aTaxProductCodesPageUploadingFile,
                  style: theme.textTheme.titleSmall,
                ),
                const SizedBox(height: 4),
                LinearProgressIndicator(
                  value: _uploadProgress > 0 ? _uploadProgress.clamp(0, 1) : null,
                ),
                const SizedBox(height: 4),
                Text('${percentage.toStringAsFixed(0)}%'),
              ],
            ),
          ),
        ],
      ),
    );
  }

  String _jobStateLabel(String state) {
    return switch (state) {
      'succeeded' => AppLocalizations.of(context).statusSucceeded,
      'failed' => AppLocalizations.of(context).statusFailed,
      'running' => AppLocalizations.of(context).aiSubagentStatusRunning,
      'queued' => AppLocalizations.of(context).taxKpiPending,
      _ => state,
    };
  }

  String _formatVatValue(Map<String, dynamic> item, AppLocalizations t) {
    final raw = item['vat_rate']?.toString();
    if (raw == null || raw.trim().isEmpty) {
      return t.taxVatUnknown;
    }
    final parsed = num.tryParse(raw.trim());
    final formatted = parsed != null
        ? NumberFormat.decimalPattern(t.localeName).format(parsed)
        : raw.trim();
    return t.taxVatPercent(formatted);
  }
}

