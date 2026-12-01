import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';

/// روی پلتفرم‌های غیروب استفاده نمی‌شود؛ برای تحلیل استاتیک همان API وب حفظ شده است.
class WebBarcodeScanScreen extends StatelessWidget {
  const WebBarcodeScanScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(AppLocalizations.of(context).aSystemScriptsPageScanned)),
      body: Center(child: Text(AppLocalizations.of(context).barWebWebScanningIsOnlyAvailableIn)),
    );
  }
}
