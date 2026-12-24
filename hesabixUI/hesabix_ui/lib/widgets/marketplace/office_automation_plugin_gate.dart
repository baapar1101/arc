import 'package:material_ui/material_ui.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

import '../../core/business_nav.dart';
import '../../services/marketplace_service.dart';

/// نمایش محتوا فقط وقتی افزونه اتوماسیون اداری برای کسب‌وکار فعال است.
class OfficeAutomationPluginGate extends StatefulWidget {
  final int businessId;
  final Widget child;

  const OfficeAutomationPluginGate({
    super.key,
    required this.businessId,
    required this.child,
  });

  @override
  State<OfficeAutomationPluginGate> createState() => _OfficeAutomationPluginGateState();
}

class _OfficeAutomationPluginGateState extends State<OfficeAutomationPluginGate> {
  static const String _pluginCode = 'office_automation';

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
      final plugins = await _marketplace.listBusinessPlugins(businessId: widget.businessId);
      final row = plugins.cast<Map>().firstWhere(
        (p) => p['plugin_code'] == _pluginCode,
        orElse: () => <String, dynamic>{},
      );
      final active = row['is_active'] == true ||
          row['is_active'] == 1 ||
          (row['is_trial'] == true && row['is_expired'] != true);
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
        appBar: AppBar(title: Text(t.oaMenu)),
        body: Center(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(Icons.lock_outline, size: 64, color: Theme.of(context).colorScheme.outline),
                const SizedBox(height: 16),
                Text(
                  t.oaPluginNotActive,
                  textAlign: TextAlign.center,
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(height: 24),
                FilledButton.icon(
                  onPressed: () => context.go(context.businessPanelUrl(widget.businessId, 'plugin-marketplace')),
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
