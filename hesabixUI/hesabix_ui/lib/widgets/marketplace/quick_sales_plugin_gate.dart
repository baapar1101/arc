import 'dart:async';

import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';

import '../../core/business_nav.dart';
import '../../core/business_panel_ui_store.dart';
import '../../services/marketplace_service.dart';
import 'plugin_marketplace_utils.dart';

const quickSalesPluginCode = 'quick_sales';

class QuickSalesPluginGate extends StatefulWidget {
  const QuickSalesPluginGate({
    super.key,
    required this.businessId,
    required this.child,
    this.marketplace,
  });

  final int businessId;
  final Widget child;
  final MarketplaceService? marketplace;

  @override
  State<QuickSalesPluginGate> createState() => _QuickSalesPluginGateState();
}

class _QuickSalesPluginGateState extends State<QuickSalesPluginGate>
    with WidgetsBindingObserver {
  final _panel = BusinessPanelUiStore.instance;
  late final _marketplace = widget.marketplace ?? MarketplaceService();
  late int _refreshNonce = _panel.pluginsRefreshNonce;
  int _request = 0;
  bool? _active;
  bool _loadFailed = false;
  Timer? _expiry;

  @override
  void initState() {
    super.initState();
    _refreshNonce = _panel.pluginsRefreshNonce;
    WidgetsBinding.instance.addObserver(this);
    _panel.addListener(_onPanelChanged);
    unawaited(_load());
  }

  @override
  void didUpdateWidget(QuickSalesPluginGate oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.businessId != widget.businessId) {
      _active = null;
      _loadFailed = false;
      unawaited(_load());
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) unawaited(_load());
  }

  void _onPanelChanged() {
    if (_refreshNonce == _panel.pluginsRefreshNonce) return;
    _refreshNonce = _panel.pluginsRefreshNonce;
    unawaited(_load());
  }

  Future<void> _load() async {
    _expiry?.cancel();
    final request = ++_request;
    try {
      final plugins = await _marketplace.listBusinessPlugins(
        businessId: widget.businessId,
      );
      if (!mounted || request != _request) return;
      final license = plugins.cast<Map>().firstWhere(
        (row) => row['plugin_code'] == quickSalesPluginCode,
        orElse: () => const {},
      );
      final active = marketplaceJsonBool(license['is_active']);
      setState(() {
        _active = active;
        _loadFailed = false;
      });
      final endsAt = license['ends_at']?.toString();
      if (active && endsAt != null && endsAt.length >= 10) {
        final endDate = DateTime.tryParse(
          '${endsAt.substring(0, 10)}T00:00:00Z',
        );
        if (endDate != null) {
          final nextDay = endDate.add(const Duration(days: 1));
          final untilExpiry = nextDay.difference(DateTime.now().toUtc());
          _expiry = Timer(untilExpiry, () {
            setState(() => _active = false);
            if (untilExpiry > Duration.zero) unawaited(_load());
          });
        }
      }
    } catch (_) {
      if (!mounted || request != _request) return;
      setState(() {
        _active = false;
        _loadFailed = true;
      });
    }
  }

  @override
  void dispose() {
    _expiry?.cancel();
    _panel.removeListener(_onPanelChanged);
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  Future<void> _openMarketplace() async {
    final location = Uri.parse(
      context.businessPanelUrl(widget.businessId, 'plugin-marketplace'),
    ).replace(queryParameters: {'plugin': quickSalesPluginCode});
    await context.push<void>(location.toString());
    if (mounted) await _load();
  }

  @override
  Widget build(BuildContext context) {
    if (_active == true) return widget.child;
    if (_active == null) {
      return const Scaffold(body: Center(child: CircularProgressIndicator()));
    }
    final t = AppLocalizations.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(t.quickSalesMenu)),
      body: Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.lock_outline, size: 48),
              const SizedBox(height: 16),
              Text(
                _loadFailed
                    ? t.quickSalesLicenseStatusError
                    : t.quickSalesPluginLocked,
                textAlign: TextAlign.center,
              ),
              const SizedBox(height: 16),
              FilledButton(
                onPressed: _openMarketplace,
                child: Text(t.quickSalesViewInMarketplace),
              ),
              if (_loadFailed)
                TextButton(onPressed: _load, child: Text(t.retry)),
            ],
          ),
        ),
      ),
    );
  }
}
