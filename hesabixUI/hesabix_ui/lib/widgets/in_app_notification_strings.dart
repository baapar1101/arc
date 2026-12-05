import 'package:flutter/widgets.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

/// رشته‌های بخش هشدار in-app از ARB.
class InAppNotificationStrings {
  static AppLocalizations _l10n(BuildContext context) => appL10n();

  static String behaviorSectionTitle(BuildContext context) => _l10n(context).inAppBehaviorTitle;

  static String behaviorSectionSubtitle(BuildContext context) => _l10n(context).inAppBehaviorSubtitle;

  static String modeNormal(BuildContext context) => _l10n(context).oaUrgencyNormal;

  static String modeNormalHint(BuildContext context) => _l10n(context).inAppModeNormalHint;

  static String modeSilent(BuildContext context) => _l10n(context).inAppModeSilent;

  static String modeSilentHint(BuildContext context) => _l10n(context).inAppModeSilentHint;

  static String modeDnd(BuildContext context) => _l10n(context).inAppModeDnd;

  static String modeDndHint(BuildContext context) => _l10n(context).inAppModeDndHint;

  static String soundToggle(BuildContext context) => _l10n(context).inAppSoundToggle;

  static String soundPickerLabel(BuildContext context) => _l10n(context).inAppSoundPickerLabel;

  static String previewTooltip(BuildContext context) => _l10n(context).inAppPreview;

  static String webSoundHint(BuildContext context) => _l10n(context).inAppWebSoundHint;

  static String soundOptionDefault(BuildContext context) => _l10n(context).inAppSoundDefault;

  static String soundOptionIndex(BuildContext context, int index) =>
      _l10n(context).inAppSoundToneP0('$index');
}
