import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/core/calendar_controller.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/models/expense_income_document.dart';
import 'package:hesabix_ui/services/expense_income_service.dart';
import 'package:hesabix_ui/utils/number_formatters.dart' show formatWithThousands;
import 'package:hesabix_ui/core/date_utils.dart' show HesabixDateUtils;
import 'package:hesabix_ui/utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import 'package:hesabix_ui/services/pdf_output_service.dart';

/// دیالوگ مشاهده جزئیات سند هزینه/درآمد
class ExpenseIncomeDetailsDialog extends StatefulWidget {
  final ExpenseIncomeDocument document;
  final CalendarController calendarController;
  final int businessId;
  final ApiClient apiClient;

  const ExpenseIncomeDetailsDialog({
    super.key,
    required this.document,
    required this.calendarController,
    required this.businessId,
    required this.apiClient,
  });

  @override
  State<ExpenseIncomeDetailsDialog> createState() => _ExpenseIncomeDetailsDialogState();
}

class _ExpenseIncomeDetailsDialogState extends State<ExpenseIncomeDetailsDialog> {
  bool _isGeneratingPdf = false;

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    final doc = widget.document;
    
    return Dialog(
      insetPadding: const EdgeInsets.all(16),
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 1000, maxHeight: 800),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // هدر دیالوگ
            _buildHeader(t, doc),
            
            // محتوای اصلی
            Expanded(
              child: SingleChildScrollView(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    // اطلاعات کلی سند
                    _buildDocumentInfo(t, doc),
                    
                    const SizedBox(height: 24),
                    
                    // خطوط حساب‌ها
                    _buildItemLines(t, doc),
                    
                    const SizedBox(height: 24),
                    
                    // خطوط طرف‌حساب‌ها
                    _buildCounterpartyLines(t, doc),
                  ],
                ),
              ),
            ),
            
            // دکمه‌های پایین
            _buildFooter(t),
          ],
        ),
      ),
    );
  }

  Widget _buildHeader(AppLocalizations t, ExpenseIncomeDocument doc) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Theme.of(context).colorScheme.primaryContainer,
        borderRadius: const BorderRadius.only(
          topLeft: Radius.circular(12),
          topRight: Radius.circular(12),
        ),
      ),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  AppLocalizations.of(context).rpDocumentDetailsP0('${doc.documentTypeName}'),
                  style: Theme.of(context).textTheme.titleLarge?.copyWith(
                    color: Theme.of(context).colorScheme.onPrimaryContainer,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  AppLocalizations.of(context).rpDocumentCodeP0('${doc.code}'),
                  style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                    color: Theme.of(context).colorScheme.onPrimaryContainer,
                  ),
                ),
              ],
            ),
          ),
          IconButton(
            onPressed: () => Navigator.pop(context),
            icon: const Icon(Icons.close),
            tooltip: AppLocalizations.of(context).close,
          ),
        ],
      ),
    );
  }

  Widget _buildDocumentInfo(AppLocalizations t, ExpenseIncomeDocument doc) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              AppLocalizations.of(context).rpDocumentOverview,
              style: Theme.of(context).textTheme.titleMedium,
            ),
            const SizedBox(height: 12),
            _buildInfoRow(AppLocalizations.of(context).documentType, doc.documentTypeName),
            _buildInfoRow(AppLocalizations.of(context).yearEndSplitBasisDocumentDate, HesabixDateUtils.formatForDisplay(doc.documentDate, widget.calendarController.isJalali)),
            _buildInfoRow(AppLocalizations.of(context).registrationDate, HesabixDateUtils.formatForDisplay(doc.registeredAt, widget.calendarController.isJalali)),
            _buildInfoRow(AppLocalizations.of(context).loanFacilitySummaryCurrency, doc.currencyCode ?? AppLocalizations.of(context).taxVatUnknown),
            _buildInfoRow(AppLocalizations.of(context).docDlgCreatedBy, doc.createdByName ?? AppLocalizations.of(context).taxVatUnknown),
            _buildInfoRow(AppLocalizations.of(context).totalAmount, AppLocalizations.of(context).aSupportBillingStatsAdminP0Irr('${formatWithThousands(doc.totalAmount)}')),
            if (doc.description != null && doc.description!.isNotEmpty)
              _buildInfoRow(AppLocalizations.of(context).reportTemplateFieldDescription, doc.description!),
          ],
        ),
      ),
    );
  }

  Widget _buildInfoRow(String label, String value) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 120,
            child: Text(
              '$label:',
              style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                fontWeight: FontWeight.w500,
              ),
            ),
          ),
          Expanded(
            child: Text(
              value,
              style: Theme.of(context).textTheme.bodyMedium,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildItemLines(AppLocalizations t, ExpenseIncomeDocument doc) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              AppLocalizations.of(context).rpAccountLinesP0('${doc.itemLinesCount}'),
              style: Theme.of(context).textTheme.titleMedium,
            ),
            const SizedBox(height: 12),
            if (doc.itemLines.isEmpty)
              Text(AppLocalizations.of(context).rpNoAccountLinesFound)
            else
              ...doc.itemLines.map((line) => _buildItemLineItem(line)),
          ],
        ),
      ),
    );
  }

  Widget _buildItemLineItem(ItemLine line) {
    return Container(
      margin: const EdgeInsets.only(bottom: 8),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        border: Border.all(color: Theme.of(context).colorScheme.outline),
        borderRadius: BorderRadius.circular(8),
      ),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  line.accountName,
                  style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                    fontWeight: FontWeight.w500,
                  ),
                ),
                Text(
                  AppLocalizations.of(context).rpCodeP0('${line.accountCode}'),
                  style: Theme.of(context).textTheme.bodySmall,
                ),
                if (line.description != null && line.description!.isNotEmpty)
                  Text(
                    line.description!,
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
              ],
            ),
          ),
          Text(
            AppLocalizations.of(context).aSupportBillingStatsAdminP0Irr('${formatWithThousands(line.amount)}'),
            style: Theme.of(context).textTheme.bodyMedium?.copyWith(
              fontWeight: FontWeight.w500,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildCounterpartyLines(AppLocalizations t, ExpenseIncomeDocument doc) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              AppLocalizations.of(context).eiDetPersonLinesP0('${doc.counterpartyLinesCount}'),
              style: Theme.of(context).textTheme.titleMedium,
            ),
            const SizedBox(height: 12),
            if (doc.counterpartyLines.isEmpty)
              Text(AppLocalizations.of(context).eiDetNoPersonLinesFound)
            else
              ...doc.counterpartyLines.map((line) => _buildCounterpartyLineItem(line)),
          ],
        ),
      ),
    );
  }

  Widget _buildCounterpartyLineItem(CounterpartyLine line) {
    return Container(
      margin: const EdgeInsets.only(bottom: 8),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        border: Border.all(color: Theme.of(context).colorScheme.outline),
        borderRadius: BorderRadius.circular(8),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      line.localizedDisplayName(AppLocalizations.of(context)),
                      style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                        fontWeight: FontWeight.w500,
                      ),
                    ),
                    Text(
                      AppLocalizations.of(context).rpTypeP0('${line.transactionTypeName}'),
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                    Text(
                      AppLocalizations.of(context).rpDateP0('${HesabixDateUtils.formatForDisplay(line.transactionDate, widget.calendarController.isJalali)}'),
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                  ],
                ),
              ),
              Column(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Text(
                    AppLocalizations.of(context).aSupportBillingStatsAdminP0Irr('${formatWithThousands(line.amount)}'),
                    style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                  if (line.commission != null && line.commission! > 0)
                    Text(
                      AppLocalizations.of(context).eiDetFeeP0Rial('${formatWithThousands(line.commission!)}'),
                      style: Theme.of(context).textTheme.bodySmall?.copyWith(
                        color: Theme.of(context).colorScheme.error,
                      ),
                    ),
                ],
              ),
            ],
          ),
          if (line.description != null && line.description!.isNotEmpty) ...[
            const SizedBox(height: 8),
            Text(
              line.description!,
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildFooter(AppLocalizations t) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Theme.of(context).colorScheme.surfaceContainerHighest,
        borderRadius: const BorderRadius.only(
          bottomLeft: Radius.circular(12),
          bottomRight: Radius.circular(12),
        ),
      ),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.end,
        children: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: Text(t.close),
          ),
          const SizedBox(width: 8),
          FilledButton.icon(
            onPressed: _isGeneratingPdf ? null : _generatePdf,
            icon: _isGeneratingPdf 
              ? const SizedBox(
                  width: 16,
                  height: 16,
                  child: CircularProgressIndicator(strokeWidth: 2),
                )
              : const Icon(Icons.picture_as_pdf),
            label: Text(_isGeneratingPdf ? AppLocalizations.of(context).generating : AppLocalizations.of(context).exportToPdf),
          ),
        ],
      ),
    );
  }

  Future<void> _generatePdf() async {
    setState(() {
      _isGeneratingPdf = true;
    });

    try {
      // ایجاد PDF از سند
      final service = ExpenseIncomeService(widget.apiClient);
      final pdfBytes = await service.generatePdf(widget.document.id);
      if (!mounted) return;

      // ذخیره فایل
      await PdfOutputService.deliverPdf(
        context: context,
        bytes: pdfBytes,
        filename: widget.document.code,
        businessId: widget.businessId,
        paperSize: 'A4',
      );
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(
        context,
        message: AppLocalizations.of(context).docDlgErrorGeneratingPdfP0('${ErrorExtractor.forContext(e, context)}'),
      );
      }
    } finally {
      if (mounted) {
        setState(() {
          _isGeneratingPdf = false;
        });
      }
    }
  }

}
