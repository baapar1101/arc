import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';

import '../../services/admin_operations_service.dart';
import 'admin_compact_scaffold.dart';
import 'ops/admin_ops_widgets.dart';

AdminOperationsService _ops() => AdminOperationsService(ApiClient());

bool _isSuperAdmin() => ApiClient.getAuthStore()?.isSuperAdmin == true;

class AdminWalletsPage extends StatefulWidget {
  const AdminWalletsPage({super.key});

  @override
  State<AdminWalletsPage> createState() => _AdminWalletsPageState();
}

class _AdminWalletsPageState extends State<AdminWalletsPage> {
  static const _pageSize = 40;

  bool _loading = true;
  bool _loadingMore = false;
  bool _ready = false;
  String? _error;
  String _query = '';
  String _balance = 'funded';
  String _status = 'all';
  String _sort = 'balance';
  int _total = 0;
  List<Map<String, dynamic>> _items = [];
  Map<String, dynamic> _summary = {};
  Map<String, dynamic> _currency = {};
  final _search = TextEditingController();
  Timer? _searchDebounce;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _searchDebounce?.cancel();
    _search.dispose();
    super.dispose();
  }

  Future<void> _load({bool append = false}) async {
    setState(() {
      if (append) {
        _loadingMore = true;
      } else {
        _loading = true;
        _error = null;
      }
    });
    try {
      final data = await _ops().wallets(
        limit: _pageSize,
        skip: append ? _items.length : 0,
        search: _query.trim(),
        status: _status,
        balance: _balance,
        sort: _sort,
      );
      final raw = adminOpsMapList(data['items']);
      if (!mounted) return;
      setState(() {
        _total = adminOpsInt(data['total']) ?? raw.length;
        _items = append ? [..._items, ...raw] : raw;
        _summary = adminOpsMap(data['summary']);
        _currency = adminOpsMap(data['currency']);
        _ready = true;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = ErrorExtractor.forContext(e, context));
    } finally {
      if (mounted) {
        setState(() {
          _loading = false;
          _loadingMore = false;
        });
      }
    }
  }

  void _onSearch(String value) {
    _searchDebounce?.cancel();
    _searchDebounce = Timer(const Duration(milliseconds: 350), () {
      _query = value;
      _load();
    });
  }

  void _setBalance(String value) {
    if (_balance == value) return;
    setState(() => _balance = value);
    _load();
  }

  void _setStatus(String value) {
    if (_status == value) return;
    setState(() => _status = value);
    _load();
  }

  void _setSort(String value) {
    if (_sort == value) return;
    setState(() => _sort = value);
    _load();
  }

  String _money(Object? value) {
    final formatted = adminOpsNumber(value, decimals: 0);
    final unit = adminOpsText(
      _currency['symbol'] ?? _currency['code'],
      fallback: '',
    );
    if (unit.isEmpty) return formatted;
    return '$formatted $unit';
  }

  String _statusLabel(String? status) {
    final t = appL10n();
    return switch ((status ?? '').toLowerCase()) {
      'active' => t.adminOpsWalletsActive,
      'suspended' => t.adminOpsWalletsSuspended,
      _ => adminOpsText(status),
    };
  }

  AdminOpsTone _walletTone(String? status) {
    return (status ?? '').toLowerCase() == 'suspended'
        ? AdminOpsTone.warning
        : adminOpsStatusTone(status);
  }

  String _txTypeLabel(String? type) {
    final t = appL10n();
    return switch ((type ?? '').toLowerCase()) {
      'top_up' => t.walletTypeTopUp,
      'customer_payment' => t.walletTypeCustomerPayment,
      'public_pay_link' => t.walletTypePublicPayLink,
      'public_invoice_share_pay' => t.walletTypePublicInvoiceSharePay,
      'payout_request' => t.walletTypePayoutRequest,
      'payout_settlement' => t.walletTypePayoutSettlement,
      'refund' => t.walletTypeRefund,
      'fee' => t.walletTypeFee,
      _ => adminOpsText(type),
    };
  }

  String _txStatusLabel(String? status) {
    final t = appL10n();
    return switch ((status ?? '').toLowerCase()) {
      'pending' => t.pending,
      'succeeded' => t.statusSucceeded,
      'failed' => t.statusFailed,
      'reversed' => t.adminOpsWalletsReversed,
      _ => adminOpsText(status),
    };
  }

  Future<void> _openWallet(Map<String, dynamic> wallet) async {
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (sheetContext) {
        return _WalletDetailSheet(
          wallet: wallet,
          money: _money,
          statusLabel: _statusLabel,
          walletTone: _walletTone,
          typeLabel: _txTypeLabel,
          txStatusLabel: _txStatusLabel,
          canRefund: _isSuperAdmin(),
          onRefund: (tx) async {
            Navigator.pop(sheetContext);
            await _refund(wallet, initialTx: tx);
          },
        );
      },
    );
  }

  Future<void> _refund(
    Map<String, dynamic> wallet, {
    Map<String, dynamic>? initialTx,
  }) async {
    final businessId = int.tryParse('${wallet['business_id']}') ?? 0;
    final name = adminOpsText(
      wallet['business_name'],
      fallback: '#$businessId',
    );
    final result = await showDialog<_RefundDraft>(
      context: context,
      builder: (dialogContext) => _RefundDialog(
        businessId: businessId,
        name: name,
        wallet: wallet,
        money: _money,
        typeLabel: _txTypeLabel,
        initialTx: initialTx,
      ),
    );
    if (result == null || !mounted) return;
    try {
      await _ops().refund(
        businessId: businessId,
        transactionId: result.transactionId,
        confirmation: result.confirmation,
        reason: result.reason,
        amount: result.amount,
      );
      if (!mounted) return;
      SnackBarHelper.showSuccess(
        context,
        message: appL10n().aAdminOperationsPagesRefundRecorded,
      );
      await _load();
    } catch (e) {
      if (!mounted) return;
      SnackBarHelper.showError(
        context,
        message: ErrorExtractor.forContext(e, context),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final fundedCount = adminOpsInt(_summary['funded_count']) ?? 0;
    final zeroCount = adminOpsInt(_summary['zero_count']) ?? 0;
    final walletCount = adminOpsInt(_summary['wallet_count']) ?? _total;
    final available = _summary['available_balance'];
    final pending = adminOpsDouble(_summary['pending_balance']) ?? 0;
    final hideZeros = _balance == 'funded' && zeroCount > 0;

    return AdminCompactScaffold(
      title: t.systemAdminWalletsTitle,
      subtitle: t.systemAdminWalletsDescription,
      actions: [
        IconButton(
          tooltip: t.adminOpsOpenPayouts,
          onPressed: () =>
              context.push('/user/profile/system-settings/wallet-payouts'),
          icon: const Icon(Icons.payments_outlined),
        ),
        IconButton(
          tooltip: t.adminOpsOpenWalletSettings,
          onPressed: () => context.push('/user/profile/system-settings/wallet'),
          icon: const Icon(Icons.tune),
        ),
        IconButton(
          tooltip: t.workflowRefresh,
          onPressed: () => _load(),
          icon: const Icon(Icons.refresh),
        ),
      ],
      body: AdminLoadBody(
        loading: _loading,
        error: _error,
        onRetry: () => _load(),
        keepContent: _ready,
        child: AdminOpsPageBody(
          onRefresh: () => _load(),
          children: [
            AdminOpsKpiGrid(
              children: [
                AdminOpsKpiCard(
                  icon: Icons.account_balance_wallet_outlined,
                  label: t.adminOpsWalletsFundedCount,
                  value: adminOpsNumber(fundedCount),
                  hint: t.adminOpsWalletsTotalHint('$walletCount'),
                  onTap: () => _setBalance('funded'),
                ),
                AdminOpsKpiCard(
                  icon: Icons.savings_outlined,
                  label: t.adminOpsAvailable,
                  value: _money(available),
                  tone: AdminOpsTone.success,
                ),
                AdminOpsKpiCard(
                  icon: Icons.lock_clock_outlined,
                  label: t.adminOpsPendingBalance,
                  value: _money(pending),
                  tone: pending > 0
                      ? AdminOpsTone.warning
                      : AdminOpsTone.neutral,
                ),
                AdminOpsKpiCard(
                  icon: Icons.money_off_outlined,
                  label: t.adminOpsWalletsZeroCount,
                  value: adminOpsNumber(zeroCount),
                  hint: t.adminOpsWalletsZeroHint,
                  onTap: () => _setBalance('zero'),
                ),
              ],
            ),
            if (hideZeros) ...[
              const SizedBox(height: 12),
              AdminOpsAlertBanner(
                icon: Icons.filter_alt_outlined,
                title: t.adminOpsWalletsZeroHidden('$zeroCount'),
                body: t.adminOpsWalletsZeroHiddenBody,
                tone: AdminOpsTone.info,
                actionLabel: t.adminOpsWalletsShowZero,
                onAction: () => _setBalance('all'),
              ),
            ],
            const SizedBox(height: 12),
            AdminOpsSearchField(
              controller: _search,
              hint: t.adminOpsWalletsSearchHint,
              onChanged: _onSearch,
            ),
            const SizedBox(height: 10),
            AdminOpsFilterChips(
              selected: _balance,
              onSelected: _setBalance,
              options: [
                (id: 'funded', label: t.adminOpsWalletsFunded),
                (id: 'zero', label: t.adminOpsWalletsZero),
                (id: 'all', label: t.adminOpsWalletsAllBalances),
              ],
            ),
            const SizedBox(height: 8),
            AdminOpsFilterChips(
              selected: _status,
              onSelected: _setStatus,
              options: [
                (id: 'all', label: t.adminOpsAll),
                (id: 'active', label: t.adminOpsWalletsActive),
                (id: 'suspended', label: t.adminOpsWalletsSuspended),
              ],
            ),
            const SizedBox(height: 8),
            AdminOpsFilterChips(
              selected: _sort,
              onSelected: _setSort,
              options: [
                (id: 'balance', label: t.adminOpsWalletsSortBalance),
                (id: 'newest', label: t.adminOpsWalletsSortNewest),
              ],
            ),
            AdminOpsSection(
              title: t.systemAdminWalletsTitle,
              subtitle: t.adminOpsShowingCount('${_items.length}', '$_total'),
              child: _items.isEmpty
                  ? AdminOpsEmptyState(
                      icon: Icons.account_balance_wallet_outlined,
                      title: t.adminOpsEmptyTitle,
                      body: _balance == 'funded'
                          ? t.adminOpsWalletsEmptyFunded
                          : t.adminOpsWalletsEmptyBody,
                    )
                  : Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        for (final item in _items)
                          AdminOpsRecordCard(
                            title: adminOpsText(
                              item['business_name'],
                              fallback: t.adminOpsBusinessId(
                                '${item['business_id'] ?? '—'}',
                              ),
                            ),
                            subtitle: t.adminOpsBusinessId(
                              '${item['business_id'] ?? '—'}',
                            ),
                            chips: [
                              AdminOpsStatusChip(
                                label: _statusLabel('${item['status']}'),
                                tone: _walletTone('${item['status']}'),
                              ),
                            ],
                            meta: [
                              AdminOpsMeta(
                                icon: Icons.savings_outlined,
                                text:
                                    '${t.adminOpsAvailable}: ${_money(item['available_balance'])}',
                              ),
                              AdminOpsMeta(
                                icon: Icons.lock_clock_outlined,
                                text:
                                    '${t.adminOpsPendingBalance}: ${_money(item['pending_balance'])}',
                              ),
                            ],
                            onTap: () => _openWallet(item),
                            trailing: _isSuperAdmin()
                                ? TextButton(
                                    onPressed: () => _refund(item),
                                    child: Text(t.walletTypeRefund),
                                  )
                                : null,
                          ),
                        if (_items.length < _total)
                          Padding(
                            padding: const EdgeInsets.only(top: 8),
                            child: OutlinedButton(
                              onPressed: _loadingMore
                                  ? null
                                  : () => _load(append: true),
                              child: Text(
                                _loadingMore
                                    ? t.adminOpsLoadingMore
                                    : t.adminOpsLoadMore,
                              ),
                            ),
                          ),
                      ],
                    ),
            ),
          ],
        ),
      ),
    );
  }
}

class _RefundDraft {
  const _RefundDraft({
    required this.transactionId,
    required this.confirmation,
    this.reason,
    this.amount,
  });

  final int transactionId;
  final String confirmation;
  final String? reason;
  final num? amount;
}

class _RefundDialog extends StatefulWidget {
  const _RefundDialog({
    required this.businessId,
    required this.name,
    required this.wallet,
    required this.money,
    required this.typeLabel,
    this.initialTx,
  });

  final int businessId;
  final String name;
  final Map<String, dynamic> wallet;
  final String Function(Object? value) money;
  final String Function(String? type) typeLabel;
  final Map<String, dynamic>? initialTx;

  @override
  State<_RefundDialog> createState() => _RefundDialogState();
}

class _RefundDialogState extends State<_RefundDialog> {
  final _amount = TextEditingController();
  final _reason = TextEditingController();
  final _confirm = TextEditingController();
  bool _loading = true;
  String? _error;
  String _phraseError = '';
  List<Map<String, dynamic>> _transactions = [];
  int? _selectedId;

  @override
  void initState() {
    super.initState();
    _selectedId = adminOpsInt(widget.initialTx?['id']);
    _load();
  }

  @override
  void dispose() {
    _amount.dispose();
    _reason.dispose();
    _confirm.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final data = await _ops().walletTransactions(
        businessId: widget.businessId,
        refundableOnly: true,
        limit: 50,
      );
      final items = adminOpsMapList(data['items']);
      if (!mounted) return;
      setState(() {
        _transactions = items;
        if (_selectedId == null && items.isNotEmpty) {
          _selectedId = adminOpsInt(items.first['id']);
        }
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = ErrorExtractor.forContext(e, context);
        _loading = false;
      });
    }
  }

  Map<String, dynamic>? get _selected {
    for (final item in _transactions) {
      if (adminOpsInt(item['id']) == _selectedId) return item;
    }
    return widget.initialTx;
  }

  void _submit() {
    final t = appL10n();
    final txId = _selectedId;
    if (txId == null || txId <= 0) {
      setState(() => _phraseError = t.adminOpsSelectTransaction);
      return;
    }
    final phrase = _confirm.text.trim();
    if (phrase != 'استرداد' && phrase != 'REFUND') {
      setState(
        () => _phraseError = t.aAdminOperationsPagesConfirmationMustBeOrRefund,
      );
      return;
    }
    num? amount;
    final rawAmount = _amount.text.trim();
    if (rawAmount.isNotEmpty) {
      amount = num.tryParse(rawAmount.replaceAll(',', ''));
      final maxAmount = adminOpsDouble(_selected?['amount']) ?? 0;
      if (amount == null || amount <= 0 || amount > maxAmount) {
        setState(() => _phraseError = t.adminOpsInvalidRefundAmount);
        return;
      }
    }
    Navigator.pop(
      context,
      _RefundDraft(
        transactionId: txId,
        confirmation: phrase,
        reason: _reason.text.trim(),
        amount: amount,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final selected = _selected;
    return AlertDialog(
      title: Text(t.adminOpsRefundTitle(widget.name)),
      content: SizedBox(
        width: 460,
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(t.adminOpsRefundHint),
              const SizedBox(height: 12),
              AdminOpsKeyValue(
                label: t.adminOpsAvailable,
                value: widget.money(widget.wallet['available_balance']),
              ),
              AdminOpsKeyValue(
                label: t.adminOpsPendingBalance,
                value: widget.money(widget.wallet['pending_balance']),
              ),
              const SizedBox(height: 12),
              if (_loading)
                const Padding(
                  padding: EdgeInsets.symmetric(vertical: 16),
                  child: Center(child: CircularProgressIndicator()),
                )
              else if (_error != null)
                Text(_error!)
              else if (_transactions.isEmpty)
                Text(t.adminOpsNoRefundableTx)
              else
                DropdownButtonFormField<int>(
                  isExpanded: true,
                  initialValue:
                      _transactions.any(
                        (item) => adminOpsInt(item['id']) == _selectedId,
                      )
                      ? _selectedId
                      : null,
                  decoration: InputDecoration(
                    labelText: t.adminOpsRefundPickTx,
                  ),
                  items: [
                    for (final item in _transactions)
                      DropdownMenuItem(
                        value: adminOpsInt(item['id']),
                        child: Text(
                          '${t.adminOpsTxId('${item['id']}')} · ${widget.typeLabel('${item['type']}')} · ${widget.money(item['amount'])}',
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                  ],
                  onChanged: (value) => setState(() => _selectedId = value),
                ),
              if (selected != null) ...[
                const SizedBox(height: 8),
                Text(
                  '${t.adminOpsRefundable}: ${widget.money(selected['amount'])}',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ],
              const SizedBox(height: 8),
              TextField(
                controller: _amount,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                decoration: InputDecoration(
                  labelText: t.adminOpsRefundAmount,
                  hintText: t.adminOpsRefundAmountHint,
                ),
              ),
              const SizedBox(height: 8),
              TextField(
                controller: _reason,
                decoration: InputDecoration(
                  labelText: t.reportsBasalamColumnReason,
                ),
              ),
              const SizedBox(height: 8),
              TextField(
                controller: _confirm,
                decoration: InputDecoration(
                  labelText: t.aAdminOperationsPagesTypeOrRefund,
                  errorText: _phraseError.isEmpty ? null : _phraseError,
                ),
              ),
            ],
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: Text(t.cancel),
        ),
        FilledButton(
          onPressed: _loading || _transactions.isEmpty ? null : _submit,
          child: Text(t.walletTypeRefund),
        ),
      ],
    );
  }
}

class _WalletDetailSheet extends StatefulWidget {
  const _WalletDetailSheet({
    required this.wallet,
    required this.money,
    required this.statusLabel,
    required this.walletTone,
    required this.typeLabel,
    required this.txStatusLabel,
    required this.canRefund,
    required this.onRefund,
  });

  final Map<String, dynamic> wallet;
  final String Function(Object? value) money;
  final String Function(String? status) statusLabel;
  final AdminOpsTone Function(String? status) walletTone;
  final String Function(String? type) typeLabel;
  final String Function(String? status) txStatusLabel;
  final bool canRefund;
  final Future<void> Function(Map<String, dynamic> tx) onRefund;

  @override
  State<_WalletDetailSheet> createState() => _WalletDetailSheetState();
}

class _WalletDetailSheetState extends State<_WalletDetailSheet> {
  bool _loading = true;
  bool _loadingMore = false;
  String? _error;
  int _total = 0;
  List<Map<String, dynamic>> _items = [];

  int get _businessId => int.tryParse('${widget.wallet['business_id']}') ?? 0;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load({bool append = false}) async {
    setState(() {
      if (append) {
        _loadingMore = true;
      } else {
        _loading = true;
        _error = null;
      }
    });
    try {
      final data = await _ops().walletTransactions(
        businessId: _businessId,
        skip: append ? _items.length : 0,
        limit: 30,
      );
      final raw = adminOpsMapList(data['items']);
      if (!mounted) return;
      setState(() {
        _total = adminOpsInt(data['total']) ?? raw.length;
        _items = append ? [..._items, ...raw] : raw;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = ErrorExtractor.forContext(e, context));
    } finally {
      if (mounted) {
        setState(() {
          _loading = false;
          _loadingMore = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final wallet = widget.wallet;
    final name = adminOpsText(
      wallet['business_name'],
      fallback: t.adminOpsBusinessId('${wallet['business_id'] ?? '—'}'),
    );
    final height = MediaQuery.sizeOf(context).height * 0.86;
    return SafeArea(
      child: SizedBox(
        height: height,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                name,
                style: Theme.of(
                  context,
                ).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w800),
              ),
              const SizedBox(height: 4),
              Text(t.adminOpsBusinessId('${wallet['business_id'] ?? '—'}')),
              const SizedBox(height: 10),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  AdminOpsStatusChip(
                    label: widget.statusLabel('${wallet['status']}'),
                    tone: widget.walletTone('${wallet['status']}'),
                  ),
                  AdminOpsMeta(
                    icon: Icons.savings_outlined,
                    text:
                        '${t.adminOpsAvailable}: ${widget.money(wallet['available_balance'])}',
                  ),
                  AdminOpsMeta(
                    icon: Icons.lock_clock_outlined,
                    text:
                        '${t.adminOpsPendingBalance}: ${widget.money(wallet['pending_balance'])}',
                  ),
                ],
              ),
              const SizedBox(height: 8),
              Text(
                '${t.adminOpsWalletUpdated}: ${adminOpsDateTime(wallet['updated_at'])}',
                style: Theme.of(context).textTheme.bodySmall,
              ),
              const SizedBox(height: 12),
              Text(
                t.adminOpsWalletTransactions,
                style: Theme.of(
                  context,
                ).textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w700),
              ),
              const SizedBox(height: 8),
              Expanded(
                child: _loading
                    ? const Center(child: CircularProgressIndicator())
                    : _error != null
                    ? Center(child: Text(_error!))
                    : _items.isEmpty
                    ? AdminOpsEmptyState(
                        icon: Icons.receipt_long_outlined,
                        title: t.adminOpsEmptyTitle,
                        body: t.adminOpsWalletNoTransactions,
                      )
                    : ListView(
                        children: [
                          for (final item in _items)
                            AdminOpsRecordCard(
                              title: widget.typeLabel('${item['type']}'),
                              subtitle: t.adminOpsTxId('${item['id']}'),
                              chips: [
                                AdminOpsStatusChip(
                                  label: widget.txStatusLabel(
                                    '${item['status']}',
                                  ),
                                  tone: adminOpsStatusTone('${item['status']}'),
                                ),
                                if (item['refundable'] == true)
                                  AdminOpsStatusChip(
                                    label: t.adminOpsRefundable,
                                    tone: AdminOpsTone.info,
                                  ),
                              ],
                              meta: [
                                AdminOpsMeta(
                                  icon: Icons.payments_outlined,
                                  text: widget.money(item['amount']),
                                ),
                                AdminOpsMeta(
                                  icon: Icons.schedule,
                                  text: adminOpsDateTime(item['created_at']),
                                ),
                              ],
                              trailing:
                                  widget.canRefund && item['refundable'] == true
                                  ? TextButton(
                                      onPressed: () => widget.onRefund(item),
                                      child: Text(t.walletTypeRefund),
                                    )
                                  : null,
                            ),
                          if (_items.length < _total)
                            OutlinedButton(
                              onPressed: _loadingMore
                                  ? null
                                  : () => _load(append: true),
                              child: Text(
                                _loadingMore
                                    ? t.adminOpsLoadingMore
                                    : t.adminOpsLoadMore,
                              ),
                            ),
                        ],
                      ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
