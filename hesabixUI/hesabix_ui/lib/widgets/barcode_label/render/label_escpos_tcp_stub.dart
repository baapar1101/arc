import 'dart:ui' show PlatformDispatcher;

import 'package:flutter/widgets.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';

Future<void> sendEscPosOverTcp({
  required String host,
  required int port,
  required List<int> data,
}) async {
  throw UnsupportedError(
    lookupAppLocalizations(PlatformDispatcher.instance.locale)
        .barLblEscposWebUnsupported,
  );
}
