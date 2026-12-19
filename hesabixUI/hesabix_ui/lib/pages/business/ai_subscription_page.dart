import 'dart:async';

import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/core/business_route_paths.dart';
import 'package:hesabix_ui/core/date_utils.dart';
import 'package:hesabix_ui/services/ai_service.dart';
import 'package:hesabix_ui/services/wallet_service.dart';
import 'package:hesabix_ui/models/ai_models.dart';
import 'package:hesabix_ui/core/auth_store.dart';
import 'package:hesabix_ui/utils/number_formatters.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';
import 'package:hesabix_ui/core/hesabix_back.dart';

class AISubscriptionPage extends StatefulWidget {
  final int? businessId;
  final AuthStore authStore;

  const AISubscriptionPage({
    super.key,
    this.businessId,
    required this.authStore,
  });

  @override
  State<AISubscriptionPage> createState() => _AISubscriptionPageState();
}

class _AISubscriptionPageState extends State<AISubscriptionPage> {
  late final AIService _aiService;
  late final WalletService _walletService;
  bool _loading = true;
  String? _loadError;
  UserAISubscription? _currentSubscription;
  List<AIPlan> _availablePlans = [];
  Map<String, dynamic> _usageStats = {};
  bool _isRefreshing = false;
  bool _actionInProgress = false;
  String _billingPeriod = 'monthly';
  String _walletCurrencyLabel = '';
  Timer? _refreshTimer;

  @override
  void initState() {
    super.initState();
    final api = ApiClient();
    _aiService = AIService(api);
    _walletService = WalletService(api);
    _load();
    _refreshTimer = Timer.periodic(const Duration(seconds: 20), (_) {
      if (!_actionInProgress) _load(silent: true);
    });
  }

  @override
  void dispose() {
    _refreshTimer?.cancel();
    super.dispose();
  }

  String _currencyLabelFromWallet(Map<String, dynamic> wallet) {
    final title = wallet['base_currency_title']?.toString().trim();
    final symbol = wallet['base_currency_symbol']?.toString().trim();
    final code = wallet['base_currency_code']?.toString().trim();
    if (title != null && title.isNotEmpty) return title;
    if (symbol != null && symbol.isNotEmpty) return symbol;
    if (code != null && code.isNotEmpty) return code;
    return '';
  }

  Future<void> _load({bool silent = false}) async {
    if (_isRefreshing) return;
    setState(() {
      if (!silent) _loading = true;
      _isRefreshing = true;
      _loadError = null;
    });
    UserAISubscription? subscription;
    List<AIPlan> plans = [];
    Map<String, dynamic> usageStats = {};
    String currencyLabel = _walletCurrencyLabel;
    String? loadError;

    try {
      subscription = await _aiService.getCurrentSubscription(
        businessId: widget.businessId,
      );
    } catch (e) {
      if (mounted) {
        loadError = ErrorExtractor.extractErrorMessage(
          e,
          appL10n(),
        );
      }
    }

    try {
      plans = await _aiService.listPublicAIPlans(
        businessId: widget.businessId,
      );
    } catch (e) {
      if (mounted) {
        loadError ??= ErrorExtractor.extractErrorMessage(
          e,
          appL10n(),
        );
      }
    }

    final businessId = widget.businessId;
    if (businessId != null) {
      try {
        final wallet = await _walletService.getOverview(businessId: businessId);
        currencyLabel = _currencyLabelFromWallet(wallet);
      } catch (_) {
        // برچسب قبلی حفظ می‌شود؛ مبلغ همان ارز پایه کیف پول است
      }
    }

    usageStats = await _loadUsageStatsSafe(
      periodStart: subscription?.periodStart,
    );

    if (!mounted) return;
    setState(() {
      _currentSubscription = subscription;
      _availablePlans = plans;
      _usageStats = usageStats;
      _walletCurrencyLabel = currencyLabel;
      _loading = false;
      _isRefreshing = false;
      _loadError = loadError;
    });
  }

  Future<Map<String, dynamic>> _loadUsageStatsSafe({
    DateTime? periodStart,
  }) async {
    try {
      return await _aiService.getSubscriptionUsageStats(
        businessId: widget.businessId,
        fromDate: periodStart,
      );
    } catch (_) {
      return {};
    }
  }

  bool _planRequiresPayment(AIPlan plan) {
    if (plan.planType == AIPlanType.free ||
        plan.planType == AIPlanType.payAsGo) {
      return false;
    }
    final pc = plan.pricingConfig;
    final sub = pc['platform_fee'] is Map
        ? pc['platform_fee']
        : pc['subscription'];
    if (sub is! Map) return false;
    final key = _billingPeriod == 'yearly' ? 'yearly_price' : 'monthly_price';
    final raw = sub[key];
    final n = raw is num ? raw.toDouble() : double.tryParse('$raw');
    return n != null && n > 0;
  }

  Future<bool> _confirmPlanAction(AIPlan plan, {required bool isUpgrade}) async {
    if (!_planRequiresPayment(plan)) return true;
    final periodLabel = _billingPeriod == 'yearly' ? appL10n().pluginMarketplacePlanYearly : appL10n().systemReportGranularityMonth;
    final action = isUpgrade ? appL10n().aiSubUpgradeTo : appL10n().activate;
    return await showDialog<bool>(
          context: context,
          builder: (context) => AlertDialog(
            title: Text('$action ${plan.name}'),
            content: Text(
              appL10n().aiSubThePeriodAmountP0WillBe('${periodLabel}'),
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(context, false),
                child: Text(appL10n().cancel),
              ),
              FilledButton(
                onPressed: () => Navigator.pop(context, true),
                child: Text(appL10n().pluginMarketplaceConfirmPay),
              ),
            ],
          ),
        ) ??
        false;
  }

  Future<void> _subscribeToPlan(AIPlan plan) async {
    if (_actionInProgress) return;
    if (!await _confirmPlanAction(plan, isUpgrade: false)) return;
    setState(() => _actionInProgress = true);
    try {
      final gateways = await _aiService.listAIGateways();
      final gatewayId = gateways.isEmpty ? null : (gateways.first['id'] as num?)?.toInt();
      final checkout = await _aiService.checkoutAIPlan(
        planId: plan.id!,
        period: _billingPeriod,
        gatewayId: gatewayId,
      );
      final paymentUrl = checkout['payment_url']?.toString() ?? '';
      if (paymentUrl.isNotEmpty) {
        final uri = Uri.tryParse(paymentUrl);
        if (uri != null) {
          await launchUrl(uri, mode: LaunchMode.externalApplication);
        }
      }
      if (mounted) {
        SnackBarHelper.show(
          context,
          message: checkout['status'] == 'active'
              ? appL10n().aiSubSubscriptionActivated
              : appL10n().pluginMarketplaceConfirmPay,
        );
        _load();
        if (plan.planType == AIPlanType.byok) {
          final go = await showDialog<bool>(
                context: context,
                builder: (context) => AlertDialog(
                  title: Text(appL10n().aiSubConfigureProvider),
                  content: Text(
                    appL10n().aiSubTheCustomProviderPlanIsActive,
                  ),
                  actions: [
                    TextButton(
                      onPressed: () => Navigator.pop(context, false),
                      child: Text(appL10n().verificationLater),
                    ),
                    FilledButton(
                      onPressed: () => Navigator.pop(context, true),
                      child: Text(appL10n().taxHealthGoSettings),
                    ),
                  ],
                ),
              ) ??
              false;
          if (go && mounted) {
            context.go(
              BusinessRoutePaths.uri(widget.businessId!, 0, 'settings/ai-provider'),
            );
          }
        }
      }
    } catch (e) {
      if (mounted) {
        final t = appL10n();
        SnackBarHelper.showError(
          context,
          message: ErrorExtractor.extractErrorMessage(e, t),
        );
      }
    } finally {
      if (mounted) setState(() => _actionInProgress = false);
    }
  }

  Future<void> _upgradeSubscription(AIPlan newPlan) async {
    if (_actionInProgress) return;
    if (!await _confirmPlanAction(newPlan, isUpgrade: true)) return;
    setState(() => _actionInProgress = true);
    try {
      await _aiService.upgradeSubscription(
        newPlanId: newPlan.id!,
        businessId: widget.businessId,
        period: _billingPeriod,
      );
      if (mounted) {
        SnackBarHelper.show(context, message: appL10n().aiSubSubscriptionUpgraded);
        _load();
      }
    } catch (e) {
      if (mounted) {
        final t = appL10n();
        SnackBarHelper.showError(
          context,
          message: ErrorExtractor.extractErrorMessage(e, t),
        );
      }
    } finally {
      if (mounted) setState(() => _actionInProgress = false);
    }
  }

  Future<void> _cancelSubscription() async {
    if (await showDialog<bool>(
          context: context,
          builder: (context) => AlertDialog(
            title: Text(appL10n().aiSubCancelSubscription),
            content: Text(appL10n().aiSubAreYouSureYouWantTo),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(context, false),
                child: Text(appL10n().cancel),
              ),
              FilledButton(
                onPressed: () => Navigator.pop(context, true),
                child: Text(appL10n().aiSubYesDeactivate),
              ),
            ],
          ),
        ) ??
        false) {
      try {
        await _aiService.cancelSubscription(businessId: widget.businessId);
        if (mounted) {
          SnackBarHelper.show(context, message: appL10n().aiSubSubscriptionCancelled);
          _load();
        }
      } catch (e) {
        if (mounted) {
          final t = appL10n();
          SnackBarHelper.showError(
            context,
            message: ErrorExtractor.extractErrorMessage(e, t),
          );
        }
      }
    }
  }

  bool get _onFreePlan {
    final subscription = _currentSubscription;
    if (subscription == null) return false;
    if (subscription.source == 'free') return true;
    return subscription.plan?.planType == AIPlanType.free;
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isJalali = ApiClient.getCalendarController()?.isJalali ?? false;

    if (_loading && _loadError == null) {
      return Scaffold(
        appBar: AppBar(title: Text(appL10n().aiSubAiSubscription)),
        body: const Center(child: CircularProgressIndicator()),
      );
    }

    if (_loadError != null &&
        _currentSubscription == null &&
        _availablePlans.isEmpty &&
        !_loading) {
      return Scaffold(
        appBar: AppBar(
          title: Text(appL10n().aiSubAiSubscription),
          leading: hesabixBackAppBarLeading(context, businessId: widget.businessId),
        ),
        body: Center(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Icon(Icons.error_outline, size: 48, color: theme.colorScheme.error),
                const SizedBox(height: 16),
                Text(
                  appL10n().aiSubTheInformationCouldNotBeLoaded,
                  style: theme.textTheme.titleMedium,
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 8),
                SelectableText(
                  _loadError!,
                  style: theme.textTheme.bodySmall?.copyWith(
                    color: theme.colorScheme.onSurfaceVariant,
                  ),
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 20),
                FilledButton.icon(
                  onPressed: _load,
                  icon: const Icon(Icons.refresh),
                  label: Text(appL10n().qsTryAgain),
                ),
              ],
            ),
          ),
        ),
      );
    }

    return Scaffold(
      appBar: AppBar(
        title: Text(appL10n().aiSubAiSubscription),
        leading: hesabixBackAppBarLeading(context, businessId: widget.businessId),
        actions: [
          if (widget.businessId != null)
            IconButton(
              icon: const Icon(Icons.bar_chart_outlined),
              tooltip: appL10n().aiUsageMenu,
              onPressed: () {
                final bid = widget.businessId!;
                try {
                  final prefix = BusinessRoutePaths.prefixFromRouterState(
                    GoRouter.of(context).state,
                  );
                  context.go('$prefix/ai/usage');
                } catch (_) {
                  context.go('/business/$bid/tab0/ai/usage');
                }
              },
            ),
          IconButton(
            icon: const Icon(Icons.refresh),
            onPressed: _load,
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: CustomScrollView(
          physics: const AlwaysScrollableScrollPhysics(),
          slivers: [
            SliverToBoxAdapter(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(20, 20, 20, 8),
                child: _SubscriptionHero(
                  subscription: _currentSubscription,
                  onCancel: _cancelSubscription,
                  businessId: widget.businessId,
                  isJalali: isJalali,
                ),
              ),
            ),
            if (_onFreePlan)
              SliverToBoxAdapter(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(20, 4, 20, 8),
                  child: _FreePlanUpgradeCard(),
                ),
              ),
            SliverToBoxAdapter(
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
                child: _UsageSummary(
                  subscription: _currentSubscription,
                  usageStats: _usageStats,
                  isJalali: isJalali,
                ),
              ),
            ),
            SliverToBoxAdapter(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(20, 8, 20, 8),
                child: _BillingPeriodSelector(
                  value: _billingPeriod,
                  onChanged: _actionInProgress
                      ? null
                      : (v) => setState(() => _billingPeriod = v),
                ),
              ),
            ),
            SliverPadding(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 24),
              sliver: SliverToBoxAdapter(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      appL10n().aiSubAvailablePlans,
                      style: theme.textTheme.headlineSmall?.copyWith(
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    const SizedBox(height: 12),
                    _PlanGrid(
                      plans: _availablePlans,
                      currentSubscription: _currentSubscription,
                      billingPeriod: _billingPeriod,
                      currencyLabel: _walletCurrencyLabel,
                      actionInProgress: _actionInProgress,
                      onSelect: _subscribeToPlan,
                      onUpgrade: _upgradeSubscription,
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _SubscriptionHero extends StatelessWidget {
  final UserAISubscription? subscription;
  final VoidCallback onCancel;
  final int? businessId;
  final bool isJalali;

  const _SubscriptionHero({
    required this.subscription,
    required this.onCancel,
    this.businessId,
    required this.isJalali,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    if (subscription == null) {
      return Container(
        padding: const EdgeInsets.all(24),
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(20),
          gradient: LinearGradient(
            colors: [
              theme.colorScheme.primary.withValues(alpha: 0.15),
              theme.colorScheme.primary.withValues(alpha: 0.05),
            ],
            begin: AlignmentDirectional.topStart,
            end: AlignmentDirectional.bottomEnd,
          ),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(Icons.bolt_outlined, size: 32, color: theme.colorScheme.primary),
            const SizedBox(height: 12),
            Text(
              appL10n().aiSubYouDoNotHaveAnActive,
              style: theme.textTheme.titleLarge?.copyWith(
                fontWeight: FontWeight.bold,
              ),
            ),
            const SizedBox(height: 8),
            Text(
              appL10n().aiSubActivateOneOfThePlansBelow,
              style: theme.textTheme.bodyMedium,
            ),
          ],
        ),
      );
    }

    final plan = subscription!.plan;
    final planName = plan?.name ?? appL10n().aiSubActivePlan;
    final planType = plan?.planType ?? AIPlanType.free;

    return Container(
      padding: const EdgeInsets.all(24),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(20),
        gradient: LinearGradient(
          colors: [
            theme.colorScheme.primary,
            theme.colorScheme.primaryContainer,
          ],
          begin: AlignmentDirectional.topStart,
          end: AlignmentDirectional.bottomEnd,
        ),
        boxShadow: [
          BoxShadow(
            color: theme.colorScheme.primary.withValues(alpha: 0.2),
            blurRadius: 18,
            offset: const Offset(0, 10),
          )
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(Icons.verified, color: theme.colorScheme.onPrimary, size: 32),
              const SizedBox(width: 12),
              Text(
                appL10n().aSupportBillingStatsAdminActiveSubscriptions,
                style: theme.textTheme.titleLarge?.copyWith(
                  color: theme.colorScheme.onPrimary,
                  fontWeight: FontWeight.bold,
                ),
              ),
              const Spacer(),
              if (subscription!.source != 'free' && planType != AIPlanType.free)
                OutlinedButton.icon(
                  style: OutlinedButton.styleFrom(
                    foregroundColor: theme.colorScheme.onPrimary,
                    side: BorderSide(color: theme.colorScheme.onPrimary.withValues(alpha: 0.6)),
                  ),
                  onPressed: onCancel,
                  icon: const Icon(Icons.power_settings_new, size: 18),
                  label: Text(appL10n().productVariantDeactivate),
                )
            ],
          ),
          const SizedBox(height: 18),
          Text(
            planName,
            style: theme.textTheme.headlineSmall?.copyWith(
              color: theme.colorScheme.onPrimary,
              fontWeight: FontWeight.bold,
            ),
          ),
          const SizedBox(height: 4),
          Text(
            _planBadge(context, planType),
            style: theme.textTheme.titleMedium?.copyWith(
              color: theme.colorScheme.onPrimary.withValues(alpha: 0.8),
            ),
          ),
          if (planType == AIPlanType.byok && businessId != null) ...[
            const SizedBox(height: 12),
            OutlinedButton.icon(
              style: OutlinedButton.styleFrom(
                foregroundColor: theme.colorScheme.onPrimary,
                side: BorderSide(color: theme.colorScheme.onPrimary.withValues(alpha: 0.6)),
              ),
              onPressed: () {
                context.go(
                  BusinessRoutePaths.uri(businessId!, 0, 'settings/ai-provider'),
                );
              },
              icon: const Icon(Icons.settings_suggest_outlined, size: 18),
              label: Text(appL10n().aiSubConfigureCustomProvider),
            ),
          ],
          if (subscription!.periodEnd != null) ...[
            const SizedBox(height: 12),
            Text(
              appL10n().aiSubExpiresP0('${HesabixDateUtils.formatForDisplay(subscription!.periodEnd!.toLocal(), isJalali)}'),
              style: theme.textTheme.bodyMedium?.copyWith(
                color: theme.colorScheme.onPrimary.withValues(alpha: 0.9),
              ),
            ),
          ],
        ],
      ),
    );
  }

  String _planBadge(BuildContext context, AIPlanType type) {
    switch (type) {
      case AIPlanType.free:
        return appL10n().aiSubFreePlan;
      case AIPlanType.subscription:
        return appL10n().aiSubSharedPlan;
      case AIPlanType.payAsGo:
        return appL10n().aAiPlansAdminPagePayAsYouGo;
      case AIPlanType.hybrid:
        return appL10n().aiSubHybridPlan;
      case AIPlanType.byok:
        return appL10n().aAiPlansAdminPageBringYourOwnKey;
    }
  }
}

class _FreePlanUpgradeCard extends StatelessWidget {
  const _FreePlanUpgradeCard();

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Card(
      elevation: 0,
      color: theme.colorScheme.primaryContainer.withValues(alpha: 0.45),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              appL10n().aiSubUpgradeForHigherUsage,
              style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 8),
            Text(
              appL10n().aiSubUpgradeForHigherUsageBody,
              style: theme.textTheme.bodyMedium,
            ),
          ],
        ),
      ),
    );
  }
}

class _UsageSummary extends StatelessWidget {
  final UserAISubscription? subscription;
  final Map<String, dynamic> usageStats;
  final bool isJalali;

  const _UsageSummary({
    required this.subscription,
    required this.usageStats,
    required this.isJalali,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);

    if (subscription == null) {
      return const SizedBox.shrink();
    }

    final credits = subscription!.credits;
    final windows = credits?['windows'] is Map
        ? Map<String, dynamic>.from(credits!['windows'] as Map)
        : const <String, dynamic>{};
    final monthly = windows['monthly'] is Map
        ? Map<String, dynamic>.from(windows['monthly'] as Map)
        : const <String, dynamic>{};
    final hasCap = monthly['capped'] == true;
    final tokensLimit = (monthly['limit'] as num?)?.toInt();
    final tokensUsed = (monthly['used'] as num?)?.toInt() ?? 0;
    final remaining = (monthly['remaining'] as num?)?.toInt();
    final usageRatio = hasCap && (tokensLimit ?? 0) > 0
        ? (tokensUsed / (tokensLimit!)).clamp(0.0, 1.0)
        : 0.0;

    final int logTokens = (usageStats['total_tokens'] as num?)?.toInt() ?? 0;
    final int logRequests = (usageStats['total_requests'] as num?)?.toInt() ?? 0;
    final bool hasAnyLog = logTokens > 0 || logRequests > 0;

    return Card(
      elevation: 0,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Text(
                  appL10n().aiSubUsageStatus,
                  style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold),
                ),
                const Spacer(),
                if (subscription!.periodEnd != null)
                  Chip(
                    avatar: Icon(Icons.hourglass_bottom,
                        size: 16, color: theme.colorScheme.primary),
                    label: Text(
                      appL10n().aiSubUntilP0('${HesabixDateUtils.formatForDisplay(
                        subscription!.periodEnd!.toLocal(),
                        isJalali,
                      )}'),
                    ),
                  )
              ],
            ),
            const SizedBox(height: 16),
            Row(
              children: [
                Expanded(
                  child: _InfoCard(
                    label: appL10n().aiSubUsedQuota,
                    value: formatWithThousands(tokensUsed),
                    icon: Icons.data_usage,
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: _InfoCard(
                    label: !hasCap ? appL10n().distributionStopsRemaining : appL10n().aiSubRemainingQuota,
                    value: !hasCap
                        ? '∞'
                        : formatWithThousands(remaining ?? 0),
                    icon: Icons.savings_outlined,
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: _InfoCard(
                    label: appL10n().aiSubTokenCapPeriod,
                    value: !hasCap
                        ? appL10n().unlimited
                        : formatWithThousands(tokensLimit!),
                    icon: Icons.speed,
                  ),
                ),
              ],
            ),
            if (hasAnyLog) ...[
              const SizedBox(height: 16),
              Text(
                appL10n().aiSubLoggedCurrentPeriod,
                style: theme.textTheme.labelLarge?.copyWith(
                  color: theme.colorScheme.onSurfaceVariant,
                  fontWeight: FontWeight.w600,
                ),
              ),
              const SizedBox(height: 8),
              Wrap(
                spacing: 12,
                runSpacing: 8,
                children: [
                  if (logTokens > 0)
                    Chip(
                      avatar: Icon(Icons.notes, size: 16, color: theme.colorScheme.secondary),
                      label: Text(appL10n().aiSubTotalLoggedTokensP0('${formatWithThousands(logTokens)}')),
                    ),
                  if (logRequests > 0)
                    Chip(
                      avatar: Icon(Icons.request_quote, size: 16, color: theme.colorScheme.secondary),
                      label: Text(appL10n().aiSubRequestCountP0('${formatWithThousands(logRequests)}')),
                    ),
                ],
              ),
            ],
            if (hasCap) ...[
              const SizedBox(height: 16),
              LinearProgressIndicator(
                value: usageRatio,
                borderRadius: BorderRadius.circular(8),
                minHeight: 8,
              ),
              const SizedBox(height: 6),
              Text(
                appL10n().aiSubP0OfTheQuotaHasBeen('${(usageRatio * 100).toStringAsFixed(1)}'),
                style: theme.textTheme.bodySmall,
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _BillingPeriodSelector extends StatelessWidget {
  final String value;
  final ValueChanged<String>? onChanged;

  const _BillingPeriodSelector({
    required this.value,
    required this.onChanged,
  });

  @override
  Widget build(BuildContext context) {
    return SegmentedButton<String>(
      segments: [
        ButtonSegment(value: 'monthly', label: Text(appL10n().systemReportGranularityMonth)),
        ButtonSegment(value: 'yearly', label: Text(appL10n().pluginMarketplacePlanYearly)),
      ],
      selected: {value},
      onSelectionChanged: onChanged == null
          ? null
          : (selection) => onChanged!(selection.first),
    );
  }
}

class _PlanGrid extends StatelessWidget {
  final List<AIPlan> plans;
  final UserAISubscription? currentSubscription;
  final String billingPeriod;
  final String currencyLabel;
  final bool actionInProgress;
  final void Function(AIPlan plan) onSelect;
  final void Function(AIPlan plan) onUpgrade;

  const _PlanGrid({
    required this.plans,
    required this.currentSubscription,
    required this.billingPeriod,
    required this.currencyLabel,
    required this.actionInProgress,
    required this.onSelect,
    required this.onUpgrade,
  });

  @override
  Widget build(BuildContext context) {
    if (plans.isEmpty) {
      return Text(appL10n().aiSubThereIsNoPlanToShow);
    }

    return LayoutBuilder(
      builder: (context, constraints) {
        final double maxWidth = constraints.maxWidth;
        final int crossAxisCount = maxWidth > 1000
            ? 3
            : maxWidth > 700
                ? 2
                : 1;

        return Wrap(
          spacing: 16,
          runSpacing: 16,
          children: plans.map((plan) {
            final bool isCurrentPlan = currentSubscription?.planId == plan.id;
            final bool canUpgrade = currentSubscription != null &&
                !isCurrentPlan &&
                plan.planType != AIPlanType.free;

            return SizedBox(
              width: maxWidth / crossAxisCount - (crossAxisCount > 1 ? 16 : 0),
              child: _PlanCard(
                plan: plan,
                isCurrent: isCurrentPlan,
                canUpgrade: canUpgrade,
                billingPeriod: billingPeriod,
                currencyLabel: currencyLabel,
                actionInProgress: actionInProgress,
                onSelect: () => onSelect(plan),
                onUpgrade: () => onUpgrade(plan),
              ),
            );
          }).toList(),
        );
      },
    );
  }
}

class _PlanCard extends StatelessWidget {
  final AIPlan plan;
  final bool isCurrent;
  final bool canUpgrade;
  final String billingPeriod;
  final String currencyLabel;
  final bool actionInProgress;
  final VoidCallback onSelect;
  final VoidCallback onUpgrade;

  const _PlanCard({
    required this.plan,
    required this.isCurrent,
    required this.canUpgrade,
    required this.billingPeriod,
    required this.currencyLabel,
    required this.actionInProgress,
    required this.onSelect,
    required this.onUpgrade,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final priceText = _planPriceText(context, plan, billingPeriod, currencyLabel);
    return Card(
      elevation: isCurrent ? 6 : 1,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18)),
      child: Padding(
        padding: const EdgeInsets.all(20),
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
                        plan.name,
                        style: theme.textTheme.titleLarge?.copyWith(
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        _planTypeLabel(context, plan.planType),
                        style: theme.textTheme.bodyMedium?.copyWith(
                          color: theme.colorScheme.primary,
                        ),
                      ),
                    ],
                  ),
                ),
                if (isCurrent)
                  Chip(
                    avatar: Icon(Icons.check, color: theme.colorScheme.onPrimary),
                    backgroundColor: theme.colorScheme.primary,
                    label: Text(
                      appL10n().aiSubActivePlan,
                      style: theme.textTheme.labelLarge?.copyWith(
                        color: theme.colorScheme.onPrimary,
                      ),
                    ),
                  ),
              ],
            ),
            if (priceText != null) ...[
              const SizedBox(height: 8),
              Text(
                priceText,
                style: theme.textTheme.bodyLarge?.copyWith(
                  fontWeight: FontWeight.w600,
                  color: theme.colorScheme.secondary,
                ),
              ),
            ],
            if (plan.description != null) ...[
              const SizedBox(height: 12),
              Text(
                plan.description!,
                style: theme.textTheme.bodyMedium?.copyWith(
                  color: theme.colorScheme.onSurfaceVariant,
                ),
              ),
            ],
            const SizedBox(height: 16),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                _FeatureChip(
                  icon: Icons.token,
                  label: plan.tokensLimit == null
                      ? appL10n().aiSubUnlimitedTokens
                      : appL10n().aiSubTokenCapP0('${formatWithThousands(plan.tokensLimit)}'),
                ),
                if (plan.monthlyTokensLimit != null)
                  _FeatureChip(
                    icon: Icons.calendar_month,
                    label: appL10n().aiSubMonthlyCapP0('${formatWithThousands(plan.monthlyTokensLimit)}'),
                  ),
                if (plan.autoRenew)
                  _FeatureChip(
                    icon: Icons.autorenew,
                    label: appL10n().aAiPlansAdminPageAutoRenew,
                  ),
              ],
            ),
            const SizedBox(height: 18),
            Row(
              mainAxisAlignment: MainAxisAlignment.end,
              children: [
                if (isCurrent)
                  Expanded(
                    child: Text(
                      appL10n().aiSubThisPlanIsActiveForYou,
                      textAlign: TextAlign.end,
                      style: theme.textTheme.bodySmall?.copyWith(
                        color: theme.colorScheme.onSurfaceVariant,
                      ),
                    ),
                  )
                else if (canUpgrade)
                  FilledButton.icon(
                    onPressed: actionInProgress ? null : onUpgrade,
                    icon: actionInProgress
                        ? const SizedBox(
                            width: 18,
                            height: 18,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : const Icon(Icons.trending_up),
                    label: Text(appL10n().aiSubUpgrade),
                  )
                else
                  FilledButton.icon(
                    onPressed: actionInProgress ? null : onSelect,
                    icon: actionInProgress
                        ? const SizedBox(
                            width: 18,
                            height: 18,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : const Icon(Icons.playlist_add_check),
                    label: Text(appL10n().activate),
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  String? _planPriceText(BuildContext context, AIPlan plan, String billingPeriod, String currencyLabel) {
    final currency = currencyLabel.trim().isEmpty ? '' : ' ${currencyLabel.trim()}';
    final pc = plan.pricingConfig;
    if (pc.isEmpty) return null;
    if (plan.planType == AIPlanType.free) {
      return appL10n().free;
    }
    if (plan.planType == AIPlanType.subscription ||
        plan.planType == AIPlanType.hybrid ||
        plan.planType == AIPlanType.byok) {
      final sub = pc['platform_fee'] is Map ? pc['platform_fee'] : pc['subscription'];
      if (sub is Map) {
        final parts = <String>[];
        if (billingPeriod == 'monthly') {
          final m = sub['monthly_price'];
          final n = m is num ? m.toDouble() : double.tryParse(m?.toString() ?? '');
          if (n != null && n > 0) {
            parts.add(
              plan.planType == AIPlanType.byok
                  ? appL10n().aiSubP0P1FeeMonth('${formatWithThousands(n)}', '${currency}')
                  : appL10n().aiSubP0P1Month('${formatWithThousands(n)}', '${currency}'),
            );
          } else if (plan.planType == AIPlanType.byok) {
            parts.add(appL10n().aiSubNoPlatformFeeYouPayThe);
          }
        } else {
          final y = sub['yearly_price'];
          final n = y is num ? y.toDouble() : double.tryParse(y?.toString() ?? '');
          if (n != null && n > 0) {
            parts.add(
              plan.planType == AIPlanType.byok
                  ? appL10n().aiSubP0P1FeeYear('${formatWithThousands(n)}', '${currency}')
                  : appL10n().aiSubP0P1Year('${formatWithThousands(n)}', '${currency}'),
            );
          } else if (plan.planType == AIPlanType.byok) {
            parts.add(appL10n().aiSubNoPlatformFeeYouPayThe);
          }
        }
        if (parts.isNotEmpty) {
          return parts.join(' — ');
        }
      } else if (plan.planType == AIPlanType.byok) {
        return appL10n().aiSubNoPlatformFeeYouPayThe;
      }
    }
    if (plan.planType == AIPlanType.payAsGo || plan.planType == AIPlanType.hybrid) {
      final p = pc['pay_as_go'];
      if (p is Map) {
        final inP = p['price_per_1k_input_tokens'];
        final outP = p['price_per_1k_output_tokens'];
        final inN = inP is num ? inP.toDouble() : double.tryParse(inP?.toString() ?? '');
        final outN = outP is num ? outP.toDouble() : double.tryParse(outP?.toString() ?? '');
        if (inN != null || outN != null) {
          final chunks = <String>[];
          if (inN != null && inN > 0) {
            chunks.add(appL10n().aiSubInputP0('${formatWithThousands(inN)}'));
          }
          if (outN != null && outN > 0) {
            chunks.add(appL10n().aiSubOutputP0('${formatWithThousands(outN)}'));
          }
          if (chunks.isNotEmpty) {
            return appL10n().aiSubPer1000TokensP0P1('${chunks.join('، ')}', '${currency}');
          }
        }
      }
    }
    return null;
  }

  String _planTypeLabel(BuildContext context, AIPlanType type) {
    switch (type) {
      case AIPlanType.free:
        return appL10n().free;
      case AIPlanType.subscription:
        return appL10n().aiSubShared;
      case AIPlanType.payAsGo:
        return appL10n().aAiPlansAdminPagePayAsYouGo;
      case AIPlanType.hybrid:
        return appL10n().policyTypeHybrid;
      case AIPlanType.byok:
        return appL10n().aAiPlansAdminPageBringYourOwnKey;
    }
  }
}

class _FeatureChip extends StatelessWidget {
  final IconData icon;
  final String label;

  const _FeatureChip({
    required this.icon,
    required this.label,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Chip(
      avatar: Icon(icon, size: 16, color: theme.colorScheme.primary),
      label: Text(label),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(50)),
    );
  }
}

class _InfoCard extends StatelessWidget {
  final String label;
  final String value;
  final IconData icon;

  const _InfoCard({
    required this.label,
    required this.value,
    required this.icon,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: theme.colorScheme.surface,
        borderRadius: BorderRadius.circular(8),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(icon, size: 16, color: theme.colorScheme.primary),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  label,
                  style: theme.textTheme.bodySmall,
                ),
              ),
            ],
          ),
          const SizedBox(height: 4),
          Text(
            value,
            style: theme.textTheme.titleMedium,
          ),
        ],
      ),
    );
  }
}
