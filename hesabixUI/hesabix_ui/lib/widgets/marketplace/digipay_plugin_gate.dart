import 'package:material_ui/material_ui.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

import '../../core/business_nav.dart';
import '../../services/marketplace_service.dart';
import 'plugin_marketplace_utils.dart';

class DigipayPluginGate extends StatefulWidget {
  final int businessId;
  final Widget child;

  const DigipayPluginGate({
    super.key,
    required this.businessId,
    required this.child,
  });

  @override
  State<DigipayPluginGate> createState() => _DigipayPluginGateState();
}

class _DigipayPluginGateState extends State<DigipayPluginGate> {
  static const String _pluginCode = 'digipay_credit';

  final MarketplaceService _marketplace = MarketplaceService();
  bool _loading = true;
  bool _active = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final plugins = await _marketplace.listBusinessPlugins(
        businessId: widget.businessId,
      );
      final row = plugins.cast<Map>().firstWhere(
        (p) => p['plugin_code'] == _pluginCode,
        orElse: () => <String, dynamic>{},
      );
      final active = marketplacePluginLicenseActive(row);
      if (mounted) {
        setState(() {
          _active = active;
          _loading = false;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _active = false;
          _loading = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    if (_loading) {
      return const Scaffold(body: Center(child: CircularProgressIndicator()));
    }
    if (!_active) {
      return Scaffold(
        appBar: AppBar(title: Text(t.digipayMenuTitle)),
        body: Center(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(
                  Icons.lock_outline,
                  size: 64,
                  color: Theme.of(context).colorScheme.outline,
                ),
                const SizedBox(height: 16),
                Text(
                  t.digipayPluginNotActive,
                  textAlign: TextAlign.center,
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(height: 24),
                FilledButton.icon(
                  onPressed: () => context.go(
                    context.businessPanelUrl(
                      widget.businessId,
                      'plugin-marketplace',
                    ),
                  ),
                  icon: const Icon(Icons.storefront_outlined),
                  label: Text(t.pluginMarketplace),
                ),
              ],
            ),
          ),
        ),
      );
    }
    return widget.child;
  }
}
