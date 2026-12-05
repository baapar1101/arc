import 'package:hesabix_ui/theme/glass.dart';
import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

import '../person/file_picker_bridge.dart';
import '../../services/bytes_export/bytes_export_service.dart';
import '../../services/invoice_service.dart';
import '../../utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';


class InvoiceImportDialog extends StatefulWidget {
  final int businessId;

  const InvoiceImportDialog({super.key, required this.businessId});

  @override
  State<InvoiceImportDialog> createState() => _InvoiceImportDialogState();
}

class _InvoiceImportDialogState extends State<InvoiceImportDialog> {
  final TextEditingController _pathCtrl = TextEditingController();
  bool _dryRun = true;
  bool _loading = false;
  Map<String, dynamic>? _result;
  PickedFileData? _selectedFile;
  bool _isInitialized = false;
  final InvoiceService _invoiceService = InvoiceService();

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) {
        setState(() {
          _isInitialized = true;
        });
      }
    });
  }

  @override
  void dispose() {
    _pathCtrl.dispose();
    super.dispose();
  }

  Future<void> _pickFile() async {
    if (!_isInitialized) {
      if (mounted) {
        final t = appL10n();
        SnackBarHelper.show(context, message: t.loading);
      }
      return;
    }

    try {
      final picked = await FilePickerBridge.pickExcel();
      if (picked != null) {
        setState(() {
          _selectedFile = picked;
          _pathCtrl.text = picked.name;
        });
      }
    } catch (e) {
      if (mounted) {
        final t = appL10n();
        SnackBarHelper.show(
        context,
        message:
            '${t.pickFileError}: ${ErrorExtractor.forContext(e, context)}',
      );
      }
    }
  }

  Future<void> _downloadTemplate() async {
    try {
      setState(() => _loading = true);
      final bytes = await _invoiceService.downloadImportTemplate(
        businessId: widget.businessId,
      );
      String filename = 'invoices_import_template.xlsx';
      final result = await BytesExportService.export(
        bytes: bytes,
        filename: filename,
      );
      if (mounted) {
        final t = appL10n();
        BytesExportService.showFeedback(
          context,
          result,
          successOverride: '${t.templateDownloaded}: $filename',
        );
      }
    } catch (e) {
      if (mounted) {
        final t = appL10n();
        SnackBarHelper.show(
        context,
        message:
            '${t.templateDownloadError}: ${ErrorExtractor.forContext(e, context)}',
      );
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _showHelp() {
    showGlassDialog(
      context: context,
      builder: (context) => const _ImportHelpDialog(),
    );
  }

  Future<void> _runImport({required bool dryRun}) async {
    if (_selectedFile == null) {
      await _pickFile();
      if (_selectedFile == null) return;
    }
    final filename = _selectedFile!.name;
    final bytes = _selectedFile!.bytes;

    try {
      setState(() {
        _loading = true;
        _result = null;
      });
      
      final result = await _invoiceService.importInvoicesFromExcel(
        businessId: widget.businessId,
        fileBytes: bytes,
        filename: filename,
        dryRun: dryRun,
      );
      
      setState(() {
        _result = {'data': result};
      });
      
      if (!dryRun) {
        if (mounted) Navigator.of(context).pop(true);
      }
    } catch (e) {
      if (mounted) {
        final t = appL10n();
        SnackBarHelper.show(
        context,
        message: '${t.importError}: ${ErrorExtractor.forContext(e, context)}',
      );
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    return AlertDialog(
      title: Row(
        children: [
          Expanded(
            child: Text(t.importFromExcel),
          ),
          Tooltip(
            message: appL10n().invImpInvoiceImportGuide,
            child: IconButton(
              onPressed: _loading ? null : _showHelp,
              icon: const Icon(Icons.help_outline),
              tooltip: appL10n().taxSettingsTabGuide,
              padding: EdgeInsets.zero,
              constraints: const BoxConstraints(),
            ),
          ),
        ],
      ),
      content: SizedBox(
        width: 560,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Row(children: [
              Expanded(
                child: TextField(
                  controller: _pathCtrl,
                  readOnly: true,
                  decoration: InputDecoration(
                    labelText: t.selectedFile,
                    hintText: t.noFileSelected,
                    isDense: true,
                  ),
                ),
              ),
              const SizedBox(width: 8),
              OutlinedButton.icon(
                onPressed: (_loading || !_isInitialized) ? null : _pickFile,
                icon: const Icon(Icons.attach_file),
                label: Text(t.chooseFile),
              ),
            ]),
            const SizedBox(height: 8),
            Row(
              children: [
                Checkbox(
                  value: _dryRun,
                  onChanged: (v) => setState(() => _dryRun = v ?? true),
                ),
                Text(t.dryRunValidateOnly),
              ],
            ),
            const SizedBox(height: 8),
            Row(
              children: [
                OutlinedButton.icon(
                  onPressed: _loading ? null : _downloadTemplate,
                  icon: const Icon(Icons.download),
                  label: Text(t.downloadTemplate),
                ),
                const SizedBox(width: 8),
                FilledButton.icon(
                  onPressed: _loading ? null : () => _runImport(dryRun: _dryRun),
                  icon: _loading ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2)) : const Icon(Icons.play_arrow),
                  label: Text(_dryRun ? t.reviewDryRun : t.import),
                ),
                const SizedBox(width: 8),
                if (_dryRun)
                  FilledButton.tonalIcon(
                    onPressed: _loading ? null : () async {
                      setState(() => _dryRun = false);
                      await _runImport(dryRun: false);
                    },
                    icon: const Icon(Icons.cloud_upload),
                    label: Text(t.importReal),
                  ),
              ],
            ),
            if (_result != null) ...[
              const SizedBox(height: 12),
              Align(
                alignment: Alignment.centerRight,
                child: Text('${t.result}:', style: Theme.of(context).textTheme.titleSmall),
              ),
              const SizedBox(height: 8),
              _ResultSummary(result: _result!),
            ],
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: _loading ? null : () => Navigator.of(context).pop(false),
          child: Text(t.close),
        ),
      ],
    );
  }
}

class _ResultSummary extends StatelessWidget {
  final Map<String, dynamic> result;
  const _ResultSummary({required this.result});

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final data = result['data'] as Map<String, dynamic>?;
    final summary = (data?['summary'] as Map<String, dynamic>?) ?? {};
    final errors = (data?['errors'] as List?)?.cast<Map<String, dynamic>>() ?? const [];

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Wrap(
          spacing: 12,
          runSpacing: 4,
          children: [
            _chip(t.total, summary['total']),
            _chip(t.valid, summary['valid']),
            _chip(t.invalid, summary['invalid']),
            _chip(appL10n().inserted, summary['created']),
            _chip(t.dryRun, summary['dry_run'] == true ? t.yes : t.no),
          ],
        ),
        const SizedBox(height: 8),
        if (errors.isNotEmpty)
          SizedBox(
            height: 160,
            child: ListView.builder(
              itemCount: errors.length,
              itemBuilder: (context, i) {
                final e = errors[i];
                final invoiceNumber = e['invoice_number'] ?? '';
                final row = e['row'] ?? '';
                final errorList = (e['errors'] as List?)?.cast<String>() ?? [];
                return ListTile(
                  dense: true,
                  leading: Icon(Icons.error_outline, color: SemanticColorResolver.negative(context)),
                  title: Text(appL10n().invImpInvoiceP0RowP1('${invoiceNumber}', '${row}')),
                  subtitle: Text(errorList.join(', ')),
                );
              },
            ),
          ),
      ],
    );
  }

  Widget _chip(String label, Object? value) {
    return Chip(label: Text('$label: ${value ?? '-'}'));
  }
}

class _ImportHelpDialog extends StatelessWidget {
  const _ImportHelpDialog();

  @override
  Widget build(BuildContext context) {
    return Dialog(
      child: Container(
        width: 700,
        height: 600,
        padding: const EdgeInsets.all(24),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                const Icon(Icons.help_outline, size: 28),
                const SizedBox(width: 12),
                Text(
                  appL10n().invImpInvoiceImportGuide,
                  style: Theme.of(context).textTheme.titleLarge,
                ),
                const Spacer(),
                IconButton(
                  icon: const Icon(Icons.close),
                  onPressed: () => Navigator.of(context).pop(),
                ),
              ],
            ),
            const Divider(height: 24),
            Expanded(
              child: SingleChildScrollView(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    _buildSection(
                      context,
                      appL10n().invImpExcelFileStructure,
                      [
                        appL10n().invImpTheExcelTemplateHasOneSheet,
                        '',
                        appL10n().invImpImportant,
                        appL10n().invImpRowsWithTheSameInvoiceNumber,
                        appL10n().invImpYouCanEnterSeveralRowsSeveral,
                        appL10n().invImpHeaderFieldsTypeDateCustomerMust,
                        appL10n().invImpOnLaterRowsOfTheSame,
                        appL10n().invImpOnlyInvoiceNumberAndLineFields,
                      ],
                    ),
                    const SizedBox(height: 24),
                    _buildSection(
                      context,
                      appL10n().invImpRequiredColumns,
                      [
                        appL10n().invImpInvoiceHeaderColumnsFirstRowOnly,
                        appL10n().invImpInvoiceNumberInvoiceNumberForGrouping,
                        appL10n().invImpInvoiceTypeInvoiceTypeSalesPurchase,
                        appL10n().invImpDocumentDateInvoiceDateYyyyMm,
                        appL10n().invImpCurrencyCodeCurrencyCodeIrrUsd,
                        appL10n().invImpPersonCodeCustomerSupplierCodeRequired,
                        '',
                        appL10n().invImpInvoiceLineColumnsEveryRow,
                        appL10n().invImpProductCodeItemServiceCode,
                        appL10n().invImpQuantityQuantity,
                        appL10n().invImpUnitPriceUnitPrice,
                        '',
                        appL10n().invImpOptionalColumns,
                        appL10n().invImpIsProformaProformaTrueFalse,
                        appL10n().invImpDescriptionInvoiceNotes,
                        appL10n().invImpSellerCodeSellerMarketerCode,
                        appL10n().invImpDueDateDueDate,
                        appL10n().invImpPostInventoryPostInventoryTrueFalse,
                        appL10n().invImpUnitUnitMainSecondary,
                        appL10n().invImpDiscountTypeDiscountTypePercentAmount,
                        appL10n().invImpDiscountValueDiscountValue,
                        appL10n().invImpTaxRateTaxRatePercent,
                        appL10n().invImpLineDescriptionLineNotes,
                        appL10n().invImpMovementDirectionInOutProductionInvoices,
                        appL10n().invImpWarehouseCodeWarehouseCode,
                      ],
                    ),
                    const SizedBox(height: 24),
                    _buildSection(
                      context,
                      appL10n().invImpWorkedExample,
                      [
                        appL10n().invImpExampleASalesInvoiceWith2,
                        '',
                        appL10n().invImpRow1,
                        'INV-001 | sales | 2024-01-15 | IRR | FALSE | فاکتور فروش | CUST-001 | | 2024-02-15 | TRUE | P1001 | 10 | main | 100000 | amount | 5000 | 9',
                        '',
                        appL10n().invImpRow2EmptyHeaderColumns,
                        'INV-001 | | | | | | | | | | P1002 | 5 | main | 200000 | percent | 10 | 9',
                        '',
                        appL10n().invImpNoteTheSecondRowOnlyHas,
                      ],
                    ),
                    const SizedBox(height: 24),
                    _buildSection(
                      context,
                      appL10n().invImpHowToUse,
                      [
                        appL10n().invImp1DownloadTheTemplateClickDownload,
                        appL10n().invImp2FillTheFile,
                        appL10n().invImpChooseAUniqueInvoiceNumberFor,
                        appL10n().invImpFillTheHeaderCompletelyOnThe,
                        appL10n().invImpOnLaterRowsEnterOnlyInvoice,
                        appL10n().invImp3ReviewClickDryRunTo,
                        appL10n().invImp4ImportAfterFixingErrorsClick,
                      ],
                    ),
                    const SizedBox(height: 24),
                    _buildSection(
                      context,
                      appL10n().invImpImportantNotes,
                      [
                        appL10n().invImpProductCustomerCurrencyAndWarehouseCodes,
                        appL10n().invImpDateFormatYyyyMmDdOr,
                        appL10n().invImpForProductionInvoicesMovementIsRequired,
                        appL10n().invImpForSalesPurchaseInvoicesPersonCode,
                        appL10n().invImpOnLaterRowsOfEachInvoice,
                      ],
                    ),
                  ],
                ),
              ),
            ),
            const Divider(height: 24),
            Align(
              alignment: Alignment.centerLeft,
              child: TextButton.icon(
                onPressed: () => Navigator.of(context).pop(),
                icon: const Icon(Icons.close),
                label: Text(appL10n().close),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildSection(BuildContext context, String title, List<String> items) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          title,
          style: Theme.of(context).textTheme.titleMedium?.copyWith(
                fontWeight: FontWeight.bold,
                color: Theme.of(context).colorScheme.primary,
              ),
        ),
        const SizedBox(height: 12),
        ...items.map((item) {
          if (item.isEmpty) {
            return const SizedBox(height: 8);
          }
          return Padding(
            padding: const EdgeInsets.only(bottom: 6),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (item.startsWith('•'))
                  Padding(
                    padding: const EdgeInsets.only(top: 6, right: 8),
                    child: Text('•', style: TextStyle(color: Theme.of(context).colorScheme.primary)),
                  )
                else if (item.startsWith('  '))
                  const SizedBox(width: 16),
                Expanded(
                  child: Text(
                    item.startsWith('•') ? item.substring(1).trim() : item,
                    style: Theme.of(context).textTheme.bodyMedium,
                  ),
                ),
              ],
            ),
          );
        }),
      ],
    );
  }
}

