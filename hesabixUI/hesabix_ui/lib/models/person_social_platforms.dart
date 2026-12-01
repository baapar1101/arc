import 'package:hesabix_ui/l10n/app_localizations.dart';

/// کلیدهای `platform_key` هم‌نام با API
const List<String> kPersonSocialPlatformKeys = [
  'telegram',
  'bale',
  'rubika',
  'eitaa',
  'whatsapp',
  'instagram',
  'linkedin',
  'twitter',
  'other',
];

const Map<String, String> kPersonSocialPlatformLabelsFa = {
  'telegram': 'تلگرام',
  'bale': 'بله',
  'rubika': 'روبیکا',
  'eitaa': 'ایتا',
  'whatsapp': 'واتساپ',
  'instagram': 'اینستاگرام',
  'linkedin': 'لینکدین',
  'twitter': 'توییتر / X',
  'other': 'سایر',
};

String personSocialPlatformLabelFa(String platformKey, {String? customLabel}) {
  if (platformKey == 'other' && customLabel != null && customLabel.trim().isNotEmpty) {
    return customLabel.trim();
  }
  return kPersonSocialPlatformLabelsFa[platformKey] ?? platformKey;
}

String personSocialPlatformLabel(
  AppLocalizations l10n,
  String platformKey, {
  String? customLabel,
}) {
  if (platformKey == 'other' && customLabel != null && customLabel.trim().isNotEmpty) {
    return customLabel.trim();
  }
  switch (platformKey) {
    case 'telegram':
      return l10n.socialTelegram;
    case 'bale':
      return l10n.socialBale;
    case 'rubika':
      return l10n.socialRubika;
    case 'eitaa':
      return l10n.socialEitaa;
    case 'whatsapp':
      return l10n.socialWhatsapp;
    case 'instagram':
      return l10n.socialInstagram;
    case 'linkedin':
      return l10n.socialLinkedin;
    case 'twitter':
      return l10n.socialTwitter;
    case 'other':
      return l10n.socialOther;
    default:
      return platformKey;
  }
}
