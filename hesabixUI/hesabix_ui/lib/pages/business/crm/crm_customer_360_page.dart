import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/core/auth_store.dart';
import 'package:hesabix_ui/models/person_model.dart';
import 'package:hesabix_ui/services/crm_service.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/widgets/crm/crm_next_action_banner.dart';
import 'package:hesabix_ui/widgets/crm/crm_section_card.dart';
import 'package:hesabix_ui/widgets/invoice/person_combobox_widget.dart';
import 'package:hesabix_ui/widgets/permission/permission_widgets.dart';
import 'package:hesabix_ui/services/telephony/telephony_session_controller.dart';
import 'package:intl/intl.dart';
import 'package:hesabix_ui/core/hesabix_back.dart';

/// نمای ۳۶۰ درجه مشتری: خلاصه، ارتباطات، معاملات، برچسب‌ها و تایم‌لاین
class CrmCustomer360Page extends StatefulWidget {
  final int businessId;
  final AuthStore authStore;
  final int? initialPersonId;

  const CrmCustomer360Page({
    super.key,
    required this.businessId,
    required this.authStore,
    this.initialPersonId,
  });

  @override
  State<CrmCustomer360Page> createState() => _CrmCustomer360PageState();
}

class _CrmCustomer360PageState extends State<CrmCustomer360Page> {
  final CrmService _crmService = CrmService(apiClient: ApiClient());
  Person? _selectedPerson;
  int? _personId;
  Map<String, dynamic>? _data;
  bool _loading = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _personId = widget.initialPersonId;
    if (_personId != null) {
      _selectedPerson = _minimalPerson(_personId!, null);
      _load();
    }
  }

  Person _minimalPerson(int id, String? name) {
    return Person(
      id: id,
      businessId: widget.businessId,
      aliasName: name?.trim().isNotEmpty == true ? name! : AppLocalizations.of(context).personTypeCustomer,
      personTypes: [PersonType.customer],
      createdAt: DateTime(2020, 1, 1),
      updatedAt: DateTime(2020, 1, 1),
    );
  }

  Future<void> _load() async {
    final pid = _personId;
    if (pid == null) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final data = await _crmService.getCustomer360(businessId: widget.businessId, personId: pid);
      if (!mounted) return;
      setState(() {
        _data = data;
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

  String _formatDate(dynamic iso, {bool withTime = false}) {
    final s = iso?.toString();
    if (s == null || s.isEmpty) return '';
    final dt = DateTime.tryParse(s);
    if (dt == null) return s;
    return DateFormat(withTime ? 'yyyy/MM/dd HH:mm' : 'yyyy/MM/dd').format(dt);
  }

  String _money(dynamic v) => NumberFormat('#,##0').format((v as num?) ?? 0);

  @override
  Widget build(BuildContext context) {
    if (!widget.authStore.canReadSection('crm')) {
      return AccessDeniedPage(message: AppLocalizations.of(context).crmWebChatAccessDenied);
    }

    return Scaffold(
      appBar: AppBar(
        title: Text(AppLocalizations.of(context).crmMenuCustomer360),
        leading: hesabixBackAppBarLeading(context, businessId: widget.businessId),
        actions: [
          if (_personId != null)
            IconButton(
              icon: const Icon(Icons.refresh),
              onPressed: _loading ? null : _load,
              tooltip: AppLocalizations.of(context).pluginMarketplaceRefresh,
            ),
        ],
      ),
      body: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
            child: PersonComboboxWidget(
              businessId: widget.businessId,
              label: AppLocalizations.of(context).personTypeCustomer,
              hintText: AppLocalizations.of(context).repairShopCustomerHint,
              isRequired: false,
              personTypes: [PersonType.customer.persianName],
              selectedPerson: _selectedPerson,
              onChanged: (p) {
                setState(() {
                  _selectedPerson = p;
                  _personId = p?.id;
                  _data = null;
                });
                if (p?.id != null) _load();
              },
            ),
          ),
          if (_personId != null && widget.authStore.hasBusinessPermission('crm', 'write'))
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
              child: SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: Row(
                  children: [
                    FilledButton.tonalIcon(
                      onPressed: () => context.go('/business/${widget.businessId}/crm/deals?openAdd=1'),
                      icon: const Icon(Icons.trending_up, size: 18),
                      label: Text(AppLocalizations.of(context).crm360NewOpportunity),
                    ),
                    const SizedBox(width: 8),
                    OutlinedButton.icon(
                      onPressed: () => context.go('/business/${widget.businessId}/crm/activities?openAdd=1'),
                      icon: const Icon(Icons.add_task, size: 18),
                      label: Text(AppLocalizations.of(context).personDlgLogActivity),
                    ),
                    const SizedBox(width: 8),
                    OutlinedButton.icon(
                      onPressed: () => context.go('/business/${widget.businessId}/crm/notes-calendar'),
                      icon: const Icon(Icons.calendar_month_outlined, size: 18),
                      label: Text(AppLocalizations.of(context).loanFacilityFieldNotes),
                    ),
                  ],
                ),
              ),
            ),
          Expanded(child: _buildBody()),
        ],
      ),
    );
  }

  Widget _buildBody() {
    if (_personId == null) {
      return Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.person_search, size: 64, color: Theme.of(context).colorScheme.outline),
            const SizedBox(height: 16),
            Text(AppLocalizations.of(context).crm360SelectACustomerToSeeThe),
          ],
        ),
      );
    }
    if (_loading) return const Center(child: CircularProgressIndicator());
    if (_error != null) {
      return Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
            const SizedBox(height: 16),
            TextButton.icon(onPressed: _load, icon: const Icon(Icons.refresh), label: Text(AppLocalizations.of(context).loanFacilityRetry)),
          ],
        ),
      );
    }
    final data = _data;
    if (data == null) return const SizedBox.shrink();

    final person = data['person'] is Map ? Map<String, dynamic>.from(data['person'] as Map) : <String, dynamic>{};
    final summary = data['summary'] is Map ? Map<String, dynamic>.from(data['summary'] as Map) : <String, dynamic>{};
    final financial = data['financial'] is Map ? Map<String, dynamic>.from(data['financial'] as Map) : <String, dynamic>{};
    final socialContacts = _list(data['social_contacts']);
    final openDeals = _list(data['open_deals']);
    final closedDeals = _list(data['closed_deals']);
    final tags = _list(data['tags']);
    final timeline = _list(data['timeline']);
    final tasksOpen = _list(data['tasks_open']);
    final recentCalls = _list(data['recent_calls']);

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          _buildPersonHeader(person, socialContacts),
          const SizedBox(height: 16),
          if (data['next_action'] is Map) ...[
            CrmNextActionBanner(
              action: Map<String, dynamic>.from(data['next_action'] as Map),
              businessId: widget.businessId,
            ),
            const SizedBox(height: 16),
          ],
          _buildFinancial(financial),
          const SizedBox(height: 16),
          _buildCommercial(financial),
          const SizedBox(height: 16),
          _buildSummary(summary),
          if (tags.isNotEmpty) ...[
            const SizedBox(height: 16),
            CrmSectionCard(
              title: AppLocalizations.of(context).pubShareTags,
              child: Wrap(
                spacing: 8,
                runSpacing: 8,
                children: tags.map((t) {
                  final m = Map<String, dynamic>.from(t as Map);
                  return _tagChip(m['name']?.toString() ?? '', m['color']?.toString());
                }).toList(),
              ),
            ),
          ],
          if (openDeals.isNotEmpty) ...[
            const SizedBox(height: 16),
            CrmSectionCard(
              title: AppLocalizations.of(context).crm360OpenOpportunities,
              child: Column(children: openDeals.map((d) => _dealTile(d, closed: false)).toList()),
            ),
          ],
          if (closedDeals.isNotEmpty) ...[
            const SizedBox(height: 16),
            CrmSectionCard(
              title: AppLocalizations.of(context).crm360ClosedOpportunities,
              child: Column(children: closedDeals.map((d) => _dealTile(d, closed: true)).toList()),
            ),
          ],
          if (tasksOpen.isNotEmpty) ...[
            const SizedBox(height: 16),
            CrmSectionCard(
              title: AppLocalizations.of(context).crm360OpenTasks,
              child: Column(
                children: tasksOpen.map((t) {
                  final m = Map<String, dynamic>.from(t as Map);
                  final taskId = (m['id'] as num?)?.toInt();
                  return ListTile(
                    dense: true,
                    contentPadding: EdgeInsets.zero,
                    leading: const Icon(Icons.check_box_outlined, size: 20),
                    title: Text(m['subject']?.toString() ?? AppLocalizations.of(context).oaNodeTask, overflow: TextOverflow.ellipsis),
                    subtitle: Text([
                      if (m['assigned_to_name'] != null) m['assigned_to_name'].toString(),
                      if (m['due_at'] != null) AppLocalizations.of(context).crm360DueP0('${_formatDate(m['due_at'], withTime: true)}'),
                    ].join(' · ')),
                    trailing: const Icon(Icons.chevron_left, size: 18),
                    onTap: taskId == null
                        ? null
                        : () => context.go('/business/${widget.businessId}/crm/activities?activityId=$taskId'),
                  );
                }).toList(),
              ),
            ),
          ],
          if (recentCalls.isNotEmpty) ...[
            const SizedBox(height: 16),
            CrmSectionCard(
              title: AppLocalizations.of(context).telephonyCallsTab,
              child: Column(
                children: recentCalls.map((raw) {
                  final m = Map<String, dynamic>.from(raw as Map);
                  final dir = m['direction']?.toString() ?? '';
                  return ListTile(
                    dense: true,
                    contentPadding: EdgeInsets.zero,
                    leading: Icon(
                      dir == 'inbound' ? Icons.call_received_rounded : Icons.call_made_rounded,
                      size: 20,
                    ),
                    title: Text(m['peer_number']?.toString() ?? '-', overflow: TextOverflow.ellipsis),
                    subtitle: Text([
                      dir,
                      m['status']?.toString() ?? '',
                      if (m['duration_sec'] != null) AppLocalizations.of(context).crm360P0Seconds('${m['duration_sec']}'),
                      _formatDate(m['started_at'], withTime: true),
                    ].where((e) => e.toString().trim().isNotEmpty).join(' · ')),
                  );
                }).toList(),
              ),
            ),
          ],
          const SizedBox(height: 16),
          CrmSectionCard(
            title: AppLocalizations.of(context).crm360Timeline,
            child: timeline.isEmpty
                ? Padding(padding: EdgeInsets.symmetric(vertical: 8), child: Text(AppLocalizations.of(context).crm360NoEventHasBeenRecorded))
                : Column(children: timeline.take(40).map((e) => _timelineTile(Map<String, dynamic>.from(e as Map))).toList()),
          ),
        ],
      ),
    );
  }

  List<dynamic> _list(dynamic v) => v is List ? v : <dynamic>[];

  Widget _buildPersonHeader(Map<String, dynamic> person, List<dynamic> contacts) {
    final name = [person['first_name'], person['last_name']].where((e) => e != null && e.toString().isNotEmpty).join(' ');
    final displayName = (person['alias_name']?.toString().isNotEmpty == true)
        ? person['alias_name'].toString()
        : (name.isNotEmpty ? name : (person['company_name']?.toString() ?? AppLocalizations.of(context).personTypeCustomer));
    final theme = Theme.of(context);
    final contactRows = <Widget>[];
    void addContact(IconData icon, String? value, {bool callEnabled = false}) {
      if (value != null && value.isNotEmpty) {
        contactRows.add(Padding(
          padding: const EdgeInsets.only(top: 6),
          child: Row(
            children: [
              Icon(icon, size: 16, color: theme.colorScheme.onSurfaceVariant),
              const SizedBox(width: 8),
              Expanded(child: Text(value, style: theme.textTheme.bodyMedium)),
              if (callEnabled)
                IconButton(
                  tooltip: AppLocalizations.of(context).authStepContact,
                  visualDensity: VisualDensity.compact,
                  icon: Icon(Icons.phone_forwarded_rounded, size: 18, color: theme.colorScheme.primary),
                  onPressed: () async {
                    final session = TelephonySessionStore.instance.controller;
                    session.bindBusiness(widget.businessId, pluginActive: true);
                    try {
                      await session.clickToCall(
                        destination: value,
                        personId: person['id'] is int ? person['id'] as int : int.tryParse('${person['id']}'),
                      );
                      if (mounted) {
                        ScaffoldMessenger.of(context).showSnackBar(
                          SnackBar(content: Text(AppLocalizations.of(context).telephonyPlacingCall)),
                        );
                      }
                    } catch (e) {
                      if (mounted) {
                        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
                      }
                    }
                  },
                ),
            ],
          ),
        ));
      }
    }

    addContact(Icons.phone, person['mobile']?.toString(), callEnabled: true);
    addContact(Icons.phone_outlined, person['phone']?.toString(), callEnabled: true);
    addContact(Icons.email_outlined, person['email']?.toString());
    addContact(Icons.location_on_outlined, [person['province'], person['city'], person['address']]
        .where((e) => e != null && e.toString().isNotEmpty)
        .join('، '));
    for (final c in contacts) {
      final m = Map<String, dynamic>.from(c as Map);
      addContact(Icons.link, '${m['custom_label'] ?? m['platform_key'] ?? ''}: ${m['value'] ?? ''}');
    }

    return CrmSectionCard(
      title: AppLocalizations.of(context).aiToolGetCustomerInfo,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              CircleAvatar(
                backgroundColor: theme.colorScheme.primaryContainer,
                child: Icon(Icons.person, color: theme.colorScheme.onPrimaryContainer),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(displayName, style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold)),
                    if (person['company_name'] != null && person['company_name'].toString().isNotEmpty)
                      Text(person['company_name'].toString(), style: theme.textTheme.bodySmall),
                  ],
                ),
              ),
            ],
          ),
          ...contactRows,
        ],
      ),
    );
  }

  Widget _buildFinancial(Map<String, dynamic> financial) {
    final status = financial['status']?.toString() ?? AppLocalizations.of(context).crm360NoTransaction;
    final exact = financial['open_invoices_exact'] != false;
    final openCount = financial['open_invoices_count'] ?? 0;
    final invoices = financial['open_invoices'] is List ? financial['open_invoices'] as List : const [];
    final cs = Theme.of(context).colorScheme;
    return CrmSectionCard(
      title: AppLocalizations.of(context).docDetailsFinancialStatus,
      subtitle: exact ? AppLocalizations.of(context).crm360BalanceFromTheLedger : AppLocalizations.of(context).crm360LedgerBalanceOpenInvoicesFromThe,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Wrap(
            spacing: 12,
            runSpacing: 12,
            children: [
              _moneyChip(AppLocalizations.of(context).installmentsTableRemaining, '${_money(financial['balance'])} · $status', cs),
              _moneyChip(AppLocalizations.of(context).debit, _money(financial['total_debit']), cs),
              _moneyChip(AppLocalizations.of(context).credit, _money(financial['total_credit']), cs),
              _moneyChip(AppLocalizations.of(context).crm360OpenInvoice, '$openCount', cs),
            ],
          ),
          if (invoices.isNotEmpty) ...[
            const SizedBox(height: 12),
            ...invoices.map((raw) {
              final row = raw is Map ? Map<String, dynamic>.from(raw) : <String, dynamic>{};
              return ListTile(
                contentPadding: EdgeInsets.zero,
                dense: true,
                title: Text(row['code']?.toString() ?? AppLocalizations.of(context).invoice),
                subtitle: Text(row['document_date']?.toString() ?? ''),
                trailing: Text(AppLocalizations.of(context).crm360P0Remaining('${_money(row['remaining'])}')),
              );
            }),
          ],
        ],
      ),
    );
  }

  Widget _moneyChip(String label, String value, ColorScheme cs) {
    return Container(
      constraints: const BoxConstraints(minWidth: 140),
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      decoration: BoxDecoration(
        color: cs.surfaceContainerLowest,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: cs.outlineVariant),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: Theme.of(context).textTheme.bodySmall),
          const SizedBox(height: 4),
          Text(value, style: Theme.of(context).textTheme.titleSmall),
        ],
      ),
    );
  }

  Widget _buildCommercial(Map<String, dynamic> financial) {
    final raw = financial['commercial'];
    if (raw is! Map) return const SizedBox.shrink();
    final commercial = Map<String, dynamic>.from(raw);
    if (commercial['error'] != null) {
      return CrmSectionCard(
        title: AppLocalizations.of(context).crm360SalesDepth,
        child: Text(AppLocalizations.of(context).crm360TheSalesSummaryCouldNotBe),
      );
    }
    final mixed = commercial['mixed_currency'] == true;
    final truncated = commercial['documents_truncated'] == true;
    final currencies = commercial['currencies'] is List ? commercial['currencies'] as List : const [];
    final repeats = commercial['repeat_products'] is List ? commercial['repeat_products'] as List : const [];
    final receipts = commercial['receipts'] is List ? commercial['receipts'] as List : const [];
    final openDocs = commercial['open_documents'] is List ? commercial['open_documents'] as List : const [];
    final margin = commercial['margin_amount'];
    final marginLabel = margin == null
        ? AppLocalizations.of(context).crm360NoRecordedCost
        : commercial['margin_complete'] == true
            ? _money(margin)
            : AppLocalizations.of(context).crm360P0Incomplete('${_money(margin)}');
    return CrmSectionCard(
      title: AppLocalizations.of(context).crm360SalesDepth,
      subtitle: truncated
          ? AppLocalizations.of(context).crm360FromTheLast300InvoicesDifferent
          : AppLocalizations.of(context).crm360SalesAndReturnsFromInvoicesThe,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (mixed)
            ...currencies.map((item) {
              final row = item is Map ? Map<String, dynamic>.from(item) : <String, dynamic>{};
              return Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Text(AppLocalizations.of(context).crm360P0SalesP1ReturnsP2Net('${row['currency_title'] ?? row['currency_code'] ?? AppLocalizations.of(context).crm360CurrencyP0('${row['currency_id']}')}', '${_money(row['sales_total'])}', '${_money(row['returns_total'])}', '${_money(row['net_sales'])}', '${row['margin_amount'] == null ? AppLocalizations.of(context).none : _money(row['margin_amount'])}')),
              );
            })
          else
            Wrap(
              spacing: 12,
              runSpacing: 12,
              children: [
                _moneyChip(AppLocalizations.of(context).crm360ConfirmedSales, _money(commercial['sales_total']), Theme.of(context).colorScheme),
                _moneyChip(AppLocalizations.of(context).procReturn, _money(commercial['returns_total']), Theme.of(context).colorScheme),
                _moneyChip(AppLocalizations.of(context).payrollNetAmount, _money(commercial['net_sales']), Theme.of(context).colorScheme),
                _moneyChip(AppLocalizations.of(context).crm360Margin, marginLabel, Theme.of(context).colorScheme),
              ],
            ),
          if (openDocs.isNotEmpty) ...[
            const SizedBox(height: 12),
            Text(AppLocalizations.of(context).crm360OpenDocuments, style: Theme.of(context).textTheme.titleSmall),
            ...openDocs.map((item) => _documentTile(item, openInvoice: true)),
          ],
          if (receipts.isNotEmpty) ...[
            const SizedBox(height: 8),
            Text(AppLocalizations.of(context).crm360LinkedReceipts, style: Theme.of(context).textTheme.titleSmall),
            ...receipts.map((item) => _documentTile(item, openInvoice: false)),
          ],
          if (repeats.isNotEmpty) ...[
            const SizedBox(height: 8),
            Text(AppLocalizations.of(context).crm360RepeatPurchase, style: Theme.of(context).textTheme.titleSmall),
            ...repeats.map((item) {
              final row = item is Map ? Map<String, dynamic>.from(item) : <String, dynamic>{};
              return ListTile(
                contentPadding: EdgeInsets.zero,
                dense: true,
                title: Text(row['product_name']?.toString() ?? AppLocalizations.of(context).procProductP0('${row['product_id']}')),
                subtitle: Text(AppLocalizations.of(context).crm360P0InvoicesLastP1('${row['invoice_count']}', '${row['last_document_date'] ?? ''}')),
              );
            }),
          ],
        ],
      ),
    );
  }

  Widget _documentTile(Object? item, {required bool openInvoice}) {
    final row = item is Map ? Map<String, dynamic>.from(item) : <String, dynamic>{};
    final id = (row['id'] as num?)?.toInt();
    final amount = openInvoice ? row['remaining'] : row['amount'];
    return ListTile(
      contentPadding: EdgeInsets.zero,
      dense: true,
      title: Text(row['code']?.toString() ?? (openInvoice ? AppLocalizations.of(context).invoice : AppLocalizations.of(context).repairShopReceived)),
      subtitle: Text(row['document_date']?.toString() ?? ''),
      trailing: Text(amount == null ? '' : _money(amount)),
      onTap: id == null
          ? null
          : () => context.push(
                openInvoice
                    ? '/business/${widget.businessId}/invoice/$id/edit'
                    : '/business/${widget.businessId}/receipts-payments?documentId=$id',
              ),
    );
  }

  Widget _buildSummary(Map<String, dynamic> summary) {
    final items = <(String, String, IconData)>[
      (AppLocalizations.of(context).crm360OpenOpportunities, '${summary['open_deals_count'] ?? 0}', Icons.trending_up),
      (AppLocalizations.of(context).crm360ClosedOpportunities2, '${summary['closed_deals_count'] ?? 0}', Icons.check_circle),
      (AppLocalizations.of(context).crm360OpenAmount, _money(summary['open_deals_amount']), Icons.account_balance_wallet_outlined),
      (AppLocalizations.of(context).crm360ClosedAmount, _money(summary['closed_deals_amount']), Icons.account_balance_wallet),
      (AppLocalizations.of(context).crm360OpenTasks, '${summary['open_tasks_count'] ?? 0}', Icons.task_alt),
      (AppLocalizations.of(context).crmMenuActivities, '${summary['activities_count'] ?? 0}', Icons.history),
    ];
    return LayoutBuilder(
      builder: (context, box) {
        const gap = 12.0;
        final nCols = box.maxWidth < 420 ? 2 : (box.maxWidth < 760 ? 3 : 6);
        final cardW = (box.maxWidth - gap * (nCols - 1)) / nCols;
        return Wrap(
          spacing: gap,
          runSpacing: gap,
          children: items
              .map((e) => SizedBox(
                    width: cardW,
                    child: Card(
                      elevation: 0,
                      color: Theme.of(context).colorScheme.surfaceContainerLowest,
                      child: Padding(
                        padding: const EdgeInsets.all(12),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Icon(e.$3, size: 22, color: Theme.of(context).colorScheme.primary),
                            const SizedBox(height: 8),
                            Text(e.$2, style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold), overflow: TextOverflow.ellipsis),
                            Text(e.$1, style: Theme.of(context).textTheme.bodySmall),
                          ],
                        ),
                      ),
                    ),
                  ))
              .toList(),
        );
      },
    );
  }

  Widget _dealTile(dynamic d, {required bool closed}) {
    final m = Map<String, dynamic>.from(d as Map);
    final id = (m['id'] as num?)?.toInt();
    return ListTile(
      dense: true,
      contentPadding: EdgeInsets.zero,
      leading: Icon(closed ? Icons.check_circle_outline : Icons.trending_up, size: 20),
      title: Text(m['title']?.toString() ?? '-', overflow: TextOverflow.ellipsis),
      subtitle: Text([
        if (m['stage_name'] != null) m['stage_name'].toString(),
        AppLocalizations.of(context).aSupportBillingStatsAdminP0Irr('${_money(m['amount'])}'),
      ].join(' · ')),
      trailing: const Icon(Icons.chevron_left, size: 18),
      onTap: id == null ? null : () => context.go('/business/${widget.businessId}/crm/deals/$id'),
    );
  }

  void _openTimeline(Map<String, dynamic> e) {
    final id = (e['ref_id'] as num?)?.toInt();
    if (id == null) return;
    final type = e['type']?.toString() ?? '';
    final businessId = widget.businessId;
    switch (type) {
      case 'deal':
        context.go('/business/$businessId/crm/deals/$id');
      case 'lead':
        context.go('/business/$businessId/crm/leads/$id');
      case 'activity':
      case 'task':
        context.go('/business/$businessId/crm/activities?activityId=$id');
      case 'note':
        context.go('/business/$businessId/crm/notes-calendar?noteId=$id');
      case 'document':
        final docType = e['document_type']?.toString() ?? '';
        if (docType.startsWith('invoice')) {
          context.go('/business/$businessId/invoice/$id/edit');
        }
      default:
        return;
    }
  }

  Widget _timelineTile(Map<String, dynamic> e) {
    final type = e['type']?.toString() ?? '';
    IconData icon;
    switch (type) {
      case 'deal':
        icon = Icons.trending_up;
        break;
      case 'lead':
        icon = Icons.contact_phone_outlined;
        break;
      case 'task':
        icon = Icons.check_box_outlined;
        break;
      case 'note':
        icon = Icons.sticky_note_2_outlined;
        break;
      case 'document':
        icon = Icons.receipt_long_outlined;
        break;
      case 'call':
        icon = Icons.call_outlined;
        break;
      default:
        icon = Icons.history;
    }
    final docType = e['document_type']?.toString() ?? '';
    final opens = switch (type) {
      'deal' || 'lead' || 'activity' || 'task' || 'note' => (e['ref_id'] as num?) != null,
      'document' => docType.startsWith('invoice') && (e['ref_id'] as num?) != null,
      _ => false,
    };
    final contextLabel = e['context']?.toString() ?? '';
    return ListTile(
      dense: true,
      contentPadding: EdgeInsets.zero,
      leading: Icon(icon, size: 20),
      title: Text(e['title']?.toString() ?? '-', overflow: TextOverflow.ellipsis),
      subtitle: Text(
        [
          if (contextLabel.isNotEmpty) contextLabel,
          _formatDate(e['date'], withTime: true),
        ].join(' · '),
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
      ),
      trailing: opens ? const Icon(Icons.chevron_left, size: 18) : null,
      onTap: opens ? () => _openTimeline(e) : null,
    );
  }

  Widget _tagChip(String name, String? colorHex) {
    Color? col;
    if (colorHex != null && colorHex.isNotEmpty) {
      try {
        col = Color(int.parse(colorHex.replaceFirst('#', '0xFF')));
      } catch (_) {}
    }
    return Chip(
      label: Text(name, style: const TextStyle(fontSize: 12)),
      visualDensity: VisualDensity.compact,
      backgroundColor: (col ?? Theme.of(context).colorScheme.primary).withValues(alpha: 0.15),
      side: BorderSide(color: (col ?? Theme.of(context).colorScheme.primary).withValues(alpha: 0.4)),
    );
  }
}
