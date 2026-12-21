import 'quick_sales_offline_failure.dart';
import 'quick_sales_offline_outbox.dart';

enum QuickSalesOfflineFlushKind { synced, accepted, needsReview }

class QuickSalesOfflineFlushEvent {
  final QuickSalesOfflineFlushKind kind;
  final QuickSalesOfflineSale sale;
  final Map<String, dynamic> job;

  const QuickSalesOfflineFlushEvent({
    required this.kind,
    required this.sale,
    required this.job,
  });
}

/// فروش‌های pending را به همان endpoint ثبت فروش سریع می‌فرستد.
/// با خطای شبکه صف می‌ایستد. خطای قطعی کسب‌وکار برای بازبینی می‌ماند.
class QuickSalesOfflineSync {
  bool _busy = false;

  Future<List<QuickSalesOfflineFlushEvent>> flush({
    required QuickSalesOfflineOutbox outbox,
    required int businessId,
    required int userId,
    required Future<Map<String, dynamic>> Function(Map<String, dynamic> payload) enqueue,
    Set<String> skipRequestIds = const {},
  }) async {
    if (_busy) return const [];
    _busy = true;
    final events = <QuickSalesOfflineFlushEvent>[];
    try {
      await outbox.requeueInterrupted(businessId: businessId, userId: userId);
      final pending = await outbox.list(
        businessId: businessId,
        userId: userId,
        statuses: {QuickSalesOfflineStatus.pending},
      );
      for (final sale in pending) {
        if (skipRequestIds.contains(sale.requestId)) continue;
        final syncing = await outbox.markSyncing(sale);
        try {
          final job = await enqueue(syncing.payload);
          final status = job['status']?.toString();
          if (status == 'completed') {
            final saved = await outbox.markSynced(
              syncing,
              invoiceId: (job['invoice_id'] as num?)?.toInt() ?? (job['id'] as num?)?.toInt(),
              invoiceCode: job['invoice_code']?.toString() ?? job['code']?.toString(),
            );
            events.add(QuickSalesOfflineFlushEvent(
              kind: QuickSalesOfflineFlushKind.synced,
              sale: saved,
              job: job,
            ));
          } else if (status == 'failed' || status == 'dismissed') {
            final details = job['error_details'];
            final saved = await outbox.markNeedsReview(
              syncing,
              errorCode: job['error_code']?.toString() ??
                  (status == 'dismissed' ? 'QUICK_SALE_DISMISSED' : null),
              errorMessage: job['error_message']?.toString(),
              errorDetails: details is Map ? Map<String, dynamic>.from(details) : null,
            );
            events.add(QuickSalesOfflineFlushEvent(
              kind: QuickSalesOfflineFlushKind.needsReview,
              sale: saved,
              job: {
                ...job,
                'request_id': saved.requestId,
                'payload': job['payload'] is Map ? job['payload'] : saved.payload,
              },
            ));
          } else if (status == 'queued' || status == 'processing') {
            final saved = await outbox.markAccepted(syncing);
            events.add(QuickSalesOfflineFlushEvent(
              kind: QuickSalesOfflineFlushKind.accepted,
              sale: saved,
              job: job,
            ));
          } else {
            await outbox.markPending(syncing);
            break;
          }
        } catch (error) {
          if (QuickSalesOfflineFailure.isRetryable(error)) {
            await outbox.markPending(syncing);
            break;
          }
          final info = QuickSalesOfflineFailure.describe(error);
          final saved = await outbox.markNeedsReview(
            syncing,
            errorCode: info.code,
            errorMessage: info.message,
            errorDetails: info.details,
          );
          events.add(QuickSalesOfflineFlushEvent(
            kind: QuickSalesOfflineFlushKind.needsReview,
            sale: saved,
            job: {
              'request_id': saved.requestId,
              'status': 'failed',
              'error_code': info.code,
              'error_message': info.message,
              if (info.details != null) 'error_details': info.details,
              'payload': saved.payload,
            },
          ));
        }
      }
      return events;
    } finally {
      _busy = false;
    }
  }
}
