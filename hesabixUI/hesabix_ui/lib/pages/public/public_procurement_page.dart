import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';

import '../../services/procurement_api.dart';

/// پاسخ تأمین‌کننده با لینک یک‌بارمصرف. شبکه عمومی تأمین‌کننده نیست.
class PublicProcurementPage extends StatefulWidget {
  final String token;

  const PublicProcurementPage({super.key, required this.token});

  @override
  State<PublicProcurementPage> createState() => _PublicProcurementPageState();
}

class _PublicProcurementPageState extends State<PublicProcurementPage> {
  final _api = ProcurementApi();
  Map<String, dynamic>? _view;
  String? _error;
  bool _loading = true;
  final _prices = <int, TextEditingController>{};
  final _delivery = TextEditingController(text: '7');
  final _payment = TextEditingController(text: '30');
  final _freight = TextEditingController(text: '0');
  final _tax = TextEditingController(text: '0');
  final _discount = TextEditingController(text: '0');
  final _warranty = TextEditingController();
  final _reference = TextEditingController();
  final _amount = TextEditingController();
  final _note = TextEditingController();

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    for (final controller in _prices.values) {
      controller.dispose();
    }
    _delivery.dispose();
    _payment.dispose();
    _freight.dispose();
    _tax.dispose();
    _discount.dispose();
    _warranty.dispose();
    _reference.dispose();
    _amount.dispose();
    _note.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final view = await _api.publicView(widget.token);
      if (!mounted) return;
      setState(() {
        _view = view;
        _loading = false;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _error = procurementErrorText(error);
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(t.publicProcurementSupplierResponse)),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Center(child: Text(_error!))
              : _body(),
    );
  }

  Widget _body() {
    final view = _view ?? {};
    final kind = view['kind'];
    if (kind == 'rfq') return _bid(view);
    if (kind == 'order') return _ack(view);
    return _invoice(view);
  }

  Widget _bid(Map<String, dynamic> view) {
    final t = AppLocalizations.of(context);
    final lines = (view['lines'] as List? ?? []).whereType<Map>().map((row) => Map<String, dynamic>.from(row)).toList();
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Text('${view['title'] ?? ''} ${view['event_code'] ?? ''}', style: Theme.of(context).textTheme.titleLarge),
        Text(t.publicProcurementDeadline('${view['deadline_at'] ?? '—'}')),
        for (final line in lines)
          TextField(
            controller: _prices.putIfAbsent(line['id'] as int, TextEditingController.new),
            keyboardType: TextInputType.number,
            inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9.]'))],
            decoration: InputDecoration(labelText: '${line['description']} × ${line['qty']}'),
          ),
        TextField(controller: _freight, decoration: InputDecoration(labelText: t.publicProcurementFreight), keyboardType: TextInputType.number),
        TextField(controller: _tax, decoration: InputDecoration(labelText: t.tax), keyboardType: TextInputType.number),
        TextField(controller: _discount, decoration: InputDecoration(labelText: t.publicProcurementDiscount), keyboardType: TextInputType.number),
        TextField(controller: _warranty, decoration: InputDecoration(labelText: t.warranty)),
        TextField(controller: _delivery, decoration: InputDecoration(labelText: t.publicProcurementDeliveryDays), keyboardType: TextInputType.number),
        TextField(controller: _payment, decoration: InputDecoration(labelText: t.publicProcurementPaymentDays), keyboardType: TextInputType.number),
        const SizedBox(height: 12),
        FilledButton(onPressed: () => _submitBid(lines), child: Text(t.publicProcurementSubmitBid)),
      ],
    );
  }

  Future<void> _submitBid(List<Map<String, dynamic>> lines) async {
    final t = AppLocalizations.of(context);
    if (lines.isEmpty || lines.any((line) => (_prices[line['id']]?.text.trim().isEmpty ?? true))) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(t.publicProcurementPriceRequired)));
      return;
    }
    try {
      await _api.publicBid(widget.token, {
        'delivery_days': int.tryParse(_delivery.text) ?? 0,
        'payment_days': int.tryParse(_payment.text) ?? 0,
        'freight': num.tryParse(_freight.text) ?? 0,
        'tax': num.tryParse(_tax.text) ?? 0,
        'discount': num.tryParse(_discount.text) ?? 0,
        if (_warranty.text.trim().isNotEmpty) 'warranty': _warranty.text.trim(),
        'lines': [
          for (final line in lines)
            {'sourcing_line_id': line['id'], 'unit_price': num.parse(_prices[line['id']]!.text)}
        ],
      });
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(t.publicProcurementBidSaved)));
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(procurementErrorText(error))));
    }
  }

  Widget _ack(Map<String, dynamic> view) {
    final t = AppLocalizations.of(context);
    final lines = (view['lines'] as List? ?? []).whereType<Map>().map((row) => Map<String, dynamic>.from(row)).toList();
    final acknowledged = view['acknowledged_at'];
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Text('${view['code']}', style: Theme.of(context).textTheme.titleLarge),
        Text(t.publicProcurementDelivery('${view['delivery_date'] ?? '—'}')),
        if (acknowledged != null) Text(t.publicProcurementAlreadyAcknowledged('$acknowledged')),
        for (final line in lines)
          ListTile(
            title: Text('${line['description']}'),
            subtitle: Text(t.publicProcurementLineQtyPrice('${line['qty']}', '${line['unit_price']}')),
          ),
        const SizedBox(height: 12),
        FilledButton(
            onPressed: () async {
              try {
                await _api.publicAck(widget.token);
                await _load();
              } catch (error) {
                if (!mounted) return;
                ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(procurementErrorText(error))));
              }
            },
            child: Text(t.publicProcurementAcknowledgeOrder),
          ),
      ],
    );
  }

  Widget _invoice(Map<String, dynamic> view) {
    final t = AppLocalizations.of(context);
    final lines = (view['lines'] as List? ?? []).whereType<Map>().map((row) => Map<String, dynamic>.from(row)).toList();
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
          Text('${view['code'] ?? ''}', style: Theme.of(context).textTheme.titleLarge),
          Text(t.publicProcurementNoticeNoAccounting),
          for (final line in lines)
            ListTile(title: Text('${line['description']}'), subtitle: Text(t.publicProcurementLineQtyPrice('${line['qty']}', '${line['unit_price']}'))),
          TextField(controller: _reference, decoration: InputDecoration(labelText: t.publicProcurementYourInvoiceNumber)),
          TextField(controller: _amount, decoration: InputDecoration(labelText: t.publicProcurementAmount), keyboardType: TextInputType.number),
          TextField(controller: _note, decoration: InputDecoration(labelText: t.publicProcurementNote)),
          const SizedBox(height: 12),
          FilledButton(
            onPressed: () async {
              final amount = num.tryParse(_amount.text);
              if (_reference.text.trim().isEmpty || amount == null || amount <= 0) {
                ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(t.publicProcurementReferenceAmountRequired)));
                return;
              }
              try {
                await _api.publicInvoice(widget.token, {'reference': _reference.text.trim(), 'amount': amount, if (_note.text.trim().isNotEmpty) 'note': _note.text.trim()});
                if (!mounted) return;
                ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(t.publicProcurementInvoiceNoticeSent)));
              } catch (error) {
                if (!mounted) return;
                ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(procurementErrorText(error))));
              }
            },
            child: Text(t.publicProcurementSendInvoiceNotice),
          ),
      ],
    );
  }
}
