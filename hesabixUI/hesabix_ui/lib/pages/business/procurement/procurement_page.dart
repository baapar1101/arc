import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

import '../../../core/auth_store.dart';
import '../../../services/procurement_api.dart';

class ProcurementPage extends StatefulWidget {
  final int businessId;
  final AuthStore authStore;

  const ProcurementPage({super.key, required this.businessId, required this.authStore});

  @override
  State<ProcurementPage> createState() => _ProcurementPageState();
}

class _ProcurementPageState extends State<ProcurementPage> with SingleTickerProviderStateMixin {
  final _api = ProcurementApi();
  late final TabController _tabs;
  final _query = TextEditingController();
  bool _loading = true;
  String? _error;
  Map<String, dynamic> _dashboard = {};
  List<Map<String, dynamic>> _requisitions = [];
  List<Map<String, dynamic>> _orders = [];
  List<Map<String, dynamic>> _suppliers = [];
  List<Map<String, dynamic>> _budgets = [];
  List<Map<String, dynamic>> _budgetMovements = [];
  List<Map<String, dynamic>> _contracts = [];
  List<Map<String, dynamic>> _reorder = [];
  List<Map<String, dynamic>> _costCenters = [];
  List<Map<String, dynamic>> _sourcing = [];
  Map<String, dynamic> _settings = {};
  Map<String, dynamic>? _event;

  AppLocalizations get t => appL10n();
  bool _can(String action) {
    if (widget.authStore.hasBusinessPermission('procurement', 'admin')) return true;
    if (widget.authStore.hasBusinessPermission('procurement', action)) return true;
    if (action == 'view') {
      return widget.authStore.hasBusinessPermission('procurement', 'operate') ||
          widget.authStore.hasBusinessPermission('procurement', 'approve') ||
          widget.authStore.hasBusinessPermission('procurement', 'manage');
    }
    return false;
  }

  bool get _canPurchaseInvoice =>
      widget.authStore.hasBusinessPermission('invoices', 'add') ||
      widget.authStore.hasBusinessPermission('invoice_types', 'purchase');

  @override
  void initState() {
    super.initState();
    _tabs = TabController(length: 9, vsync: this);
    _reload();
  }

  @override
  void dispose() {
    _tabs.dispose();
    _query.dispose();
    super.dispose();
  }

  Future<void> _reload() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait<dynamic>([
        _api.dashboard(widget.businessId),
        _api.listRequisitions(widget.businessId),
        _api.listOrders(widget.businessId),
        _api.listSuppliers(widget.businessId),
        _api.listBudgets(widget.businessId),
        _api.listPendingBudgetMovements(widget.businessId),
        _api.listContracts(widget.businessId),
        _api.listReorder(widget.businessId),
        _api.getSettings(widget.businessId),
        _api.listCostCenters(widget.businessId),
        _api.listSourcing(widget.businessId),
      ]);
      if (!mounted) return;
      Map<String, dynamic>? openEvent = _event;
      if (openEvent != null && openEvent['id'] is int) {
        try {
          openEvent = await _api.getSourcing(widget.businessId, openEvent['id'] as int);
        } catch (_) {
          openEvent = null;
        }
      }
      if (!mounted) return;
      setState(() {
        _dashboard = Map<String, dynamic>.from(results[0] as Map);
        _requisitions = _maps((results[1] as Map)['items']);
        _orders = _maps((results[2] as Map)['items']);
        _suppliers = _maps((results[3] as Map)['items']);
        _budgets = _maps((results[4] as Map)['items']);
        _budgetMovements = List<Map<String, dynamic>>.from(results[5] as List);
        _contracts = _maps((results[6] as Map)['items']);
        _reorder = _maps((results[7] as Map)['items']);
        _settings = Map<String, dynamic>.from(results[8] as Map);
        _costCenters = List<Map<String, dynamic>>.from(results[9] as List);
        _sourcing = _maps((results[10] as Map)['items']);
        _event = openEvent;
        _loading = false;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _error = procurementErrorText(error);
      });
    }
  }

  List<Map<String, dynamic>> _maps(dynamic raw) {
    if (raw is! List) return [];
    return raw.whereType<Map>().map((row) => Map<String, dynamic>.from(row)).toList();
  }

  bool _tenderBidsScored(Map<String, dynamic> event) {
    final bids = _maps(event['invites']).map((invite) => invite['bid']).whereType<Map>().toList();
    if (bids.isEmpty) return false;
    return bids.every((bid) => bid['technical_score'] != null);
  }

  double _asNum(dynamic value) {
    if (value is num) return value.toDouble();
    return double.tryParse('$value') ?? 0;
  }

  double _payableUnit(Map<String, dynamic> order, Map<String, dynamic> line) {
    double ownOf(Map item) {
      final gross = _asNum(item['qty']) * _asNum(item['unit_price']) - _asNum(item['discount']);
      return gross > 0 ? gross : 0;
    }

    final own = ownOf(line);
    final base = _maps(order['lines']).fold<double>(0, (sum, item) => sum + ownOf(item));
    final share = base <= 0 ? 0.0 : _asNum(order['header_discount']) * own / base;
    final net = own - share;
    final qty = _asNum(line['qty']);
    if (qty <= 0) return _asNum(line['unit_price']);
    return (((net < 0 ? 0 : net) / qty) * 100).round() / 100;
  }

  int? _optionalId(String? raw) {
    final text = (raw ?? '').trim();
    if (text.isEmpty) return null;
    return int.tryParse(text);
  }

  String _itemKind(String? raw) => raw == 'service' ? 'service' : 'goods';

  List<_Field> _catalogInputs(Map? line) => [
        _Field('product_id', t.procProductIdForReceiptAndInvoice, number: true, initial: '${line?['product_id'] ?? ''}'),
        _Field('warehouse_id', t.procWarehouseId, number: true, initial: '${line?['warehouse_id'] ?? ''}'),
        _Field('item_kind', t.procGoodsOrService, initial: '${line?['item_kind'] ?? 'goods'}'),
      ];

  Map<String, dynamic> _catalogFields(Map<String, String> values) {
    final productId = _optionalId(values['product_id']);
    final warehouseId = _optionalId(values['warehouse_id']);
    return {
      'item_kind': _itemKind(values['item_kind']),
      if (productId != null) 'product_id': productId,
      if (warehouseId != null) 'warehouse_id': warehouseId,
    };
  }

  Map<String, dynamic> _keptOrderLine(
    Map line, {
    String? description,
    num? qty,
    num? price,
    num? discount,
    num? tax,
    String? itemKind,
    int? productId,
    int? warehouseId,
    bool replaceCatalog = false,
  }) {
    final product = replaceCatalog ? productId : line['product_id'];
    final warehouse = replaceCatalog ? warehouseId : line['warehouse_id'];
    return {
      'description': description ?? line['description'],
      'qty': qty ?? line['qty'],
      'unit_price': price ?? line['unit_price'] ?? 0,
      'discount': discount ?? line['discount'] ?? 0,
      'tax': tax ?? line['tax'] ?? 0,
      'item_kind': itemKind ?? line['item_kind'] ?? 'goods',
      if (product != null) 'product_id': product,
      if (warehouse != null) 'warehouse_id': warehouse,
      if (line['requisition_line_id'] != null) 'requisition_line_id': line['requisition_line_id'],
    };
  }

  Map<String, dynamic> _needLine(Map line, {Map<String, String>? values}) {
    if (values == null) {
      return {
        'description': line['description'],
        'qty': line['qty'],
        'unit_price': line['unit_price_estimate'] ?? line['unit_price'] ?? 0,
        'item_kind': line['item_kind'] ?? 'goods',
        if (line['product_id'] != null) 'product_id': line['product_id'],
        if (line['warehouse_id'] != null) 'warehouse_id': line['warehouse_id'],
      };
    }
    return {
      'description': values['description'],
      'qty': num.parse(values['qty']!),
      'unit_price': num.tryParse(values['price'] ?? '') ?? 0,
      ..._catalogFields(values),
    };
  }

  bool _orderClosable(Map<String, dynamic> row) {
    if (['draft', 'pending_approval', 'cancelled', 'closed'].contains(row['status'])) return false;
    final lines = _maps(row['lines']);
    if (lines.isEmpty) return false;
    var kept = false;
    for (final line in lines) {
      final ordered = _asNum(line['qty']) - _asNum(line['cancelled_qty']);
      if (ordered <= 0) continue;
      kept = true;
      if (_asNum(line['received_qty']) + 0.0001 < ordered || _asNum(line['invoiced_qty']) + 0.0001 < _asNum(line['accepted_qty'])) {
        return false;
      }
    }
    if (!kept) return false;
    return !_maps(row['invoices']).any((invoice) => invoice['match_status'] == 'exception');
  }

  bool _lineReceivable(Map<String, dynamic> order, Map<String, dynamic> line) {
    return ['approved', 'sent', 'partial', 'received'].contains(order['status']) && _asNum(line['open_qty']) > 0.0001;
  }

  bool _lineReturnable(Map<String, dynamic> order, Map<String, dynamic> line) {
    if (['draft', 'pending_approval', 'cancelled', 'closed'].contains(order['status'])) return false;
    return _asNum(line['accepted_qty']) - _asNum(line['invoiced_qty']) > 0.0001;
  }

  bool _orderBillable(Map<String, dynamic> row) {
    if (['draft', 'pending_approval', 'closed'].contains(row['status'])) return false;
    return _maps(row['lines']).any((line) => line['product_id'] != null && _asNum(line['accepted_qty']) > _asNum(line['invoiced_qty']) + 0.0001);
  }

  bool _matches(Map<String, dynamic> row) {
    final q = _query.text.trim();
    if (q.isEmpty) return true;
    return row.values.map((value) => '$value').join(' ').contains(q);
  }

  Future<void> _run(Future<void> Function() action) async {
    try {
      await action();
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(t.procDone)));
      }
      await _reload();
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(procurementErrorText(error))));
    }
  }

  Future<Map<String, String>?> _form(String title, List<_Field> fields) async {
    final controllers = {for (final field in fields) field.key: TextEditingController(text: field.initial)};
    final result = await showDialog<Map<String, String>>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(title),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              for (final field in fields)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: TextField(
                    controller: controllers[field.key],
                    keyboardType: field.number ? TextInputType.number : TextInputType.text,
                    inputFormatters: field.number ? [FilteringTextInputFormatter.allow(RegExp(r'[0-9.]'))] : null,
                    decoration: InputDecoration(labelText: field.label, helperText: field.help),
                  ),
                ),
            ],
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: Text(t.cancel)),
          FilledButton(
            onPressed: () {
              final missing = fields.where((field) => field.required && controllers[field.key]!.text.trim().isEmpty);
              if (missing.isNotEmpty) return;
              Navigator.pop(context, {for (final field in fields) field.key: controllers[field.key]!.text.trim()});
            },
            child: Text(t.save),
          ),
        ],
      ),
    );
    for (final controller in controllers.values) {
      controller.dispose();
    }
    return result;
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(t.procurementMenu),
        bottom: TabBar(
          controller: _tabs,
          isScrollable: true,
          tabs: [
            Tab(text: t.procDashboard),
            Tab(text: t.procNeeds),
            Tab(text: t.procOrders),
            Tab(text: t.procSourcing),
            Tab(text: t.procSuppliers),
            Tab(text: t.procBudgets),
            Tab(text: t.procContracts),
            Tab(text: t.procReorder),
            Tab(text: t.settings),
          ],
        ),
        actions: [IconButton(onPressed: _reload, icon: const Icon(Icons.refresh))],
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(12, 8, 12, 0),
            child: TextField(
              controller: _query,
              onChanged: (_) => setState(() {}),
              decoration: InputDecoration(
                prefixIcon: const Icon(Icons.search),
                hintText: t.procSearchTheLoadedLists,
                isDense: true,
              ),
            ),
          ),
          if (_error != null)
            Padding(
              padding: const EdgeInsets.all(12),
              child: Row(
                children: [
                  Expanded(child: Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error))),
                  TextButton(onPressed: _reload, child: Text(t.retry)),
                ],
              ),
            ),
          Expanded(
            child: _loading
                ? const Center(child: CircularProgressIndicator())
                : TabBarView(
                    controller: _tabs,
                    children: [
                      _dashboardTab(),
                      _requisitionsTab(),
                      _ordersTab(),
                      _sourcingTab(),
                      _suppliersTab(),
                      _budgetsTab(),
                      _contractsTab(),
                      _reorderTab(),
                      _settingsTab(),
                    ],
                  ),
          ),
        ],
      ),
    );
  }

  Widget _dashboardTab() {
    final cards = [
      [t.procRequisitionsAwaitingApproval, '${_dashboard['pending_requisitions'] ?? 0}'],
      [t.procOpenOrders, '${_dashboard['open_orders'] ?? 0}'],
      [t.procInvoiceExceptions, '${_dashboard['invoice_exceptions'] ?? 0}'],
      [t.procReorderSuggestions, '${_dashboard['reorder_open'] ?? 0}'],
    ];
    final expiring = _maps(_dashboard['expiring_contracts']);
    final warnings = _maps(_dashboard['budget_warnings']);
    return ListView(
      padding: const EdgeInsets.all(12),
      children: [
        Wrap(
          spacing: 12,
          runSpacing: 12,
          children: [
            for (final card in cards)
              SizedBox(
                width: 220,
                child: Card(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Text(card[0]), const SizedBox(height: 8), Text(card[1], style: Theme.of(context).textTheme.headlineSmall)]),
                  ),
                ),
              ),
          ],
        ),
        const SizedBox(height: 12),
        Text(t.procContractsEndingWithin30Days, style: Theme.of(context).textTheme.titleMedium),
        if (expiring.isEmpty) _empty(t.procNoContractsAreEndingSoon),
        for (final row in expiring.where(_matches)) ListTile(title: Text('${row['code']} ${row['title'] ?? ''}'), subtitle: Text('${row['end_date'] ?? ''}')),
        Text(t.procBudgetWarnings, style: Theme.of(context).textTheme.titleMedium),
        if (warnings.isEmpty) _empty(t.procNoBudgetHasReachedItsWarningThreshold),
        for (final row in warnings.where(_matches)) ListTile(title: Text('${row['name']}'), subtitle: Text(t.procAvailableP0('${row['available']}'))),
      ],
    );
  }

  Widget _requisitionsTab() {
    final rows = _requisitions.where(_matches).toList();
    return _list(
      onAdd: _can('operate') ? _createRequisition : null,
      empty: t.procNoPurchaseNeedsYet,
      children: [
        for (final row in rows)
          ExpansionTile(
            title: Text('${row['code']}'),
            subtitle: Text('${row['reason'] ?? ''} ${row['org_unit_name'] ?? ''}'),
            trailing: Chip(label: Text('${row['status']}')),
            children: [
              if (_can('operate') && (row['status'] == 'draft' || row['status'] == 'returned')) ...[
                TextButton(onPressed: () => _editRequisition(row), child: Text(t.edit)),
                TextButton(onPressed: () => _addNeedLine(row), child: Text(t.procAddLine)),
                TextButton(onPressed: () => _submitRequisition(row['id'] as int), child: Text(t.submit)),
              ],
              if (_can('approve') && row['status'] == 'pending_approval') ...[
                TextButton(onPressed: () => _run(() => _api.decide(widget.businessId, 'requisition', row['id'] as int, 'approve')), child: Text(t.procApprove)),
                TextButton(onPressed: () => _reject('requisition', row['id'] as int, action: 'return'), child: Text(t.procReturn)),
                TextButton(onPressed: () => _reject('requisition', row['id'] as int), child: Text(t.procReject)),
              ],
              if (_can('operate') && row['status'] == 'approved') ...[
                TextButton(onPressed: () => _orderFromNeed(row), child: Text(t.procCreateOrder)),
                TextButton(onPressed: () => _sourceFromNeed(row), child: Text(t.procRequestQuotes)),
              ],
              if (row['file_ids'] is List && (row['file_ids'] as List).isNotEmpty)
                ListTile(title: Text(t.procAttachments), subtitle: Text('${row['file_ids']}')),
              for (final step in _maps(row['approvals']))
                ListTile(
                  title: Text(t.procStepP0('${step['step_no']}')),
                  subtitle: Text(t.procUserP0P1('${step['approver_user_id'] ?? 'anyone with permission'}', '${step['status']}')),
                ),
              for (final line in _maps(row['lines']))
                ListTile(
                  title: Text('${line['description']}'),
                  subtitle: Text(t.procQtyP0EstimateP1P2P3('${line['qty']}', '${line['unit_price_estimate'] ?? 0}', '${line['product_id'] != null ? ' — product ' : ''}', '${line['product_id'] ?? ''}')),
                ),
            ],
          ),
      ],
    );
  }

  Widget _ordersTab() {
    final rows = _orders.where(_matches).toList();
    return _list(
      onAdd: _can('operate') ? _createOrder : null,
      empty: t.procNoPurchaseOrdersYet,
      children: [
        for (final row in rows)
          ExpansionTile(
            title: Text('${row['code']}'),
            subtitle: Text(t.procPersonP0TotalP1P2P3P4P5('${row['person_id']}', '${row['total']}', '${row['cost_center_id'] == null ? '' : ' — cost center '}', '${row['cost_center_id'] ?? ''}', '${row['delivery_date'] == null ? '' : ' — delivery '}', '${row['delivery_date'] ?? ''}')),
            trailing: Chip(label: Text('${row['status']}')),
            children: [
              if (_can('operate') && row['status'] == 'draft') ...[
                TextButton(onPressed: () => _editOrder(row), child: Text(t.edit)),
                TextButton(onPressed: () => _addOrderLine(row), child: Text(t.procAddLine)),
                TextButton(onPressed: () => _submitOrder(row['id'] as int), child: Text(t.submit)),
              ],
              if (_can('approve') && row['status'] == 'pending_approval') ...[
                TextButton(onPressed: () => _run(() => _api.decide(widget.businessId, 'order', row['id'] as int, 'approve')), child: Text(t.procApproveAndCommit)),
                TextButton(onPressed: () => _reject('order', row['id'] as int, action: 'return'), child: Text(t.procReturn)),
                TextButton(onPressed: () => _reject('order', row['id'] as int), child: Text(t.procReject)),
              ],
              if (_can('operate') && row['status'] == 'approved')
                TextButton(onPressed: () => _run(() => _api.sendOrder(widget.businessId, row['id'] as int)), child: Text(t.procSendToSupplier)),
              if (_can('operate') && !['closed', 'cancelled', 'draft'].contains(row['status']))
                TextButton(onPressed: () => _run(() => _api.cancelOrder(widget.businessId, row['id'] as int)), child: Text(t.procCancelOpenQuantity)),
              if (_can('operate') && _orderClosable(row))
                TextButton(onPressed: () => _run(() => _api.closeOrder(widget.businessId, row['id'] as int)), child: Text(t.close)),
              if (_can('operate') && !['cancelled', 'closed'].contains(row['status']))
                TextButton(onPressed: () => _prepay(row), child: Text(t.procPrepayment)),
              if (_can('operate') && _canPurchaseInvoice && _orderBillable(row))
                TextButton(onPressed: () => _invoice(row), child: Text(t.procSupplierInvoice)),
              if (_can('operate') && !['draft', 'pending_approval', 'cancelled'].contains(row['status']))
                TextButton(onPressed: () => _share(row), child: Text(t.procSupplierLink)),
              for (final link in _maps(row['share_links']))
                if (link['revoked'] != true && _can('operate'))
                  TextButton(onPressed: () => _run(() => _api.revokeShare(widget.businessId, link['id'] as int)), child: Text(t.procRevokeP0Link('${link['kind']}'))),
              if (row['file_ids'] is List && (row['file_ids'] as List).isNotEmpty)
                ListTile(title: Text(t.procAttachments), subtitle: Text('${row['file_ids']}')),
              for (final step in _maps(row['approvals']))
                ListTile(
                  title: Text(t.procStepP0('${step['step_no']}')),
                  subtitle: Text(t.procUserP0P1('${step['approver_user_id'] ?? 'anyone with permission'}', '${step['status']}')),
                ),
              for (final receipt in _maps(row['receipts'])) ...[
                ListTile(
                  title: Text(receipt['note'] == 'supplier_return' ? t.procReturnP0('${receipt['received_on'] ?? ''}') : t.procReceiptP0('${receipt['received_on'] ?? ''}')),
                  subtitle: Text(t.procWarehouseDocumentP0('${receipt['warehouse_document_ids'] is List && (receipt['warehouse_document_ids'] as List).isNotEmpty ? (receipt['warehouse_document_ids'] as List).join(', ') : (receipt['warehouse_document_id'] ?? '—')}')),
                ),
                for (final item in _maps(receipt['lines']))
                  ListTile(
                    title: Text(t.procLineP0('${item['order_line_id']}')),
                    subtitle: Text(t.procAcceptedP0RejectedP1QCP2('${item['qty']}', '${item['rejected_qty']}', '${item['qc_status']}')),
                  ),
              ],
              for (final invoice in _maps(row['invoices']))
                ListTile(
                  title: Text(t.procInvoiceDocumentP0('${invoice['document_id']}')),
                  subtitle: Text(t.procMatchP0P1('${invoice['match_status']}', '${invoice['price_variance_accepted'] == true ? ' — price difference accepted' : ''}')),
                ),
              for (final notice in _maps(row['portal_invoices']))
                ListTile(title: Text(t.procInvoiceNoticeP0('${notice['reference']}')), subtitle: Text(t.procAmountP0ThisNoticeIsNotAnAccountingDocument('${notice['amount']}'))),
              for (final payment in _maps(row['prepayments']))
                ListTile(title: Text(t.procPrepayment), subtitle: Text(t.procDocumentP0AmountP1('${payment['document_id']}', '${payment['amount']}'))),
              for (final line in _maps(row['lines']))
                ListTile(
                  title: Text('${line['description']}${line['product_id'] != null ? ' · ' : ''}${line['product_id'] ?? ''}'),
                  subtitle: Text(t.procOrderedP0PriceP1DiscountP2TaxP3AcceptedP4InvoicedP5P6P7('${line['qty']}', '${line['unit_price']}', '${line['discount'] ?? 0}', '${line['tax'] ?? 0}', '${line['accepted_qty']}', '${line['invoiced_qty']}', '${line['requisition_line_id'] == null ? '' : ', requisition line '}', '${line['requisition_line_id'] ?? ''}')),
                  trailing: _can('operate') && (_lineReceivable(row, line) || _lineReturnable(row, line))
                      ? Wrap(
                          spacing: 4,
                          children: [
                            if (_lineReceivable(row, line)) TextButton(onPressed: () => _receive(row, line), child: Text(t.procReceive)),
                            if (_lineReturnable(row, line)) TextButton(onPressed: () => _returnLine(row, line), child: Text(t.procReturn)),
                          ],
                        )
                      : null,
                ),
            ],
          ),
      ],
    );
  }

  Widget _sourcingTab() {
    final event = _event;
    return ListView(
      padding: const EdgeInsets.all(12),
      children: [
        if (_can('operate'))
          FilledButton(onPressed: _createSourcing, child: Text(t.procNewRFQOrTender)),
        if (event == null && _sourcing.where(_matches).isEmpty) _empty(t.procNoSourcingEventYet),
        if (event == null)
          for (final row in _sourcing.where(_matches))
            ListTile(
              title: Text('${row['code']} ${row['title']}'),
              subtitle: Text('${row['event_type']} — ${row['status']}'),
              onTap: () => _openSourcing(row['id'] as int),
            ),
        if (event != null) ...[
          Align(alignment: AlignmentDirectional.centerStart, child: TextButton(onPressed: () => setState(() => _event = null), child: Text(t.procBackToTheList))),
          ListTile(title: Text('${event['code']} ${event['title']}'), subtitle: Text('${event['event_type']} — ${event['status']}')),
          if (_can('operate') && (event['status'] == 'draft' || event['status'] == 'open')) ...[
            TextButton(onPressed: _invite, child: Text(t.procInviteSuppliers)),
            if (!(event['event_type'] == 'tender' && event['technical_opened_at'] != null))
              TextButton(onPressed: _internalBid, child: Text(t.procRecordABid)),
            if (event['requisition_id'] == null && !_maps(event['invites']).any((invite) => invite['bid'] != null))
              TextButton(onPressed: _addSourcingLine, child: Text(t.procAddLine)),
            TextButton(onPressed: _cancelSourcing, child: Text(t.procCancelEvent)),
          ],
          for (final line in _maps(event['lines']))
            ListTile(
              title: Text('${line['description']}'),
              subtitle: Text(t.procQtyP0P1P2P3P4('${line['qty']}', '${line['product_id'] == null ? '' : ' — product '}', '${line['product_id'] ?? ''}', '${line['warehouse_id'] == null ? '' : ' — warehouse '}', '${line['warehouse_id'] ?? ''}')),
            ),
          if (_can('approve') && event['status'] != 'cancelled' && event['status'] != 'awarded') TextButton(onPressed: _technicalScore, child: Text(t.procTechnicalScore)),
          if (event['event_type'] == 'tender' && _can('approve') && event['status'] != 'cancelled' && event['status'] != 'awarded') ...[
            if (event['technical_opened_at'] == null)
              TextButton(onPressed: () => _run(() async { _event = await _api.openTechnical(widget.businessId, event['id'] as int); }), child: Text(t.procOpenTechnical)),
            if (event['technical_opened_at'] != null && event['financial_opened_at'] == null && _tenderBidsScored(event))
              TextButton(onPressed: () => _run(() async { _event = await _api.openFinancial(widget.businessId, event['id'] as int); }), child: Text(t.procOpenFinancial)),
            TextButton(onPressed: _minutes, child: Text(t.procRecordMinutes)),
          ],
          if (_can('view') || _can('approve')) TextButton(onPressed: _compare, child: Text(t.procWeightedComparison)),
          for (final invite in _maps(event['invites']))
            ListTile(
              title: Text(t.procPersonP0('${invite['person_id']}')),
              subtitle: Text('${invite['status']} ${invite['bid'] == null ? '' : invite['bid']['total'] ?? t.procPriceSealed}'),
              trailing: Wrap(
                spacing: 4,
                children: [
                  if (_can('operate') && (event['status'] == 'draft' || event['status'] == 'open')) TextButton(onPressed: () => _shareInvite(invite), child: Text(t.procQuoteLink)),
                  for (final link in _maps(invite['share_links']))
                    if (link['revoked'] != true && _can('operate'))
                      TextButton(onPressed: () => _run(() => _api.revokeShare(widget.businessId, link['id'] as int)), child: Text(t.procRevokeLink)),
                  if (_can('approve') && (event['status'] == 'draft' || event['status'] == 'open') && invite['status'] == 'responded') TextButton(onPressed: () => _award(event, invite['id'] as int), child: Text(t.procAward)),
                ],
              ),
            ),
        ],
      ],
    );
  }

  Widget _suppliersTab() {
    final rows = _suppliers.where(_matches).toList();
    return _list(
      onAdd: _can('manage') ? _saveSupplier : null,
      empty: t.procNoSupplierProfileYetThePersonRecordStaysInPeopleThisListOnlyStoresApprovalSt,
      children: [
        for (final row in rows)
          ListTile(
            title: Text('${row['person_id']}'),
            subtitle: Text('${row['category'] ?? ''}'),
            trailing: Wrap(
              spacing: 4,
              children: [
                Chip(label: Text('${row['status']}')),
                TextButton(onPressed: () => _supplierDocuments(row), child: Text(t.documents)),
                if (_can('manage')) TextButton(onPressed: () => _score(row), child: Text(t.procScore)),
              ],
            ),
          ),
      ],
    );
  }

  Widget _budgetsTab() {
    final rows = _budgets.where(_matches).toList();
    return _list(
      onAdd: _can('manage') ? _createBudget : null,
      addLabel: t.procBudgetLine,
      empty: t.procNoProcurementBudgetYet,
      children: [
        if (_budgetMovements.any((row) => row['status'] != 'returned')) Text(t.procAwaitingApproval, style: Theme.of(context).textTheme.titleMedium),
        for (final movement in _budgetMovements.where((row) => row['status'] != 'returned' && _matches(row)))
          ListTile(
            title: Text(movement['kind'] == 'increase'
                ? t.procIncreaseP0('${movement['budget_name'] ?? movement['budget_id']}')
                : t.procTransferFromP0ToP1('${movement['budget_name'] ?? movement['budget_id']}', '${movement['counter_budget_name'] ?? movement['counter_budget_id']}')),
            subtitle: Text(t.procAmountP0P1('${movement['amount']}', '${movement['reason'] ?? ''}')),
            trailing: _can('approve')
                ? Wrap(
                    spacing: 4,
                    children: [
                      IconButton(tooltip: t.procApprove, onPressed: () => _run(() => _api.decide(widget.businessId, 'budget_movement', movement['id'] as int, 'approve')), icon: const Icon(Icons.check)),
                      IconButton(tooltip: t.procReturn, onPressed: () => _reject('budget_movement', movement['id'] as int, action: 'return'), icon: const Icon(Icons.undo)),
                      IconButton(tooltip: t.procReject, onPressed: () => _reject('budget_movement', movement['id'] as int), icon: const Icon(Icons.close)),
                    ],
                  )
                : null,
          ),
        if (_budgetMovements.any((row) => row['status'] == 'returned')) Text(t.procReturned, style: Theme.of(context).textTheme.titleMedium),
        for (final movement in _budgetMovements.where((row) => row['status'] == 'returned' && _matches(row)))
          ListTile(
            title: Text(movement['kind'] == 'increase'
                ? t.procIncreaseP0('${movement['budget_name'] ?? movement['budget_id']}')
                : t.procTransferFromP0ToP1('${movement['budget_name'] ?? movement['budget_id']}', '${movement['counter_budget_name'] ?? movement['counter_budget_id']}')),
            subtitle: Text(t.procAmountP0P1('${movement['amount']}', '${movement['reason'] ?? ''}')),
            trailing: _can('operate') ? TextButton(onPressed: () => _resubmitBudget(movement), child: Text(t.procResubmit)) : null,
          ),
        if (_can('operate') && _budgets.length >= 2)
          Align(alignment: AlignmentDirectional.centerStart, child: TextButton(onPressed: _transferBudget, child: Text(t.procTransferBetweenLines))),
        for (final row in rows)
          ListTile(
            title: Text('${row['name']} ${row['period_key']}'),
            subtitle: Text(t.procOriginalP0AvailableP1TransferHoldP2CommittedP3UnitP4ProjectP5CostCenterP6('${row['amount']}', '${row['available']}', '${row['pending_transfers'] ?? 0}', '${row['open_commitments']}', '${row['org_unit_name'] ?? '—'}', '${row['project_id'] ?? '—'}', '${row['cost_center_id'] ?? '—'}')),
            trailing: Wrap(
              spacing: 4,
              children: [
                if (row['warn'] == true) Chip(label: Text(t.procWarning)),
                if (_can('operate')) TextButton(onPressed: () => _increaseBudget(row), child: Text(t.procIncrease)),
              ],
            ),
          ),
      ],
    );
  }

  Widget _contractsTab() {
    final rows = _contracts.where(_matches).toList();
    return _list(
      onAdd: _can('manage') ? _createContract : null,
      empty: t.procNoContractsYet,
      children: [
        for (final row in rows)
          ListTile(
            title: Text('${row['code']} ${row['title'] ?? ''}'),
            subtitle: Text(t.procEndsP0CeilingP1ReleasedP2P3P4P5P6P7('${row['end_date'] ?? '—'}', '${row['ceiling_amount'] ?? '—'}', '${row['released_amount'] ?? 0}', '${_maps(row['lines']).isEmpty || _asNum(_maps(row['lines']).first['discount_percent']) == 0 ? '' : ' — discount '}', '${_maps(row['lines']).isEmpty || _asNum(_maps(row['lines']).first['discount_percent']) == 0 ? '' : _maps(row['lines']).first['discount_percent']}', '${_maps(row['lines']).isEmpty || _asNum(_maps(row['lines']).first['discount_percent']) == 0 ? '' : '%'}', '${_maps(row['lines']).isEmpty || _maps(row['lines']).first['warehouse_id'] == null ? '' : ' — warehouse '}', '${_maps(row['lines']).isEmpty || _maps(row['lines']).first['warehouse_id'] == null ? '' : _maps(row['lines']).first['warehouse_id']}')),
            trailing: Wrap(spacing: 4, children: [
              Chip(label: Text('${row['status']}')),
              if (_can('manage') && row['status'] == 'draft')
                IconButton(tooltip: t.procActivate, onPressed: () => _run(() => _api.activateContract(widget.businessId, row['id'] as int)), icon: const Icon(Icons.play_arrow)),
              if (_can('operate') && row['status'] == 'active')
                IconButton(tooltip: t.procReleaseOrder, onPressed: () => _releaseContract(row), icon: const Icon(Icons.output)),
              if (_can('manage'))
                IconButton(tooltip: t.procGuarantee, onPressed: () => _guarantee(row), icon: const Icon(Icons.verified_user_outlined)),
            ]),
          ),
      ],
    );
  }

  Widget _reorderTab() {
    final rows = _reorder.where(_matches).toList();
    return _list(
      onAdd: _can('operate') ? () => _run(() => _api.refreshReorder(widget.businessId)) : null,
      addLabel: t.procRefreshFromReorderPoint,
      empty: t.procNoOpenSuggestionRefreshCreatesADraftNeedOnlyAfterYouConvertItNeverAnOrder,
      children: [
        TextButton(onPressed: _lookupSources, child: Text(t.procInternalProductSources)),
        for (final row in rows)
          ListTile(
            title: Text(t.procProductP0('${row['product_id']}')),
            subtitle: Text(t.procSuggestedP0OnHandP1OpenPOP2LeadTimeP3DaysSourceP4LastPriceP5TheReorderPointI('${row['suggested_qty']}', '${row['on_hand']}', '${row['open_qty']}', '${row['lead_time_days'] ?? '—'}', '${row['source_name'] ?? '—'}', '${row['last_price'] ?? '—'}')),
            trailing: _can('operate') ? TextButton(onPressed: () => _run(() => _api.convertReorder(widget.businessId, row['id'] as int)), child: Text(t.procCreateNeed)) : null,
          ),
      ],
    );
  }

  Widget _list({required List<Widget> children, required String empty, VoidCallback? onAdd, String? addLabel}) {
    return ListView(
      padding: const EdgeInsets.all(12),
      children: [
        if (onAdd != null) Align(alignment: AlignmentDirectional.centerStart, child: FilledButton(onPressed: onAdd, child: Text(addLabel ?? t.procNew))),
        if (children.isEmpty) _empty(empty),
        ...children,
      ],
    );
  }

  Widget _empty(String text) => Padding(padding: const EdgeInsets.symmetric(vertical: 16), child: Text(text));

  List<String> _ids(String? raw) {
    if (raw == null || raw.trim().isEmpty) return const [];
    return raw.split(',').map((item) => item.trim()).where((item) => item.isNotEmpty).toList();
  }

  Widget _settingsTab() {
    return ListView(
      padding: const EdgeInsets.all(12),
      children: [
        ListTile(title: Text(t.procMode), subtitle: Text('${_settings['mode'] ?? ''}')),
        ListTile(title: Text(t.procQuantityPriceTolerance), subtitle: Text('${_settings['qty_tolerance_pct'] ?? 0} / ${_settings['price_tolerance'] ?? 0}')),
        ListTile(title: Text(t.procBudgetRequired), subtitle: Text('${_settings['budget_required'] == true}')),
        ListTile(title: Text(t.procDirectPurchaseOrder), subtitle: Text('${_settings['allow_direct_po'] == true}')),
        if (_can('manage'))
          FilledButton(onPressed: _editSettings, child: Text(t.procEditSettings)),
        const SizedBox(height: 16),
        Text(t.procCostCenters, style: Theme.of(context).textTheme.titleMedium),
        if (_costCenters.isEmpty) _empty(t.procNoCostCenterYet),
        for (final row in _costCenters) ListTile(title: Text('${row['code']} ${row['name']}')),
        if (_can('manage')) TextButton(onPressed: _addCostCenter, child: Text(t.procNewCostCenter)),
        if (_can('manage')) TextButton(onPressed: _addDelegation, child: Text(t.procApprovalDelegate)),
      ],
    );
  }

  Future<void> _createRequisition() async {
    final values = await _form(t.procPurchaseNeed, [
      _Field('description', t.description, required: true),
      _Field('qty', t.procQuantity, number: true, required: true, initial: '1'),
      _Field('price', t.procEstimatedPrice, number: true, initial: '0'),
      ..._catalogInputs(null),
      _Field('reason', t.procReason),
      _Field('org_unit_name', t.procOrgUnitNameWhenOfficeAutomationIsOff),
      _Field('file_ids', t.procFileIdsCommaSeparated),
    ]);
    if (values == null) return;
    final payload = <String, dynamic>{
      'reason': values['reason'],
      'org_unit_name': values['org_unit_name'],
      'file_ids': _ids(values['file_ids']),
      'lines': [
        _needLine(const {}, values: values),
      ],
    };
    await _saveNeed((body) => _api.createRequisition(widget.businessId, body), payload);
  }

  Future<void> _saveNeed(Future<void> Function(Map<String, dynamic> payload) send, Map<String, dynamic> payload) async {
    try {
      await send(payload);
    } catch (error) {
      if (procurementErrorCode(error) != 'DUPLICATE_BUY_RISK' || !mounted) {
        if (!mounted) return;
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(procurementErrorText(error))));
        return;
      }
      final accept = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: Text(t.procDemandIsAlreadyCovered),
          content: Text(t.procStockAndOpenOrdersAlreadyCoverThisQuantitySaveItAnyway),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context, false), child: Text(t.cancel)),
            FilledButton(onPressed: () => Navigator.pop(context, true), child: Text(t.procSaveAnyway)),
          ],
        ),
      );
      if (accept != true) return;
      payload['acknowledge_duplicate'] = true;
      try {
        await send(payload);
      } catch (retry) {
        if (!mounted) return;
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(procurementErrorText(retry))));
        return;
      }
    }
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(t.procDone)));
    await _reload();
  }

  Future<void> _editRequisition(Map<String, dynamic> row) async {
    final lines = _maps(row['lines']);
    final first = lines.isEmpty ? <String, dynamic>{} : lines.first;
    final values = await _form(t.procEditPurchaseNeed, [
      _Field('description', t.description, required: true, initial: '${first['description'] ?? ''}'),
      _Field('qty', t.procQuantity, number: true, required: true, initial: '${first['qty'] ?? 1}'),
      _Field('price', t.procEstimatedPrice, number: true, initial: '${first['unit_price_estimate'] ?? 0}'),
      ..._catalogInputs(first),
      _Field('reason', t.procReason, initial: '${row['reason'] ?? ''}'),
      _Field('org_unit_name', t.procOrgUnit, initial: '${row['org_unit_name'] ?? ''}'),
      _Field('file_ids', t.procFileIdsCommaSeparated, initial: row['file_ids'] is List ? (row['file_ids'] as List).join(', ') : ''),
    ]);
    if (values == null) return;
    await _saveNeed(
      (body) => _api.updateRequisition(widget.businessId, row['id'] as int, body),
      {
        'reason': values['reason'],
        'org_unit_name': values['org_unit_name'],
        'file_ids': _ids(values['file_ids']),
        'lines': [
          _needLine(first, values: values),
          for (final line in lines.skip(1)) _needLine(line),
        ],
      },
    );
  }

  Future<void> _addNeedLine(Map<String, dynamic> row) async {
    final values = await _form(t.procNewLine, [
      _Field('description', t.description, required: true),
      _Field('qty', t.procQuantity, number: true, required: true, initial: '1'),
      _Field('price', t.procEstimatedPrice, number: true, initial: '0'),
      ..._catalogInputs(null),
    ]);
    if (values == null) return;
    await _saveNeed(
      (body) => _api.updateRequisition(widget.businessId, row['id'] as int, body),
      {
        'lines': [
          for (final line in _maps(row['lines'])) _needLine(line),
          _needLine(const {}, values: values),
        ],
      },
    );
  }

  Future<void> _createOrder() async {
    final values = await _form(t.procDirectOrder, [
      _Field('person_id', t.procSupplierPersonId, number: true, required: true),
      _Field('description', t.description, required: true),
      _Field('qty', t.procQuantity, number: true, required: true, initial: '1'),
      _Field('price', t.procUnitPrice, number: true, required: true),
      _Field('discount', t.procLineDiscount, number: true, initial: '0'),
      _Field('tax', t.procLineTax, number: true, initial: '0'),
      ..._catalogInputs(null),
      _Field('header_discount', t.procHeaderDiscount, number: true, initial: '0'),
      _Field('currency_id', t.procCurrencyId, number: true, required: true, help: t.procRequiredBeforeInvoicing),
      _Field('budget_id', t.procBudgetIdIfRequired, number: true),
      _Field('cost_center_id', t.procCostCenterId, number: true),
      _Field('file_ids', t.procFileIdsCommaSeparated),
    ]);
    if (values == null) return;
    await _run(() => _api.createOrder(widget.businessId, {
          'person_id': int.parse(values['person_id']!),
          'currency_id': int.parse(values['currency_id']!),
          'header_discount': num.tryParse(values['header_discount'] ?? '') ?? 0,
          if ((values['budget_id'] ?? '').isNotEmpty) 'budget_id': int.parse(values['budget_id']!),
          if ((values['cost_center_id'] ?? '').isNotEmpty) 'cost_center_id': int.parse(values['cost_center_id']!),
          'file_ids': _ids(values['file_ids']),
          'lines': [
            {
              'description': values['description'],
              'qty': num.parse(values['qty']!),
              'unit_price': num.parse(values['price']!),
              'discount': num.tryParse(values['discount'] ?? '') ?? 0,
              'tax': num.tryParse(values['tax'] ?? '') ?? 0,
              ..._catalogFields(values),
            }
          ],
        }));
  }

  Future<void> _editOrder(Map<String, dynamic> row) async {
    final lines = _maps(row['lines']);
    final first = lines.isEmpty ? <String, dynamic>{} : lines.first;
    final values = await _form(t.procEditOrder, [
      _Field('description', t.description, required: true, initial: '${first['description'] ?? ''}'),
      _Field('qty', t.procQuantity, number: true, required: true, initial: '${first['qty'] ?? 1}'),
      _Field('price', t.procUnitPrice, number: true, required: true, initial: '${first['unit_price'] ?? 0}'),
      _Field('discount', t.procLineDiscount, number: true, initial: '${first['discount'] ?? 0}'),
      _Field('tax', t.procLineTax, number: true, initial: '${first['tax'] ?? 0}'),
      ..._catalogInputs(first),
      _Field('currency_id', t.procCurrencyId, number: true, required: true, initial: '${row['currency_id'] ?? ''}'),
      _Field('budget_id', t.procBudgetId, number: true, initial: '${row['budget_id'] ?? ''}'),
      _Field('cost_center_id', t.procCostCenterId, number: true, initial: '${row['cost_center_id'] ?? ''}'),
      _Field('freight', t.procFreight, number: true, initial: '${row['freight'] ?? 0}'),
      _Field('header_discount', t.procHeaderDiscount, number: true, initial: '${row['header_discount'] ?? 0}'),
      _Field('file_ids', t.procFileIdsCommaSeparated, initial: row['file_ids'] is List ? (row['file_ids'] as List).join(', ') : ''),
    ]);
    if (values == null) return;
    final edited = _keptOrderLine(
      first,
      description: values['description'],
      qty: num.parse(values['qty']!),
      price: num.parse(values['price']!),
      discount: num.tryParse(values['discount'] ?? '') ?? 0,
      tax: num.tryParse(values['tax'] ?? '') ?? 0,
      itemKind: _itemKind(values['item_kind']),
      productId: _optionalId(values['product_id']),
      warehouseId: _optionalId(values['warehouse_id']),
      replaceCatalog: true,
    );
    await _run(() => _api.updateOrder(widget.businessId, row['id'] as int, {
          'currency_id': int.parse(values['currency_id']!),
          if ((values['budget_id'] ?? '').isNotEmpty) 'budget_id': int.parse(values['budget_id']!),
          if ((values['cost_center_id'] ?? '').isNotEmpty) 'cost_center_id': int.parse(values['cost_center_id']!),
          'freight': num.tryParse(values['freight'] ?? '') ?? 0,
          'header_discount': num.tryParse(values['header_discount'] ?? '') ?? 0,
          'file_ids': _ids(values['file_ids']),
          'lines': [
            edited,
            for (final line in lines.skip(1)) _keptOrderLine(line),
          ],
        }));
  }

  Future<void> _addOrderLine(Map<String, dynamic> row) async {
    final values = await _form(t.procNewLine, [
      _Field('description', t.description, required: true),
      _Field('qty', t.procQuantity, number: true, required: true, initial: '1'),
      _Field('price', t.procUnitPrice, number: true, required: true),
      _Field('discount', t.procLineDiscount, number: true, initial: '0'),
      _Field('tax', t.procLineTax, number: true, initial: '0'),
      ..._catalogInputs(null),
    ]);
    if (values == null) return;
    await _run(() => _api.updateOrder(widget.businessId, row['id'] as int, {
          'lines': [
            for (final line in _maps(row['lines'])) _keptOrderLine(line),
            {
              'description': values['description'],
              'qty': num.parse(values['qty']!),
              'unit_price': num.parse(values['price']!),
              'discount': num.tryParse(values['discount'] ?? '') ?? 0,
              'tax': num.tryParse(values['tax'] ?? '') ?? 0,
              ..._catalogFields(values),
            },
          ],
        }));
  }

  Future<void> _invoice(Map<String, dynamic> order) async {
    final lines = _maps(order['lines']).where((line) => line['product_id'] != null && _asNum(line['accepted_qty']) > _asNum(line['invoiced_qty']) + 0.0001).toList();
    if (lines.isEmpty) return;
    final values = await _form(t.procSupplierInvoice, [
      for (final line in lines) ...[
        _Field('qty_${line['id']}', t.procQuantityP0('${line['description']}'), number: true, initial: '${_asNum(line['accepted_qty']) - _asNum(line['invoiced_qty'])}'),
        _Field('price_${line['id']}', t.procPriceAfterDiscountP0('${line['description']}'), number: true, initial: '${_payableUnit(order, line)}'),
      ],
      if (_can('approve')) _Field('accept', t.procN1ToAcceptAPriceDifference, initial: '0'),
    ]);
    if (values == null) return;
    final selected = <Map<String, dynamic>>[];
    for (final line in lines) {
      final qty = num.tryParse(values['qty_${line['id']}'] ?? '') ?? 0;
      final price = num.tryParse(values['price_${line['id']}'] ?? '');
      if (qty <= 0) continue;
      if (price == null) return;
      selected.add({'order_line_id': line['id'], 'qty': qty, 'unit_price': price});
    }
    if (selected.isEmpty) return;
    await _run(() => _api.invoice(widget.businessId, order['id'] as int, {
          'accept_price_variance': _can('approve') && values['accept'] == '1',
          'lines': selected,
        }));
  }

  Future<void> _showToken(Map<String, dynamic> link) async {
    if (!mounted) return;
    await showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(t.procTokenShownOnce),
        content: SelectableText('/public/procurement/${link['token']}'),
        actions: [
          if (link['id'] != null)
            TextButton(
              onPressed: () async {
                try {
                  await _api.revokeShare(widget.businessId, link['id'] as int);
                  if (context.mounted) Navigator.pop(context);
                } catch (error) {
                  if (!context.mounted) return;
                  ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(procurementErrorText(error))));
                }
              },
              child: Text(t.procRevoke),
            ),
          TextButton(onPressed: () => Navigator.pop(context), child: Text(t.close)),
        ],
      ),
    );
  }

  Future<void> _openSourcing(int id) async {
    await _run(() async {
      _event = await _api.getSourcing(widget.businessId, id);
    });
  }

  Future<void> _shareInvite(Map<String, dynamic> invite) async {
    try {
      final link = await _api.share(widget.businessId, {
        'kind': 'rfq',
        'entity_id': invite['id'],
        'person_id': invite['person_id'],
      });
      await _showToken(link);
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(procurementErrorText(error))));
    }
  }

  Future<void> _share(Map<String, dynamic> order) async {
    final values = await _form(t.procSupplierLink, [
      _Field('kind', t.procOrderOrInvoice, initial: 'order', required: true),
    ]);
    if (values == null) return;
    try {
      final link = await _api.share(widget.businessId, {
        'kind': values['kind'] == 'invoice' ? 'invoice' : 'order',
        'entity_id': order['id'],
        'person_id': order['person_id'],
      });
      await _showToken(link);
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(procurementErrorText(error))));
    }
  }

  Future<void> _receive(Map<String, dynamic> order, Map<String, dynamic> line) async {
    final values = await _form(t.procReceipt, [
      _Field('qty', t.procAcceptedQuantity, number: true, required: true, initial: '${line['open_qty'] ?? ''}'),
      _Field('rejected', t.procRejectedQuantity, number: true, initial: '0'),
      _Field('warehouse_id', t.procWarehouseForAStockedProduct, number: true),
      _Field('qc', t.procAcceptConditionalOrReject, initial: 'accept', required: true),
    ]);
    if (values == null) return;
    await _run(() => _api.receive(widget.businessId, order['id'] as int, {
          'lines': [
            {
              'order_line_id': line['id'],
              'qty': num.parse(values['qty']!),
              'rejected_qty': num.tryParse(values['rejected'] ?? '') ?? 0,
              if ((values['warehouse_id'] ?? '').isNotEmpty) 'warehouse_id': int.parse(values['warehouse_id']!),
              'qc_status': (values['qc'] == 'reject' || values['qc'] == 'conditional') ? values['qc'] : 'accept',
            }
          ],
        }));
  }

  Future<void> _reject(String entityType, int id, {String action = 'reject'}) async {
    final values = await _form(action == 'return' ? t.procReturnReason : t.procRejectionReason, [_Field('note', t.procReason, required: true)]);
    if (values == null) return;
    await _run(() => _api.decide(widget.businessId, entityType, id, action, note: values['note']));
  }

  Future<List<int>?> _askApprovers() async {
    final values = await _form(t.procApprovalPath, [
      _Field('approvers', t.procApproverUserIdsInOrderCommaSeparatedEmptyUsesTheDefaultApproverOrAnyoneWithP),
    ]);
    if (values == null) return null;
    return (values['approvers'] ?? '').split(',').map((item) => int.tryParse(item.trim())).whereType<int>().toList();
  }

  Future<void> _submitRequisition(int id) async {
    final ids = await _askApprovers();
    if (ids == null) return;
    await _run(() => _api.submitRequisition(widget.businessId, id, approverIds: ids));
  }

  Future<void> _submitOrder(int id) async {
    final ids = await _askApprovers();
    if (ids == null) return;
    await _run(() => _api.submitOrder(widget.businessId, id, approverIds: ids));
  }

  Future<void> _orderFromNeed(Map<String, dynamic> row) async {
    final values = await _form(t.procOrderFromNeed, [
      _Field('person_id', t.procSupplierPersonId, number: true, required: true),
      _Field('currency_id', t.procCurrencyId, number: true, required: true),
      _Field('budget_id', t.procBudgetId, number: true),
    ]);
    if (values == null) return;
    await _run(() => _api.orderFromRequisition(widget.businessId, row['id'] as int, {
          'person_id': int.parse(values['person_id']!),
          'currency_id': int.parse(values['currency_id']!),
          if ((values['budget_id'] ?? '').isNotEmpty) 'budget_id': int.parse(values['budget_id']!),
        }));
  }

  Future<void> _sourceFromNeed(Map<String, dynamic> row) async {
    final values = await _form(t.procQuotesFromThisNeed, [
      _Field('title', t.procTitle, required: true, initial: '${row['code'] ?? ''}'),
      _Field('event_type', t.procRfqOrTender, initial: 'rfq', required: true),
    ]);
    if (values == null) return;
    await _run(() async {
      _event = await _api.createSourcing(widget.businessId, {
        'event_type': values['event_type'] == 'tender' ? 'tender' : 'rfq',
        'title': values['title'],
        'requisition_id': row['id'],
      });
      _tabs.animateTo(3);
    });
  }

  Future<void> _returnLine(Map<String, dynamic> order, Map<String, dynamic> line) async {
    final values = await _form(t.procReturnToSupplier, [
      _Field('qty', t.procQuantity, number: true, required: true, initial: '${_asNum(line['accepted_qty']) - _asNum(line['invoiced_qty'])}'),
      _Field('warehouse_id', t.procIssueWarehouse, number: true),
    ]);
    if (values == null) return;
    await _run(() => _api.returnOrder(widget.businessId, order['id'] as int, {
          'lines': [
            {
              'order_line_id': line['id'],
              'qty': num.parse(values['qty']!),
              if ((values['warehouse_id'] ?? '').isNotEmpty) 'warehouse_id': int.parse(values['warehouse_id']!),
            }
          ],
        }));
  }

  Future<void> _prepay(Map<String, dynamic> order) async {
    final values = await _form(t.procLinkPrepayment, [
      _Field('document_id', t.procCorePaymentDocumentId, number: true, required: true),
      _Field('amount', t.amount, number: true, required: true),
    ]);
    if (values == null) return;
    await _run(() => _api.prepay(widget.businessId, order['id'] as int, {
          'document_id': int.parse(values['document_id']!),
          'amount': num.parse(values['amount']!),
        }));
  }

  Future<void> _resubmitBudget(Map<String, dynamic> movement) async {
    final values = await _form(t.procResubmit, [
      _Field('amount', t.amount, number: true, required: true, initial: '${movement['amount'] ?? ''}'),
      _Field('reason', t.procReason, required: true, initial: '${movement['reason'] ?? ''}'),
      _Field('approvers', t.procApproverUserIdsCommaSeparated),
    ]);
    if (values == null) return;
    final approvers = (values['approvers'] ?? '').split(',').map((item) => int.tryParse(item.trim())).whereType<int>().toList();
    await _run(() => _api.resubmitBudgetMovement(widget.businessId, movement['id'] as int, {
          'amount': num.parse(values['amount']!),
          'reason': values['reason'],
          'approver_user_ids': approvers,
        }));
  }

  Future<void> _increaseBudget(Map<String, dynamic> row) async {
    final values = await _form(t.procBudgetIncrease, [
      _Field('amount', t.amount, number: true, required: true),
      _Field('reason', t.procReason, required: true),
      _Field('approvers', t.procApproverUserIdsCommaSeparated),
    ]);
    if (values == null) return;
    final approvers = (values['approvers'] ?? '').split(',').map((item) => int.tryParse(item.trim())).whereType<int>().toList();
    try {
      final created = await _api.increaseBudget(widget.businessId, row['id'] as int, {
        'amount': num.parse(values['amount']!),
        'reason': values['reason'],
        'approver_user_ids': approvers,
      });
      if (!mounted) return;
      await showDialog<void>(
        context: context,
        builder: (context) => AlertDialog(
          title: Text(t.procRequestSaved),
          content: Text(t.procIfYouDoNotApproveItNowTheRequestStaysUnderAwaitingApproval),
          actions: [
            if (_can('approve'))
              FilledButton(
                onPressed: () async {
                  Navigator.pop(context);
                  await _run(() => _api.decide(widget.businessId, 'budget_movement', created['id'] as int, 'approve'));
                },
                child: Text(t.procApproveNow),
              ),
            TextButton(onPressed: () => Navigator.pop(context), child: Text(t.close)),
          ],
        ),
      );
      await _reload();
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(procurementErrorText(error))));
    }
  }

  Future<void> _transferBudget() async {
    final values = await _form(t.procBudgetTransfer, [
      _Field('from_budget_id', t.procSourceBudgetId, number: true, required: true),
      _Field('to_budget_id', t.procTargetBudgetId, number: true, required: true),
      _Field('amount', t.amount, number: true, required: true),
      _Field('reason', t.procReason, required: true),
      _Field('approvers', t.procApproverUserIdsCommaSeparated),
    ]);
    if (values == null) return;
    final approvers = (values['approvers'] ?? '').split(',').map((item) => int.tryParse(item.trim())).whereType<int>().toList();
    try {
      final created = await _api.transferBudget(widget.businessId, {
        'from_budget_id': int.parse(values['from_budget_id']!),
        'to_budget_id': int.parse(values['to_budget_id']!),
        'amount': num.parse(values['amount']!),
        'reason': values['reason'],
        'approver_user_ids': approvers,
      });
      if (!mounted) return;
      final movementId = created['transfer_out_id'] as int;
      final approve = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: Text(t.procTransferAwaitsApproval),
          content: Text(t.procChoosingLaterKeepsTheOutgoingTransferUnderAwaitingApproval),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context, false), child: Text(t.procLater)),
            if (_can('approve')) FilledButton(onPressed: () => Navigator.pop(context, true), child: Text(t.procApprove)),
          ],
        ),
      );
      if (approve == true) {
        await _run(() => _api.decide(widget.businessId, 'budget_movement', movementId, 'approve'));
      } else {
        await _reload();
      }
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(procurementErrorText(error))));
    }
  }

  Future<void> _releaseContract(Map<String, dynamic> row) async {
    final lines = _maps(row['lines']);
    if (lines.isEmpty) return;
    final values = await _form(t.procReleaseContract, [
      _Field('contract_line_id', t.procContractLineId, number: true, required: true, initial: '${lines.first['id']}'),
      _Field('qty', t.procQuantity, number: true, required: true, initial: '1'),
      _Field('currency_id', t.procCurrencyIdIfTheContractHasNone, number: true),
    ]);
    if (values == null) return;
    await _run(() => _api.releaseContract(widget.businessId, row['id'] as int, {
          if ((values['currency_id'] ?? '').isNotEmpty) 'currency_id': int.parse(values['currency_id']!),
          'lines': [
            {'contract_line_id': int.parse(values['contract_line_id']!), 'qty': num.parse(values['qty']!)}
          ],
        }));
  }

  Future<void> _guarantee(Map<String, dynamic> row) async {
    final values = await _form(t.procContractGuarantee, [
      _Field('amount', t.amount, number: true, required: true),
      _Field('kind', t.procKind, initial: 'performance'),
    ]);
    if (values == null) return;
    await _run(() => _api.addGuarantee(widget.businessId, {
          'contract_id': row['id'],
          'amount': num.parse(values['amount']!),
          'kind': values['kind'],
        }));
  }

  Future<void> _editSettings() async {
    final values = await _form(t.procProcurementSettings, [
      _Field('mode', t.procSmallStandardOrEnterprise, initial: '${_settings['mode'] ?? 'standard'}', required: true),
      _Field('qty_tolerance_pct', t.procQuantityTolerancePercent, number: true, initial: '${_settings['qty_tolerance_pct'] ?? 0}'),
      _Field('price_tolerance', t.procPriceTolerance, number: true, initial: '${_settings['price_tolerance'] ?? 0}'),
      _Field('budget_required', t.procN1IfABudgetIsRequired, initial: _settings['budget_required'] == true ? '1' : '0'),
      _Field('allow_direct_po', t.procN1IfADirectOrderIsAllowed, initial: _settings['allow_direct_po'] == true ? '1' : '0'),
      _Field('require_approved_supplier', t.procN1IfTheSupplierMustBeApproved, initial: _settings['require_approved_supplier'] == true ? '1' : '0'),
      _Field('default_approver_user_id', t.procDefaultApproverUserId, number: true, initial: '${_settings['default_approver_user_id'] ?? ''}'),
    ]);
    if (values == null) return;
    final mode = values['mode'];
    await _run(() => _api.updateSettings(widget.businessId, {
          if (mode == 'small' || mode == 'standard' || mode == 'enterprise') 'mode': mode,
          'qty_tolerance_pct': num.tryParse(values['qty_tolerance_pct'] ?? '') ?? 0,
          'price_tolerance': num.tryParse(values['price_tolerance'] ?? '') ?? 0,
          'budget_required': values['budget_required'] == '1',
          'allow_direct_po': values['allow_direct_po'] == '1',
          'require_approved_supplier': values['require_approved_supplier'] == '1',
          'default_approver_user_id': int.tryParse(values['default_approver_user_id'] ?? ''),
        }));
  }

  Future<void> _addCostCenter() async {
    final values = await _form(t.procCostCenter, [
      _Field('code', t.procCode, required: true),
      _Field('name', t.procName, required: true),
    ]);
    if (values == null) return;
    await _run(() => _api.createCostCenter(widget.businessId, {'code': values['code'], 'name': values['name']}));
  }

  Future<void> _addDelegation() async {
    final values = await _form(t.procDelegation, [
      _Field('user_id', t.procOriginalApproverUserId, number: true, required: true),
      _Field('delegate_user_id', t.procDelegateUserId, number: true, required: true),
    ]);
    if (values == null) return;
    await _run(() => _api.createDelegation(widget.businessId, {
          'user_id': int.parse(values['user_id']!),
          'delegate_user_id': int.parse(values['delegate_user_id']!),
        }));
  }

  Future<void> _supplierDocuments(Map<String, dynamic> row) async {
    try {
      final data = await _api.listSupplierDocuments(widget.businessId, row['id'] as int);
      if (!mounted) return;
      final items = _maps(data['items']);
      await showDialog<void>(
        context: context,
        builder: (context) => AlertDialog(
          title: Text(t.procSupplierDocuments),
          content: SizedBox(
            width: 420,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                if (items.isEmpty) Text(t.procNoDocumentsYet),
                for (final item in items)
                  ListTile(
                    title: Text('${item['title']}'),
                    subtitle: Text(t.procExpiresP0P1FileP2('${item['expires_on'] ?? '—'}', '${item['expires_on'] is String && (item['expires_on'] as String).compareTo(DateTime.now().toIso8601String().substring(0, 10)) < 0 ? ' — expired' : ''}', '${item['file_id'] ?? '—'}')),
                  ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context), child: Text(t.close)),
            if (_can('manage'))
              FilledButton(
                onPressed: () {
                  Navigator.pop(context);
                  _supplierDocument(row);
                },
                child: Text(t.procAddDocument),
              ),
          ],
        ),
      );
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(procurementErrorText(error))));
    }
  }

  Future<void> _supplierDocument(Map<String, dynamic> row) async {
    final values = await _form(t.procSupplierDocument, [
      _Field('title', t.procTitle, required: true),
      _Field('file_id', t.procFileId),
      _Field('expires_on', t.procExpiryDate),
    ]);
    if (values == null) return;
    await _run(() => _api.addSupplierDocument(widget.businessId, row['id'] as int, {
          'title': values['title'],
          if ((values['file_id'] ?? '').isNotEmpty) 'file_id': values['file_id'],
          if ((values['expires_on'] ?? '').isNotEmpty) 'expires_on': values['expires_on'],
        }));
  }

  Future<void> _score(Map<String, dynamic> row) async {
    final now = DateTime.now();
    final values = await _form(t.procPeriodScore, [
      _Field('period_key', t.procPeriodSuchAs202611, required: true, initial: '${now.year}-${now.month.toString().padLeft(2, '0')}'),
    ]);
    if (values == null) return;
    try {
      final scored = await _api.scoreSupplier(widget.businessId, row['person_id'] as int, periodKey: values['period_key']);
      if (!mounted) return;
      final metrics = scored['metrics'] is Map ? Map<String, dynamic>.from(scored['metrics'] as Map) : <String, dynamic>{};
      await showDialog<void>(
        context: context,
        builder: (context) => AlertDialog(
          title: Text(t.procScoreP0('${scored['period_key']}')),
          content: Text(t.procP0P1NQualityP2DeliveryP3PriceP4('${scored['grade']}', '${scored['total']}', '${metrics['quality'] ?? '—'}', '${metrics['delivery'] ?? '—'}', '${metrics['price'] ?? '—'}')),
          actions: [TextButton(onPressed: () => Navigator.pop(context), child: Text(t.close))],
        ),
      );
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(procurementErrorText(error))));
    }
  }

  Future<void> _internalBid() async {
    final event = _event;
    if (event == null) return;
    final invites = _maps(event['invites']);
    final lines = _maps(event['lines']);
    if (invites.isEmpty || lines.isEmpty) return;
    final values = await _form(t.procBid, [
      _Field('invite_id', t.procInviteId, number: true, required: true, initial: '${invites.first['id']}'),
      for (final line in lines)
        _Field('price_${line['id']}', t.procPriceP0P1('${line['description']}', '${line['qty']}'), number: true, required: true),
      _Field('freight', t.procFreight, number: true, initial: '0'),
      _Field('tax', t.tax, number: true, initial: '0'),
      _Field('discount', t.procDiscount, number: true, initial: '0'),
      _Field('warranty', t.warranty),
      _Field('delivery_days', t.procDeliveryDays, number: true, initial: '7'),
      _Field('payment_days', t.procPaymentDays, number: true, initial: '30'),
    ]);
    if (values == null) return;
    await _run(() async {
      await _api.submitBid(widget.businessId, int.parse(values['invite_id']!), {
        'delivery_days': int.tryParse(values['delivery_days'] ?? '') ?? 0,
        'payment_days': int.tryParse(values['payment_days'] ?? '') ?? 0,
        'freight': num.tryParse(values['freight'] ?? '') ?? 0,
        'tax': num.tryParse(values['tax'] ?? '') ?? 0,
        'discount': num.tryParse(values['discount'] ?? '') ?? 0,
        if ((values['warranty'] ?? '').isNotEmpty) 'warranty': values['warranty'],
        'lines': [
          for (final line in lines) {'sourcing_line_id': line['id'], 'unit_price': num.parse(values['price_${line['id']}']!)}
        ],
      });
      _event = await _api.getSourcing(widget.businessId, event['id'] as int);
    });
  }

  Future<void> _technicalScore() async {
    final event = _event;
    if (event == null) return;
    final values = await _form(t.procTechnicalScore, [
      _Field('invite_id', t.procInviteId, number: true, required: true),
      _Field('technical_score', t.procScoreFrom0To100, number: true, required: true),
    ]);
    if (values == null) return;
    await _run(() async {
      _event = await _api.technicalScores(widget.businessId, event['id'] as int, {
        'scores': [
          {'invite_id': int.parse(values['invite_id']!), 'technical_score': num.parse(values['technical_score']!)}
        ],
      });
    });
  }

  Future<void> _lookupSources() async {
    final values = await _form(t.procProductSources, [_Field('product_id', t.procProductId, number: true, required: true)]);
    if (values == null) return;
    try {
      final result = await _api.productSources(widget.businessId, int.parse(values['product_id']!));
      if (!mounted) return;
      final items = _maps(result['items']);
      await showDialog<void>(
        context: context,
        builder: (context) => AlertDialog(
          title: Text(t.procSuppliersAlreadyInThisBusiness),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (items.isEmpty) Text(t.procThereIsNoPreferredSourceOrPreviousOrderPrice),
              for (final item in items) ListTile(title: Text('${item['name'] ?? item['person_id']}'), subtitle: Text(t.procLastPriceP0('${item['last_price'] ?? '—'}'))),
            ],
          ),
          actions: [TextButton(onPressed: () => Navigator.pop(context), child: Text(t.close))],
        ),
      );
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(procurementErrorText(error))));
    }
  }

  Future<void> _createSourcing() async {
    final values = await _form(t.procSourcingEvent, [
      _Field('title', t.procTitle, required: true),
      _Field('event_type', t.procRfqOrTender, initial: 'rfq', required: true),
      _Field('description', t.procLineDescription, required: true),
      _Field('qty', t.procQuantity, number: true, required: true, initial: '1'),
      ..._catalogInputs(null),
    ]);
    if (values == null) return;
    final type = values['event_type'] == 'tender' ? 'tender' : 'rfq';
    await _run(() async {
      _event = await _api.createSourcing(widget.businessId, {
        'event_type': type,
        'title': values['title'],
        'lines': [
          {'description': values['description'], 'qty': num.parse(values['qty']!), ..._catalogFields(values)}
        ],
      });
    });
  }

  Future<void> _addSourcingLine() async {
    final event = _event;
    if (event == null) return;
    final values = await _form(t.procNewLine, [
      _Field('description', t.description, required: true),
      _Field('qty', t.procQuantity, number: true, required: true, initial: '1'),
      ..._catalogInputs(null),
    ]);
    if (values == null) return;
    await _run(() async {
      _event = await _api.addSourcingLines(widget.businessId, event['id'] as int, [
        {'description': values['description'], 'qty': num.parse(values['qty']!), ..._catalogFields(values)},
      ]);
    });
  }

  Future<void> _cancelSourcing() async {
    final event = _event;
    if (event == null) return;
    final values = await _form(t.procCancelEvent, [_Field('reason', t.procReason, required: true)]);
    if (values == null) return;
    await _run(() async {
      _event = await _api.cancelSourcing(widget.businessId, event['id'] as int, reason: values['reason']);
    });
  }

  Future<void> _invite() async {
    final event = _event;
    if (event == null) return;
    final values = await _form(t.procInvite, [_Field('ids', t.procPersonIdsCommaSeparated, required: true)]);
    if (values == null) return;
    final ids = values['ids']!.split(',').map((item) => int.tryParse(item.trim())).whereType<int>().toList();
    if (ids.isEmpty) return;
    await _run(() async {
      _event = await _api.invite(widget.businessId, event['id'] as int, ids);
    });
  }

  Future<void> _compare() async {
    final event = _event;
    if (event == null) return;
    try {
      final result = await _api.compare(widget.businessId, event['id'] as int);
      if (!mounted) return;
      final ranking = _maps(result['ranking']);
      final invites = _maps((result['matrix'] as Map?)?['invites']);
      final people = {for (final invite in invites) invite['id']: invite['person_id']};
      String label(String key) {
        switch (key) {
          case 'price':
            return t.procPrice;
          case 'delivery':
            return t.procDelivery;
          case 'payment':
            return t.procPayment;
          case 'quality':
            return t.procQuality;
          case 'risk':
            return t.procRisk;
          default:
            return key;
        }
      }
      Map<String, dynamic> asMap(dynamic raw) => raw is Map ? Map<String, dynamic>.from(raw) : {};
      final weights = ranking.isEmpty ? <String, dynamic>{} : asMap(ranking.first['weights']);
      await showDialog<void>(
        context: context,
        builder: (context) => AlertDialog(
          title: Text(t.procWeightedRanking),
          content: SizedBox(
            width: 440,
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (result['quality_period'] != null)
                    Text(t.procQualityUsesTheScoreForP0('${result['quality_period']}')),
                  if (weights.isNotEmpty)
                    Text('${t.procAppliedWeight}: ${weights.entries.map((item) => '${label(item.key)} ${item.value}').join(' · ')}'),
                  for (final row in ranking)
                    ListTile(
                      title: Text(t.procRankP0PersonP1('${row['rank']}', '${people[row['invite_id']] ?? row['invite_id']}')),
                      trailing: Text('${row['total']}'),
                      subtitle: Text(asMap(row['parts']).entries.map((item) => '${label(item.key)} ${item.value}').join(' · ')),
                    ),
                  if (ranking.isEmpty) Text(t.procThereIsNoBidToCompare),
                ],
              ),
            ),
          ),
          actions: [TextButton(onPressed: () => Navigator.pop(context), child: Text(t.close))],
        ),
      );
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(procurementErrorText(error))));
    }
  }

  Future<void> _minutes() async {
    final event = _event;
    if (event == null) return;
    final values = await _form(t.procMinutes, [_Field('minutes', t.procCommitteeNotes, required: true)]);
    if (values == null) return;
    await _run(() async {
      _event = await _api.minutes(widget.businessId, event['id'] as int, values['minutes']!);
    });
  }

  Future<void> _award(Map<String, dynamic> event, int inviteId) async {
    final values = await _form(t.procAward, [
      _Field('reason', t.procAwardReason, required: true),
      _Field('currency_id', t.procOrderCurrencyId, number: true, required: true),
    ]);
    if (values == null) return;
    await _run(() async {
      final result = await _api.award(widget.businessId, event['id'] as int, {
        'invite_id': inviteId,
        'reason': values['reason'],
        'currency_id': int.parse(values['currency_id']!),
      });
      _event = result['event'] is Map ? Map<String, dynamic>.from(result['event'] as Map) : _event;
    });
  }

  Future<void> _saveSupplier() async {
    final values = await _form(t.procSupplierProfile, [
      _Field('person_id', t.procPersonId, number: true, required: true),
      _Field('status', t.procProspectiveReviewApprovedSuspendedOrEnded, initial: 'approved', required: true),
      _Field('category', t.procCategory),
    ]);
    if (values == null) return;
    await _run(() => _api.saveSupplier(widget.businessId, {
          'person_id': int.parse(values['person_id']!),
          'status': values['status'],
          'category': values['category'],
        }));
  }

  Future<void> _createBudget() async {
    final values = await _form(t.procPurchaseBudget, [
      _Field('name', t.procName, required: true),
      _Field('amount', t.amount, number: true, required: true),
      _Field('period_key', t.procPeriodSuchAs202611, required: true),
      _Field('org_unit_name', t.procOrgUnit),
      _Field('project_id', t.procProjectId, number: true),
      _Field('cost_center_id', t.procCostCenterId, number: true),
    ]);
    if (values == null) return;
    await _run(() => _api.createBudget(widget.businessId, {
          'name': values['name'],
          'amount': num.parse(values['amount']!),
          'period_key': values['period_key'],
          if ((values['org_unit_name'] ?? '').isNotEmpty) 'org_unit_name': values['org_unit_name'],
          if ((values['project_id'] ?? '').isNotEmpty) 'project_id': int.parse(values['project_id']!),
          if ((values['cost_center_id'] ?? '').isNotEmpty) 'cost_center_id': int.parse(values['cost_center_id']!),
        }));
  }

  Future<void> _createContract() async {
    final values = await _form(t.procContract, [
      _Field('title', t.procTitle, required: true),
      _Field('person_id', t.procPersonId, number: true, required: true),
      _Field('qty', t.procQuantityCeiling, number: true, required: true, initial: '1'),
      _Field('unit_price', t.procUnitPrice, number: true, required: true),
      _Field('discount_percent', t.procLineDiscountPercent, number: true, initial: '0'),
      _Field('product_id', t.procProductIdForAStockedRelease, number: true),
      _Field('warehouse_id', t.procWarehouseId, number: true),
      _Field('ceiling_amount', t.procMoneyCeilingIfAny, number: true),
      _Field('end_date', t.procEndDateYYYYMMDD),
    ]);
    if (values == null) return;
    await _run(() => _api.createContract(widget.businessId, {
          'title': values['title'],
          'person_id': int.parse(values['person_id']!),
          if ((values['ceiling_amount'] ?? '').isNotEmpty) 'ceiling_amount': num.parse(values['ceiling_amount']!),
          if ((values['end_date'] ?? '').isNotEmpty) 'end_date': values['end_date'],
          'lines': [
            {
              'description': values['title'],
              'qty': num.parse(values['qty']!),
              'unit_price': num.parse(values['unit_price']!),
              'discount_percent': num.tryParse(values['discount_percent'] ?? '') ?? 0,
              if (_optionalId(values['product_id']) != null) 'product_id': _optionalId(values['product_id']),
              if (_optionalId(values['warehouse_id']) != null) 'warehouse_id': _optionalId(values['warehouse_id']),
            }
          ],
        }));
  }
}

class _Field {
  final String key;
  final String label;
  final bool required;
  final bool number;
  final String? initial;
  final String? help;

  _Field(this.key, this.label, {this.required = false, this.number = false, this.initial, this.help});
}
