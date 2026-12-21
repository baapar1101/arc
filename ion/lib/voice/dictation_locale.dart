/// BCP-47 tag for Google dictation from Ion [languageCode] (app UI locale).
String dictationBcp47(String appLanguageCode) {
  switch (appLanguageCode) {
    case 'fa':
      return 'fa-IR';
    case 'en':
      return 'en-US';
    default:
      if (appLanguageCode.contains('-')) return appLanguageCode;
      return '$appLanguageCode-${appLanguageCode.toUpperCase()}';
  }
}