import 'package:flutter/widgets.dart';

import '../core/api_client.dart';
import 'app_localizations.dart';

/// Lookup without a [BuildContext] — uses the locale already bound on [ApiClient].
AppLocalizations appL10n() {
  final loc = ApiClient.currentLocale;
  if (loc != null) return lookupAppLocalizations(loc);
  return lookupAppLocalizations(const Locale('en'));
}
