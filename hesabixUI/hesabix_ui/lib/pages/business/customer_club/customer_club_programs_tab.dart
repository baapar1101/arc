import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

import '../../../core/auth_store.dart';
import '../../../models/person_model.dart';
import '../../../services/customer_club_service.dart';
import '../../../services/product_service.dart';
import '../../../utils/error_extractor.dart';
import '../../../utils/snackbar_helper.dart';
import '../../../widgets/invoice/person_combobox_widget.dart';

/// Reward catalogue, one-shot campaigns, and member communication preferences.
class CustomerClubProgramsTab extends StatefulWidget {
  final int businessId;
  final AuthStore authStore;

  const CustomerClubProgramsTab({super.key, required this.businessId, required this.authStore});

  @override
  State<CustomerClubProgramsTab> createState() => _CustomerClubProgramsTabState();
}

class _CustomerClubProgramsTabState extends State<CustomerClubProgramsTab> {
  final CustomerClubService _service = CustomerClubService();
  final TextEditingController _referrerCodeCtl = TextEditingController();
  String _ownReferralCode = '';
  List<Map<String, dynamic>> _rewards = [];
  List<Map<String, dynamic>> _campaigns = [];
  List<Map<String, dynamic>> _vouchers = [];
  Person? _person;
  bool _smsConsent = false;
  bool _emailConsent = false;
  bool _loading = true;
  bool _saving = false;
  bool _canManage = false;
  bool _canRedeem = false;

  AppLocalizations get t => appL10n();

  @override
  void initState() {
    super.initState();
    _canManage = widget.authStore.currentBusiness?.isOwner == true ||
        widget.authStore.hasBusinessPermission('customer_club', 'manage');
    _canRedeem = widget.authStore.currentBusiness?.isOwner == true ||
        widget.authStore.hasBusinessPermission('customer_club', 'redeem');
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final values = await Future.wait([
        _service.listRewards(businessId: widget.businessId),
        _service.listCampaigns(businessId: widget.businessId),
        _service.listVouchers(businessId: widget.businessId),
      ]);
      if (!mounted) return;
      setState(() {
        _rewards = values[0] as List<Map<String, dynamic>>;
        _campaigns = values[1] as List<Map<String, dynamic>>;
        _vouchers = values[2] as List<Map<String, dynamic>>;
      });
      final personId = _person?.id;
      if (personId != null) await _loadMember(personId);
    } catch (e) {
      if (mounted) SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _loadMember(int personId) async {
    try {
      final profile = await _service.getMemberProfile(businessId: widget.businessId, personId: personId);
      final vouchers = await _service.listVouchers(businessId: widget.businessId, personId: personId);
      if (!mounted) return;
      setState(() {
        _smsConsent = profile['sms_consent'] == true;
        _emailConsent = profile['email_consent'] == true;
        _ownReferralCode = (profile['referral_code'] ?? '').toString();
        _vouchers = vouchers;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _smsConsent = false;
        _emailConsent = false;
      });
    }
  }

  Future<void> _saveConsent() async {
    final person = _person;
    final personId = person?.id;
    if (personId == null || _saving) return;
    setState(() => _saving = true);
    try {
      final member = await _service.updateMemberConsent(
        businessId: widget.businessId,
        personId: personId,
        payload: {'sms_consent': _smsConsent, 'email_consent': _emailConsent, if (_referrerCodeCtl.text.trim().isNotEmpty) 'referral_code': _referrerCodeCtl.text.trim()},
      );
      if (!mounted) return;
      SnackBarHelper.showSuccess(context, message: t.clubCommunicationPreferencesSaved);
      final code = member['referral_code']?.toString();
      if (code?.isNotEmpty == true) _showInfo(t.clubReferralCode, code!);
    } catch (e) {
      if (mounted) SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _redeemSelectedReward() async {
    final person = _person;
    final personId = person?.id;
    if (personId == null || _rewards.isEmpty) return;
    final selected = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (context) => SimpleDialog(
        title: Text(t.clubChooseAReward),
        children: [
          for (final reward in _rewards.where((e) => e['active'] == true))
            SimpleDialogOption(
              onPressed: () => Navigator.pop(context, reward),
              child: Text('${reward['name']} · ${reward['points_cost']} ${t.clubPoints}'),
            ),
        ],
      ),
    );
    if (selected == null || !mounted) return;
    try {
      final voucher = await _service.redeemReward(
        businessId: widget.businessId,
        personId: personId,
        rewardId: int.parse('${selected['id']}'),
      );
      if (!mounted) return;
      await _load();
      _showInfo(t.clubRewardIssued, '${voucher['code']}');
    } catch (e) {
      if (mounted) SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    }
  }

  Future<void> _createReward() async {
    final name = TextEditingController();
    final description = TextEditingController();
    final cost = TextEditingController(text: '100');
    final value = TextEditingController(text: '10000');
    final days = TextEditingController(text: '30');
    List<Map<String, dynamic>> products = [];
    try {
      products = await ProductService().searchProducts(businessId: widget.businessId, limit: 100);
    } catch (_) {}
    String type = 'discount_amount';
    int? productId;
    final result = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (dialogContext) => StatefulBuilder(
        builder: (context, setDialogState) => AlertDialog(
          title: Text(t.clubNewReward),
          content: SingleChildScrollView(
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              TextField(controller: name, decoration: InputDecoration(labelText: t.clubRewardName)),
              TextField(controller: description, decoration: InputDecoration(labelText: t.description)),
              DropdownButtonFormField<String>(
                value: type,
                decoration: InputDecoration(labelText: t.clubRewardType),
                items: [
                  DropdownMenuItem(value: 'discount_amount', child: Text(t.clubFixedDiscount)),
                  DropdownMenuItem(value: 'discount_percent', child: Text(t.clubPercentageDiscount)),
                  DropdownMenuItem(value: 'wallet_credit', child: Text(t.clubGiftCredit)),
                  DropdownMenuItem(value: 'free_product', child: Text(t.clubFreeProduct)),
                ],
                onChanged: (v) => setDialogState(() {
                  type = v ?? type;
                  if (type == 'free_product' && productId == null && products.isNotEmpty) {
                    productId = int.tryParse('${products.first['id']}');
                  }
                }),
              ),
              if (type == 'free_product') DropdownButtonFormField<int>(
                value: productId,
                decoration: InputDecoration(labelText: t.clubEligibleProduct),
                items: products.map((product) => DropdownMenuItem<int>(
                  value: int.tryParse('${product['id']}'),
                  child: Text('${product['name'] ?? product['title'] ?? product['id']}'),
                )).where((item) => item.value != null).toList(),
                onChanged: (v) => setDialogState(() => productId = v),
              ),
              TextField(controller: cost, keyboardType: TextInputType.number, decoration: InputDecoration(labelText: t.clubPointsCost)),
              TextField(controller: value, keyboardType: TextInputType.number, decoration: InputDecoration(labelText: t.clubRewardValuePercent)),
              TextField(controller: days, keyboardType: TextInputType.number, decoration: InputDecoration(labelText: t.clubVoucherValidityDays)),
            ]),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(dialogContext), child: Text(t.cancel)),
            FilledButton(onPressed: () {
              if (type == 'free_product' && productId == null) {
                SnackBarHelper.showError(context, message: t.clubSelectAProductFirst);
                return;
              }
              Navigator.pop(dialogContext, {
              'name': name.text.trim(), 'description': description.text.trim(), 'reward_type': type,
              'points_cost': num.tryParse(cost.text) ?? 0, 'value': num.tryParse(value.text) ?? 0,
              if (type == 'free_product' && productId != null) 'product_id': productId,
              'valid_days': int.tryParse(days.text), 'active': true,
            });
            }, child: Text(t.save)),
          ],
        ),
      ),
    );
    name.dispose(); description.dispose(); cost.dispose(); value.dispose(); days.dispose();
    if (result == null) return;
    try {
      await _service.saveReward(businessId: widget.businessId, payload: result);
      await _load();
    } catch (e) {
      if (mounted) SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    }
  }

  Future<void> _createCampaign() async {
    final name = TextEditingController();
    final rfm = TextEditingController();
    final minBalance = TextEditingController();
    final minRecency = TextEditingController();
    final maxRecency = TextEditingController();
    final minPurchase = TextEditingController();
    final amount = TextEditingController(text: '50');
    final message = TextEditingController(text: t.clubHiNameYourLoyaltyRewardIsReadyVoucherCode('{name}', '{voucher_code}'));
    String rewardType = 'points';
    String trigger = 'manual';
    String channel = 'none';
    final result = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (dialogContext) => StatefulBuilder(
        builder: (context, setDialogState) => AlertDialog(
          title: Text(t.clubLoyaltyCampaign),
          content: SizedBox(
            width: 460,
            child: SingleChildScrollView(child: Column(mainAxisSize: MainAxisSize.min, children: [
              TextField(controller: name, decoration: InputDecoration(labelText: t.clubCampaignName)),
              DropdownButtonFormField<String>(
                value: trigger,
                decoration: InputDecoration(labelText: t.clubCampaignTrigger),
                items: [
                  DropdownMenuItem(value: 'manual', child: Text(t.clubManualRun)),
                  DropdownMenuItem(value: 'purchase', child: Text(t.clubQualifyingPurchase)),
                  DropdownMenuItem(value: 'inactivity', child: Text(t.clubAutomatedWinBack)),
                ],
                onChanged: (v) => setDialogState(() => trigger = v ?? trigger),
              ),
              TextField(controller: rfm, decoration: InputDecoration(labelText: t.clubRfmSegmentOptional)),
              TextField(controller: minBalance, keyboardType: TextInputType.number, decoration: InputDecoration(labelText: t.clubMinimumPointsBalance)),
              if (trigger == 'inactivity') TextField(controller: minRecency, keyboardType: TextInputType.number,
                decoration: InputDecoration(labelText: t.clubMinimumDaysSinceLastPurchase)),
              TextField(controller: maxRecency, keyboardType: TextInputType.number, decoration: InputDecoration(labelText: t.clubMaximumDaysSincePurchase)),
              if (trigger == 'purchase') TextField(controller: minPurchase, keyboardType: TextInputType.number,
                decoration: InputDecoration(labelText: t.clubMinimumPurchaseAmount)),
              DropdownButtonFormField<String>(
                value: rewardType,
                decoration: InputDecoration(labelText: t.clubCampaignReward),
                items: [
                  DropdownMenuItem(value: 'points', child: Text(t.clubPoints2)),
                  DropdownMenuItem(value: 'discount_amount', child: Text(t.clubFixedDiscountVoucher)),
                  DropdownMenuItem(value: 'discount_percent', child: Text(t.clubPercentageVoucher)),
                ],
                onChanged: (v) => setDialogState(() => rewardType = v ?? rewardType),
              ),
              TextField(controller: amount, keyboardType: TextInputType.number, decoration: InputDecoration(labelText: t.clubRewardAmount)),
              DropdownButtonFormField<String>(
                value: channel,
                decoration: InputDecoration(labelText: t.clubMessageChannel),
                items: [
                  DropdownMenuItem(value: 'none', child: Text(t.clubRewardOnly)),
                  DropdownMenuItem(value: 'sms', child: Text('SMS')),
                  DropdownMenuItem(value: 'email', child: Text(t.email)),
                ],
                onChanged: (v) => setDialogState(() => channel = v ?? channel),
              ),
              if (channel != 'none') ...[
                TextField(controller: message, maxLines: 3, decoration: InputDecoration(labelText: t.clubMessageTemplate)),
                Align(alignment: AlignmentDirectional.centerStart, child: Text(channel == 'sms'
                    ? t.clubMessagesAreSentOnlyToCustomersWithRecordedSMSConsent
                    : t.clubMessagesAreSentOnlyToCustomersWithEmailConsentAndASavedEmailAddress, style: Theme.of(context).textTheme.bodySmall)),
                Align(alignment: AlignmentDirectional.centerStart, child: Text(t.clubVariablesNamePointsVoucherCode('{name}', '{points}', '{voucher_code}'), style: Theme.of(context).textTheme.bodySmall)),
              ],
              const SizedBox(height: 8),
              OutlinedButton.icon(
                onPressed: () async {
                  try {
                    final filters = <String, dynamic>{
                      if (rfm.text.trim().isNotEmpty) 'rfm_segment': rfm.text.trim(),
                      if (minBalance.text.trim().isNotEmpty) 'min_balance_points': num.tryParse(minBalance.text),
                      if (maxRecency.text.trim().isNotEmpty) 'max_recency_days': int.tryParse(maxRecency.text),
                      if (minRecency.text.trim().isNotEmpty) 'min_recency_days': int.tryParse(minRecency.text),
                      if (channel == 'sms') 'sms_consent': true,
                      if (channel == 'email') 'email_consent': true,
                    }..removeWhere((key, value) => value == null);
                    final preview = await _service.previewSegment(businessId: widget.businessId, filters: filters);
                    if (dialogContext.mounted) showDialog<void>(context: dialogContext, builder: (ctx) => AlertDialog(
                      title: Text(t.clubAudiencePreview),
                      content: Text('${t.clubEligibleMembers}: ${preview['total'] ?? 0}'),
                      actions: [TextButton(onPressed: () => Navigator.pop(ctx), child: Text(t.close))],
                    ));
                  } catch (e) {
                    if (mounted) SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
                  }
                },
                icon: const Icon(Icons.groups_outlined), label: Text(t.clubPreviewAudience),
              ),
              OutlinedButton.icon(
                onPressed: () => _copyAudienceCsv(<String, dynamic>{
                  if (rfm.text.trim().isNotEmpty) 'rfm_segment': rfm.text.trim(),
                  if (minBalance.text.trim().isNotEmpty) 'min_balance_points': num.tryParse(minBalance.text),
                  if (maxRecency.text.trim().isNotEmpty) 'max_recency_days': int.tryParse(maxRecency.text),
                  if (minRecency.text.trim().isNotEmpty) 'min_recency_days': int.tryParse(minRecency.text),
                  if (channel == 'sms') 'sms_consent': true,
                  if (channel == 'email') 'email_consent': true,
                }..removeWhere((key, value) => value == null)),
                icon: const Icon(Icons.content_copy_outlined), label: Text(t.clubCopyCSVExport),
              ),
            ])),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(dialogContext), child: Text(t.cancel)),
            FilledButton(onPressed: () => Navigator.pop(dialogContext, {
              'name': name.text.trim(), 'trigger_type': trigger, 'min_purchase_amount': num.tryParse(minPurchase.text), 'segment': <String, dynamic>{
                if (rfm.text.trim().isNotEmpty) 'rfm_segment': rfm.text.trim(),
                if (minBalance.text.trim().isNotEmpty) 'min_balance_points': num.tryParse(minBalance.text),
                if (maxRecency.text.trim().isNotEmpty) 'max_recency_days': int.tryParse(maxRecency.text),
                if (minRecency.text.trim().isNotEmpty) 'min_recency_days': int.tryParse(minRecency.text),
                if (channel == 'sms') 'sms_consent': true,
                if (channel == 'email') 'email_consent': true,
              }..removeWhere((key, value) => value == null),
              'reward_type': rewardType, 'reward_value': num.tryParse(amount.text) ?? 0,
              'channel': channel, 'message_template': message.text.trim(), 'status': 'active',
              'starts_at': DateTime.now().toUtc().toIso8601String(),
            }), child: Text(t.clubSaveActive)),
          ],
        ),
      ),
    );
    name.dispose(); rfm.dispose(); minBalance.dispose(); minRecency.dispose(); maxRecency.dispose(); minPurchase.dispose(); amount.dispose(); message.dispose();
    if (result == null) return;
    try {
      await _service.saveCampaign(businessId: widget.businessId, payload: result);
      await _load();
    } catch (e) {
      if (mounted) SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    }
  }

  Future<void> _copyAudienceCsv(Map<String, dynamic> filters) async {
    try {
      final data = await _service.exportSegment(businessId: widget.businessId, filters: filters);
      final items = data['items'] is List ? (data['items'] as List).whereType<Map>().toList() : <Map>[];
      final rows = <String>['person_id,name,mobile,balance_points,segment,recency_days,frequency_count'];
      String csv(String value) => '"${value.replaceAll('"', '""')}"';
      for (final item in items) {
        rows.add([
          '${item['person_id'] ?? ''}', csv('${item['name'] ?? ''}'), csv('${item['mobile'] ?? ''}'),
          '${item['balance_points'] ?? 0}', csv('${item['segment'] ?? ''}'),
          '${item['recency_days'] ?? ''}', '${item['frequency_count'] ?? ''}',
        ].join(','));
      }
      await Clipboard.setData(ClipboardData(text: rows.join('\n')));
      if (!mounted) return;
      final suffix = data['truncated'] == true ? t.clubExportIsTruncated : '';
      SnackBarHelper.showSuccess(context, message: '${t.clubAudience}: ${data['total'] ?? items.length}$suffix');
    } catch (e) {
      if (mounted) SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    }
  }

  Future<void> _runCampaign(Map<String, dynamic> campaign) async {
    final approved = await showDialog<bool>(context: context, builder: (ctx) => AlertDialog(
      title: Text(t.clubRunCampaign),
      content: Text(t.clubRewardsWillBeIssuedToEligibleMembersSMSWillBeSentOnlyToMembersWhoConsented),
      actions: [TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(t.cancel)),
        FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text(t.clubRun))],
    ));
    if (approved != true) return;
    try {
      final result = await _service.runCampaign(businessId: widget.businessId, campaignId: int.parse('${campaign['id']}'));
      if (!mounted) return;
      await _load();
      _showInfo(t.clubRunResults,
          '${t.clubAudience}: ${result['audience_size']} · ${t.clubRewards}: ${result['rewards_issued']} · SMS: ${result['messages_sent']} · ${t.clubErrors}: ${result['errors']}');
    } catch (e) {
      if (mounted) SnackBarHelper.showError(context, message: ErrorExtractor.forContext(e, context));
    }
  }

  void _showInfo(String title, String body) {
    showDialog<void>(context: context, builder: (ctx) => AlertDialog(title: Text(title), content: SelectableText(body),
      actions: [TextButton(onPressed: () => Navigator.pop(ctx), child: Text(t.close))]));
  }

  @override
  void dispose() {
    _referrerCodeCtl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    if (_loading) return const Center(child: CircularProgressIndicator());
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(padding: const EdgeInsets.fromLTRB(12, 12, 12, 96), children: [
        Card(child: Padding(padding: const EdgeInsets.all(16), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [const Icon(Icons.card_giftcard_outlined), const SizedBox(width: 8), Expanded(child: Text(t.clubRewardCatalogue, style: theme.textTheme.titleMedium)),
            if (_canManage) IconButton(onPressed: _createReward, icon: const Icon(Icons.add_circle_outline))]),
          if (_rewards.isEmpty) Text(t.clubNoRewardsHaveBeenDefinedYet),
          for (final reward in _rewards) ListTile(dense: true, contentPadding: EdgeInsets.zero,
            leading: Icon(reward['active'] == true ? Icons.redeem_outlined : Icons.block_outlined),
            title: Text('${reward['name'] ?? ''}'),
            subtitle: Text('${reward['points_cost'] ?? 0} ${t.clubPoints} · ${reward['reward_type']} · ${reward['value'] ?? 0}'),
            trailing: Text(reward['active'] == true ? t.active : t.clubInactive)),
        ]))),
        Card(child: Padding(padding: const EdgeInsets.all(16), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [const Icon(Icons.campaign_outlined), const SizedBox(width: 8), Expanded(child: Text(t.clubCampaigns, style: theme.textTheme.titleMedium)),
            if (_canManage) IconButton(onPressed: _createCampaign, icon: const Icon(Icons.add_circle_outline))]),
          if (_campaigns.isEmpty) Text(t.clubNoCampaignsYet),
          for (final campaign in _campaigns) Card(color: theme.colorScheme.surfaceContainerLow, child: ListTile(
            title: Text('${campaign['name'] ?? ''}'),
            subtitle: Text('${campaign['status']} · ${campaign['reward_type']} ${campaign['reward_value']} · ${campaign['channel']}'),
            trailing: _canManage &&
                (campaign['status'] == 'active' || (campaign['status'] == 'completed' && {'sms', 'email'}.contains(campaign['channel'])))
                ? IconButton(tooltip: t.clubRun, onPressed: () => _runCampaign(campaign), icon: const Icon(Icons.play_arrow_rounded))
                : null,
          )),
        ]))),
        Card(child: Padding(padding: const EdgeInsets.all(16), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(t.clubCustomerClubProfile, style: theme.textTheme.titleMedium),
          const SizedBox(height: 12),
          PersonComboboxWidget(businessId: widget.businessId, selectedPerson: _person,
            label: t.clubCustomer, hintText: t.clubSelectCustomer,
            onChanged: (person) {
              _referrerCodeCtl.clear();
              setState(() => _person = person);
              final personId = person?.id;
              if (personId != null) _loadMember(personId);
            }),
          if (_person != null) ...[
            if (_ownReferralCode.isNotEmpty) SelectableText('${t.clubCustomerReferralCode}: $_ownReferralCode'),
            TextField(controller: _referrerCodeCtl,
              decoration: InputDecoration(labelText: t.clubReferrerCodeForThisCustomer, helperText: t.clubBothInviterAndReferredCustomerEarnPointsAfterTheFirstSale),
              readOnly: !_canManage),
            CheckboxListTile(contentPadding: EdgeInsets.zero, title: Text(t.clubSmsConsent), value: _smsConsent,
              onChanged: _canManage ? (v) => setState(() => _smsConsent = v ?? false) : null),
            CheckboxListTile(contentPadding: EdgeInsets.zero, title: Text(t.clubEmailConsent), value: _emailConsent,
              onChanged: _canManage ? (v) => setState(() => _emailConsent = v ?? false) : null),
            Wrap(spacing: 8, children: [
              if (_canManage) OutlinedButton.icon(onPressed: _saving ? null : _saveConsent, icon: const Icon(Icons.save_outlined), label: Text(t.clubSaveConsent)),
              if (_canRedeem) FilledButton.tonalIcon(onPressed: _rewards.isEmpty ? null : _redeemSelectedReward,
                icon: const Icon(Icons.redeem), label: Text(t.clubIssueReward)),
            ]),
          ],
        ]))),
        Card(child: Padding(padding: const EdgeInsets.all(16), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(t.clubRewardVouchers, style: theme.textTheme.titleMedium),
          if (_vouchers.isEmpty) Text(t.clubNoVouchersIssued),
          for (final voucher in _vouchers.take(50)) ListTile(dense: true, contentPadding: EdgeInsets.zero,
            leading: const Icon(Icons.confirmation_number_outlined), title: SelectableText('${voucher['code']}'),
            subtitle: Text('${voucher['status']} · ${voucher['reward_type']} · ${voucher['value']}')),
        ]))),
      ]),
    );
  }
}
