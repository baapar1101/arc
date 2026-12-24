import 'package:material_ui/material_ui.dart';
import 'package:go_router/go_router.dart';

import '../../../core/business_nav.dart';
import '../../../core/auth_store.dart';
import '../../../l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import '../../../core/permission_guard.dart';
import 'basalam_plugin_settings_body.dart';
import 'package:hesabix_ui/core/hesabix_back.dart';

/// تنظیمات افزونهٔ باسلام زیر مسیر `.../settings/basalam`.
class BasalamSettingsPage extends StatelessWidget {
  final int businessId;
  final AuthStore authStore;

  const BasalamSettingsPage({
    super.key,
    required this.businessId,
    required this.authStore,
  });

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final canView =
        authStore.hasBusinessPermission('basalam', 'view') ||
            authStore.currentBusiness?.isOwner == true;

    if (!canView) {
      return Scaffold(
        appBar: AppBar(title: Text(t.basalamSettingsPageTitle)),
        body: PermissionGuard.buildAccessDeniedPage(),
      );
    }

    return Scaffold(
      appBar: AppBar(
        title: Text(t.basalamSettingsPageTitle),
        leading: hesabixBackAppBarLeading(context, businessId: businessId),
        actions: [
          IconButton(
            tooltip: t.basalamOpenIntegrationHub,
            onPressed: () => context.push(
                  context.businessPanelUrl(businessId, 'basalam'),
                ),
            icon: const Icon(Icons.storefront_outlined),
          ),
        ],
      ),
      body: BasalamPluginSettingsBody(
        businessId: businessId,
        authStore: authStore,
      ),
    );
  }
}
