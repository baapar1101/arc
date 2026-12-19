// Isolated research page. No route is registered in the application.
// Keep the same Material API as the existing application until its SDK migration.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:hesabix_ui/core/auth_store.dart';
import 'package:hesabix_ui/services/crm_recovery_service.dart';

class CrmRecoveryCenterPage extends StatefulWidget {
  final int businessId;
  final AuthStore authStore;
  final CrmRecoveryGateway gateway;
  final bool researchEnabled;

  const CrmRecoveryCenterPage({
    super.key, required this.businessId, required this.authStore,
    required this.gateway, this.researchEnabled = false,
  });

  @override
  State<CrmRecoveryCenterPage> createState() => _CrmRecoveryCenterPageState();
}

class _CrmRecoveryCenterPageState extends State<CrmRecoveryCenterPage> {
  static const _sources = <String, String>{
    'all': 'همه منابع', 'notification': 'اعلان', 'sms': 'پیامک',
    'lead_outbox': 'رویداد سرنخ', 'deal_outbox': 'رویداد فرصت',
    'unproven_processing': 'پردازش بدون مدرک',
  };
  static const _statuses = <String, String>{
    'all': 'همه وضعیت‌ها', 'unresolved': 'تعیین‌تکلیف‌نشده',
    'review_required': 'نیازمند بررسی',
  };
  String _source = 'all';
  String _status = 'all';
  String? _state;
  Map<String, dynamic>? _counts;
  Map<String, dynamic>? _cursor;
  List<RecoveryItem> _items = [];
  String? _error;
  String? _notice;
  bool _busy = false;
  bool _mutating = false;
  bool _submitting = false;
  int _generation = 0;
  String? _sessionKey;
  bool get _authorized => widget.researchEnabled &&
      widget.authStore.apiKey?.isNotEmpty == true &&
      widget.authStore.currentBusiness?.id == widget.businessId &&
      widget.authStore.currentBusiness?.isOwner == true;

  bool _current(int generation) => mounted && generation == _generation &&
      _authorized && _sessionKey == widget.authStore.apiKey;

  @override
  void initState() {
    super.initState();
    widget.authStore.addListener(_authChanged);
    _sessionKey = widget.authStore.apiKey;
    if (_authorized) _load();
  }

  @override
  void didUpdateWidget(covariant CrmRecoveryCenterPage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.authStore != widget.authStore) {
      oldWidget.authStore.removeListener(_authChanged);
      widget.authStore.addListener(_authChanged);
    }
    if (oldWidget.businessId != widget.businessId ||
        oldWidget.authStore != widget.authStore ||
        oldWidget.gateway != widget.gateway ||
        oldWidget.researchEnabled != widget.researchEnabled) {
      _resetScope();
    }
  }

  void _authChanged() {
    if (!_authorized || _sessionKey != widget.authStore.apiKey || _state == null && !_busy) {
      _resetScope();
    }
  }

  void _resetScope() {
    _generation++;
    _sessionKey = widget.authStore.apiKey;
    setState(() {
      _items = [];
      _state = null;
      _counts = null;
      _cursor = null;
      _error = null;
      _notice = null;
      _busy = false;
      // A submitted mutation is not cancelled. Its completion remains ignored
      // after scope change; keep the single-flight guard until it settles.
    });
    if (_authorized && !_mutating) _load();
  }

  @override
  void dispose() {
    _generation++;
    widget.authStore.removeListener(_authChanged);
    super.dispose();
  }

  Future<void> _load({bool append = false}) async {
    if (!_authorized || _busy || _mutating || (append && _cursor == null)) return;
    final generation = ++_generation;
    final business = widget.businessId;
    final gateway = widget.gateway;
    final cursor = append ? _cursor : null;
    setState(() {
      _busy = true;
      _error = null;
      if (!append) {
        _items = [];
        _counts = null;
        _state = null;
        _cursor = null;
      }
    });
    try {
      final page = await gateway.inventory(business, source: _source, status: _status, cursor: cursor);
      if (!_current(generation)) return;
      final counts = await gateway.lifecycle(business);
      if (!_current(generation)) return;
      if (counts['state'] != page.lifecycle ||
          (cursor != null && page.nextCursor != null &&
            cursor.toString() == page.nextCursor.toString())) {
        throw const FormatException('Recovery snapshot changed');
      }
      setState(() {
        final unique = <String, RecoveryItem>{
          if (append) for (final item in _items) item.identity: item,
          for (final item in page.items) item.identity: item,
        };
        _items = unique.values.toList();
        _cursor = page.nextCursor;
        _state = page.lifecycle;
        _counts = counts;
      });
    } catch (error) {
      if (!_current(generation)) return;
      setState(() {
        _items = [];
        _counts = null;
        _state = null;
        _cursor = null;
        _error = recoveryErrorMessage(error);
      });
    } finally {
      if (_current(generation)) setState(() => _busy = false);
    }
  }

  Future<void> _confirm(RecoveryItem item) async {
    if (!_authorized || _busy || _mutating || !item.canQuarantine(_state ?? '')) return;
    final generation = _generation;
    final business = widget.businessId;
    final gateway = widget.gateway;
    // Reserve the UI mutation slot before the dialog opens.
    setState(() => _mutating = true);
    var submitted = false;
    try {
      bool checked = false;
      final confirmed = await showDialog<bool>(
        context: context, barrierDismissible: false,
        builder: (context) => StatefulBuilder(
          builder: (context, update) => AlertDialog(
            title: const Text('تأیید قرنطینه'),
            content: Column(mainAxisSize: MainAxisSize.min, children: [
              Text('ثبت‌نام ${item.enrollmentId}، گام ${item.stepOrder}'),
              const Text('نتیجه ارسال نامشخص می‌ماند. ارسال مجدد و بازگشت سهمیه مجاز نیست.'),
              CheckboxListTile(
                key: const Key('recovery-attestation'),
                value: checked, onChanged: (value) => update(() => checked = value == true),
                title: const Text('توقف Worker مربوطه را تأیید می‌کنم.'),
              ),
            ]),
            actions: [
              TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('انصراف')),
              FilledButton(key: const Key('recovery-confirm'),
                onPressed: checked ? () => Navigator.pop(context, true) : null,
                child: const Text('قرنطینه')),
            ],
          ),
        ),
      );
      if (confirmed != true || !checked || !_current(generation) ||
          !item.canQuarantine(_state ?? '')) {
        return;
      }
      submitted = true;
      setState(() => _submitting = true);
      await gateway.quarantine(business, item, attested: true);
      if (_current(generation)) {
        setState(() => _notice = 'قرنطینه ثبت شد؛ تحویل پیام همچنان نامشخص است.');
      }
    } catch (error) {
      if (_current(generation)) {
        setState(() => _notice = recoveryErrorMessage(error));
      }
    } finally {
      if (mounted) {
        setState(() {
          _mutating = false;
          _submitting = false;
        });
        // Reload authoritative counts and inventory even after an ambiguous
        // response. Never re-submit the POST automatically.
        if (_authorized && (submitted || !_current(generation))) await _load();
      }
    }
  }

  Widget _filter(String value, Map<String, String> options, ValueChanged<String> changed) {
    return DropdownButton<String>(
      value: value, isExpanded: true,
      items: options.entries.map((e) => DropdownMenuItem(value: e.key, child: Text(e.value))).toList(),
      onChanged: _busy || _mutating ? null : (v) {
        if (v == null) return;
        setState(() { changed(v); _notice = null; });
        _load();
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('مرکز بازیابی اتوماسیون CRM')),
      body: !_authorized
          ? const Center(child: Text('این صفحه آزمایشی فقط برای مالک مجاز کسب‌وکار در دسترس است.'))
          : ListView(padding: const EdgeInsets.all(16), children: [
              Text('وضعیت موتور: ${_state ?? 'نامشخص'}'),
              if (_counts != null) ...[
                Text('پردازش: ${_counts!['processing_enrollments']}'),
                Text('رویدادهای در حال اجرا: ${_counts!['lead_claimed']} / ${_counts!['deal_claimed']}'),
                Text(_counts!['can_pause'] == true ? 'آماده توقف' : 'توقف هنوز تأیید نشده است'),
              ],
              _filter(_source, _sources, (v) => _source = v),
              _filter(_status, _statuses, (v) => _status = v),
              OutlinedButton.icon(key: const Key('recovery-refresh'),
                onPressed: _busy || _mutating ? null : () => _load(),
                icon: const Icon(Icons.refresh), label: const Text('تازه‌سازی')),
              if (_busy || _submitting) const LinearProgressIndicator(),
              if (_notice != null) Text(_notice!),
              if (_error != null) Text(_error!),
              if (!_busy && _error == null && _state != null && _items.isEmpty)
                const Text('موردی برای نمایش وجود ندارد.'),
              for (final item in _items)
                Card(key: ValueKey(item.identity), child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text(_sources[item.source] ?? item.source, style: Theme.of(context).textTheme.titleMedium),
                    Text('ثبت‌نام ${item.enrollmentId} / گام ${item.stepOrder ?? 'نامشخص'}'),
                    Text(item.status),
                    Text(item.claimedAt?.toLocal().toString() ?? 'زمان ثبت نامشخص'),
                    if (item.cancellationRequested) const Text('درخواست لغو ثبت شده است'),
                    if (item.source == 'unproven_processing')
                      const Text('مدرک ثبت عملیات موجود نیست؛ بررسی دستی لازم است.'),
                    if (item.canQuarantine(_state ?? ''))
                      OutlinedButton(key: ValueKey('quarantine-${item.identity}'),
                        onPressed: _busy || _mutating ? null : () => _confirm(item),
                        child: const Text('بررسی و قرنطینه')),
                  ]),
                )),
              if (_cursor != null)
                OutlinedButton(key: const Key('recovery-next'),
                  onPressed: _busy || _mutating ? null : () => _load(append: true),
                  child: const Text('صفحه بعد')),
            ]),
    );
  }
}
