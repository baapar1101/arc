import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

/// روی پلتفرم‌های غیروب استفاده نمی‌شود؛ برای تحلیل استاتیک همان API وب حفظ شده است.
Future<String?> openWebBarcodeScan(BuildContext context) async => null;

class WebBarcodeScanScreen extends StatelessWidget {
  const WebBarcodeScanScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(appL10n().aSystemScriptsPageScanned)),
      body: Center(child: Text(appL10n().barWebWebScanningIsOnlyAvailableIn)),
    );
  }
}
