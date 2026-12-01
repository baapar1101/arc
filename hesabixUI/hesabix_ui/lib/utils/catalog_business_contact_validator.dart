import 'package:hesabix_ui/l10n/app_localizations.dart';

import '../models/business_models.dart';

/// بررسی آمادگی اطلاعات تماس کسب‌وکار برای انتشار در شبکهٔ تأمین.
class CatalogBusinessContactValidator {
  CatalogBusinessContactValidator._();

  static List<String> warnings(BusinessResponse business, AppLocalizations t) {
    final items = <String>[];
    final address = (business.address ?? '').trim();
    final province = (business.province ?? '').trim();
    final city = (business.city ?? '').trim();
    final phone = (business.phone ?? '').trim();
    final mobile = (business.mobile ?? '').trim();

    if (address.isEmpty) {
      items.add(t.catAddrNotRegistered);
    }
    if (province.isEmpty && city.isEmpty) {
      items.add(t.catProvinceCityMissing);
    }
    if (business.publicCatalogShowContact) {
      if (phone.isEmpty && mobile.isEmpty) {
        items.add(t.catShowContactButNoPhone);
      }
    } else {
      items.add(t.catEnableShowContactInSettings);
    }
    return items;
  }

  static bool isComplete(BusinessResponse business, AppLocalizations t) =>
      warnings(business, t).isEmpty;

  static String blockingMessage(BusinessResponse business, AppLocalizations t) {
    final items = warnings(business, t);
    if (items.isEmpty) return '';
    return t.catCompleteContactBeforePublishP0(items.first);
  }
}
