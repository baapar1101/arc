import 'dart:typed_data';

import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;

class QuickSalesOfflineReceiptLine {
  final String name;
  final num quantity;
  final num unitPrice;
  final num total;

  const QuickSalesOfflineReceiptLine({
    required this.name,
    required this.quantity,
    required this.unitPrice,
    required this.total,
  });
}

class QuickSalesOfflineReceiptPayment {
  final String label;
  final num amount;

  const QuickSalesOfflineReceiptPayment({
    required this.label,
    required this.amount,
  });
}

/// رسید موقت دستگاه. شماره رسمی فاکتور بعد از رسیدن فروش به سرور صادر می‌شود.
Future<Uint8List> buildQuickSalesOfflineReceipt({
  required pw.Font regular,
  required pw.Font bold,
  required String title,
  required String localNumberLabel,
  required String localReceiptNo,
  required String note,
  required String customerLabel,
  required String customerName,
  required String totalLabel,
  required String dateLabel,
  required String documentDate,
  required String totalText,
  required List<QuickSalesOfflineReceiptLine> lines,
  required List<QuickSalesOfflineReceiptPayment> payments,
  required String formatAmount(num value),
}) {
  final doc = pw.Document(
    theme: pw.ThemeData.withFont(base: regular, bold: bold),
  );
  doc.addPage(
    pw.Page(
      pageFormat: PdfPageFormat.roll80,
      textDirection: pw.TextDirection.rtl,
      build: (context) {
        return pw.Column(
          crossAxisAlignment: pw.CrossAxisAlignment.stretch,
          children: [
            pw.Text(title, style: pw.TextStyle(font: bold, fontSize: 14), textAlign: pw.TextAlign.center),
            pw.SizedBox(height: 6),
            pw.Text('$localNumberLabel $localReceiptNo', style: pw.TextStyle(font: bold, fontSize: 11)),
            pw.Text('$dateLabel $documentDate', style: const pw.TextStyle(fontSize: 9)),
            pw.Text('$customerLabel $customerName', style: const pw.TextStyle(fontSize: 9)),
            pw.SizedBox(height: 8),
            pw.Divider(),
            for (final line in lines) ...[
              pw.Text(line.name, style: pw.TextStyle(font: bold, fontSize: 10)),
              pw.Text(
                '${formatAmount(line.quantity)} × ${formatAmount(line.unitPrice)} = ${formatAmount(line.total)}',
                style: const pw.TextStyle(fontSize: 9),
              ),
              pw.SizedBox(height: 4),
            ],
            pw.Divider(),
            pw.Text('$totalLabel $totalText', style: pw.TextStyle(font: bold, fontSize: 12)),
            if (payments.isNotEmpty) pw.SizedBox(height: 6),
            for (final payment in payments)
              pw.Text(
                '${payment.label}: ${formatAmount(payment.amount)}',
                style: const pw.TextStyle(fontSize: 9),
              ),
            pw.SizedBox(height: 10),
            pw.Text(note, style: const pw.TextStyle(fontSize: 8)),
          ],
        );
      },
    ),
  );
  return doc.save();
}
