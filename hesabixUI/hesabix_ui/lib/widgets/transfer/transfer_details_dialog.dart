import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import '../../core/date_utils.dart';
import '../../core/calendar_controller.dart';
import '../../core/api_client.dart';
import '../../utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import '../../services/pdf_output_service.dart';

class TransferDetailsDialog extends StatefulWidget {
  final Map<String, dynamic> document;
  final CalendarController calendarController;
  const TransferDetailsDialog({
    super.key, 
    required this.document,
    required this.calendarController,
  });

  @override
  State<TransferDetailsDialog> createState() => _TransferDetailsDialogState();
}

class _TransferDetailsDialogState extends State<TransferDetailsDialog> {
  bool _isGeneratingPdf = false;

  String _typeFa(String? t) {
    switch (t) {
      case 'bank':
        return AppLocalizations.of(context).accountTypeBank;
      case 'cash_register':
        return AppLocalizations.of(context).cashBox;
      case 'petty_cash':
        return AppLocalizations.of(context).fixedAssetsCounterpartyPetty;
      default:
        return t ?? '';
    }
  }

  String _formatSourceDestination(String? type, String? name) {
    final typeFa = _typeFa(type);
    final nameStr = name ?? '';
    if (typeFa.isEmpty && nameStr.isEmpty) return '';
    return '$typeFa $nameStr'.trim();
  }

  Future<void> _generatePdf() async {
    setState(() {
      _isGeneratingPdf = true;
    });

    try {
      final api = ApiClient();
      final documentId = widget.document['id'] as int?;
      if (documentId == null) {
        throw Exception(AppLocalizations.of(context).xferDetDocumentIdWasNotFound);
      }
      
      final path = '/transfers/$documentId/pdf';
      final bytes = await api.downloadPdf(path);
      if (!mounted) return;
      await PdfOutputService.deliverPdf(
        context: context,
        bytes: bytes,
        filename: widget.document['code'] as String? ?? 'transfer',
        businessId: widget.document['business_id'] is num
            ? (widget.document['business_id'] as num).toInt()
            : int.tryParse('${widget.document['business_id'] ?? ''}'),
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

  @override
  Widget build(BuildContext context) {
    final lines = List<Map<String, dynamic>>.from(widget.document['account_lines'] as List? ?? const []);
    final code = widget.document['code'] as String? ?? '';
    final dateStr = widget.document['document_date'] as String? ?? '';
    final date = DateTime.tryParse(dateStr);
    final total = (widget.document['total_amount'] as num?)?.toStringAsFixed(0) ?? '0';
    final currencyCode = widget.document['currency_code'] as String? ?? AppLocalizations.of(context).taxCurrencyRial;
    
    // Get source and destination info
    final sourceType = widget.document['source_type'] as String?;
    final sourceName = widget.document['source_name'] as String?;
    final destinationType = widget.document['destination_type'] as String?;
    final destinationName = widget.document['destination_name'] as String?;
    
    final sourceText = _formatSourceDestination(sourceType, sourceName);
    final destinationText = _formatSourceDestination(destinationType, destinationName);
    
    return Dialog(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 800, maxHeight: 600),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
              child: Row(
                children: [
                  const Icon(Icons.swap_horiz),
                  const SizedBox(width: 8),
                  Expanded(child: Text(AppLocalizations.of(context).xferDetTransferDocumentP0('${code}'))),
                  IconButton(onPressed: () => Navigator.pop(context), icon: const Icon(Icons.close)),
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Chip(label: Text(AppLocalizations.of(context).rpDateP0('${HesabixDateUtils.formatForDisplay(date, widget.calendarController.isJalali)}'))),
                      const SizedBox(width: 8),
                      Chip(label: Text(AppLocalizations.of(context).xferDetTotalAmountP0P1('${total}', '${currencyCode}'))),
                    ],
                  ),
                  const SizedBox(height: 8),
                  if (sourceText.isNotEmpty || destinationText.isNotEmpty) ...[
                    Row(
                      children: [
                        Expanded(
                          child: Card(
                            child: Padding(
                              padding: const EdgeInsets.all(12),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(AppLocalizations.of(context).xferPgOrigin, style: TextStyle(fontWeight: FontWeight.bold)),
                                  Text(sourceText.isNotEmpty ? sourceText : AppLocalizations.of(context).taxVatUnknown),
                                ],
                              ),
                            ),
                          ),
                        ),
                        const SizedBox(width: 8),
                        const Icon(Icons.arrow_forward),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Card(
                            child: Padding(
                              padding: const EdgeInsets.all(12),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(AppLocalizations.of(context).xferPgDestination, style: TextStyle(fontWeight: FontWeight.bold)),
                                  Text(destinationText.isNotEmpty ? destinationText : AppLocalizations.of(context).taxVatUnknown),
                                ],
                              ),
                            ),
                          ),
                        ),
                      ],
                    ),
                  ],
                ],
              ),
            ),
            const Divider(height: 1),
            Expanded(
              child: ListView.separated(
                itemCount: lines.length,
                separatorBuilder: (_, separatorIndex) => const Divider(height: 1),
                itemBuilder: (context, i) {
                  final l = lines[i];
                  final name = (l['account_name'] as String?) ?? '';
                  final code = (l['account_code'] as String?) ?? '';
                  final side = (l['side'] as String?) ?? '';
                  final isCommission = (l['is_commission_line'] as bool?) ?? false;
                  final amount = (l['amount'] as num?)?.toStringAsFixed(0) ?? '';
                  
                  String sideText = '';
                  if (isCommission) {
                    sideText = AppLocalizations.of(context).feeAmount;
                  } else {
                    switch (side) {
                      case 'source':
                        sideText = AppLocalizations.of(context).xferPgOrigin;
                        break;
                      case 'destination':
                        sideText = AppLocalizations.of(context).xferPgDestination;
                        break;
                      default:
                        sideText = side;
                    }
                  }
                  
                  return ListTile(
                    leading: Icon(isCommission ? Icons.receipt_long : Icons.account_balance_wallet),
                    title: Text(name),
                    subtitle: Text(AppLocalizations.of(context).xferDetCodeP0SideP1('${code}', '${sideText}')),
                    trailing: Text('$amount $currencyCode'),
                  );
                },
              ),
            ),
            const Divider(height: 1),
            Padding(
              padding: const EdgeInsets.all(12),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.end,
                children: [
                  OutlinedButton.icon(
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
                  const SizedBox(width: 12),
                  FilledButton(
                    onPressed: () => Navigator.pop(context),
                    child: Text(AppLocalizations.of(context).close),
                  ),
                ],
              ),
            )
          ],
        ),
      ),
    );
  }
}
