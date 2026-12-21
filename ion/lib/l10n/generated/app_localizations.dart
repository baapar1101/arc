import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';
import 'package:material_ui/material_ui.dart' show GlobalMaterialLocalizations;
import 'package:intl/intl.dart' as intl;

import 'app_localizations_en.dart';
import 'app_localizations_fa.dart';

// ignore_for_file: type=lint

/// Callers can lookup localized strings with an instance of AppLocalizations
/// returned by `AppLocalizations.of(context)`.
///
/// Applications need to include `AppLocalizations.delegate()` in their app's
/// `localizationDelegates` list, and the locales they support in the app's
/// `supportedLocales` list. For example:
///
/// ```dart
/// import 'generated/app_localizations.dart';
///
/// return MaterialApp(
///   localizationsDelegates: AppLocalizations.localizationsDelegates,
///   supportedLocales: AppLocalizations.supportedLocales,
///   home: MyApplicationHome(),
/// );
/// ```
///
/// ## Update pubspec.yaml
///
/// Please make sure to update your pubspec.yaml to include the following
/// packages:
///
/// ```yaml
/// dependencies:
///   # Internationalization support.
///   flutter_localizations:
///     sdk: flutter
///   intl: any # Use the pinned version from flutter_localizations
///
///   # Rest of dependencies
/// ```
///
/// ## iOS Applications
///
/// iOS applications define key application metadata, including supported
/// locales, in an Info.plist file that is built into the application bundle.
/// To configure the locales supported by your app, you’ll need to edit this
/// file.
///
/// First, open your project’s ios/Runner.xcworkspace Xcode workspace file.
/// Then, in the Project Navigator, open the Info.plist file under the Runner
/// project’s Runner folder.
///
/// Next, select the Information Property List item, select Add Item from the
/// Editor menu, then select Localizations from the pop-up menu.
///
/// Select and expand the newly-created Localizations item then, for each
/// locale your application supports, add a new item and select the locale
/// you wish to add from the pop-up menu in the Value field. This list should
/// be consistent with the languages listed in the AppLocalizations.supportedLocales
/// property.
abstract class AppLocalizations {
  AppLocalizations(String locale)
    : localeName = intl.Intl.canonicalizedLocale(locale.toString());

  final String localeName;

  static AppLocalizations of(BuildContext context) {
    return Localizations.of<AppLocalizations>(context, AppLocalizations)!;
  }

  static const LocalizationsDelegate<AppLocalizations> delegate =
      _AppLocalizationsDelegate();

  /// A list of this localizations delegate along with the default localizations
  /// delegates.
  ///
  /// Returns a list of localizations delegates containing this delegate along with
  /// GlobalMaterialLocalizations.delegates.
  ///
  /// Additional delegates can be added by appending to this list in
  /// MaterialApp. This list does not have to be used at all if a custom list
  /// of delegates is preferred or required.
  static const List<LocalizationsDelegate<dynamic>> localizationsDelegates =
      <LocalizationsDelegate<dynamic>>[
        delegate,
        ...GlobalMaterialLocalizations.delegates,
      ];

  /// A list of this localizations delegate's supported locales.
  static const List<Locale> supportedLocales = <Locale>[
    Locale('fa'),
    Locale('en'),
  ];

  /// نام برنامه
  ///
  /// In fa, this message translates to:
  /// **'آیون'**
  String get appTitle;

  /// متن صفحهٔ اول
  ///
  /// In fa, this message translates to:
  /// **'آیون روی آرک ساخته می‌شود. زبان برنامه را از همین‌جا عوض کنید.'**
  String get homeMessage;

  /// نام همین زبان، به خود آن زبان
  ///
  /// In fa, this message translates to:
  /// **'فارسی'**
  String get languageName;

  /// No description provided for @welcomeTitle.
  ///
  /// In fa, this message translates to:
  /// **'خوش آمدید'**
  String get welcomeTitle;

  /// No description provided for @welcomeSubtitle.
  ///
  /// In fa, this message translates to:
  /// **'با حساب حسابیکس آرک وارد شوید.'**
  String get welcomeSubtitle;

  /// No description provided for @registerTitle.
  ///
  /// In fa, this message translates to:
  /// **'ساخت حساب'**
  String get registerTitle;

  /// No description provided for @registerSubtitle.
  ///
  /// In fa, this message translates to:
  /// **'یک حساب آرک برای آیون بسازید.'**
  String get registerSubtitle;

  /// No description provided for @forgotTitle.
  ///
  /// In fa, this message translates to:
  /// **'بازیابی رمز'**
  String get forgotTitle;

  /// No description provided for @forgotSubtitle.
  ///
  /// In fa, this message translates to:
  /// **'ایمیل یا شماره موبایل را بنویسید.'**
  String get forgotSubtitle;

  /// No description provided for @otpTitle.
  ///
  /// In fa, this message translates to:
  /// **'کد ورود'**
  String get otpTitle;

  /// No description provided for @otpSubtitle.
  ///
  /// In fa, this message translates to:
  /// **'کد شش‌رقمی را وارد کنید.'**
  String get otpSubtitle;

  /// No description provided for @newPasswordTitle.
  ///
  /// In fa, this message translates to:
  /// **'رمز تازه'**
  String get newPasswordTitle;

  /// No description provided for @newPasswordSubtitle.
  ///
  /// In fa, this message translates to:
  /// **'رمزی بگذارید که یادتان بماند.'**
  String get newPasswordSubtitle;

  /// No description provided for @identifierLabel.
  ///
  /// In fa, this message translates to:
  /// **'ایمیل یا موبایل'**
  String get identifierLabel;

  /// No description provided for @passwordLabel.
  ///
  /// In fa, this message translates to:
  /// **'رمز عبور'**
  String get passwordLabel;

  /// No description provided for @newPasswordLabel.
  ///
  /// In fa, this message translates to:
  /// **'رمز تازه'**
  String get newPasswordLabel;

  /// No description provided for @confirmPasswordLabel.
  ///
  /// In fa, this message translates to:
  /// **'تکرار رمز'**
  String get confirmPasswordLabel;

  /// No description provided for @firstNameLabel.
  ///
  /// In fa, this message translates to:
  /// **'نام'**
  String get firstNameLabel;

  /// No description provided for @lastNameLabel.
  ///
  /// In fa, this message translates to:
  /// **'نام خانوادگی'**
  String get lastNameLabel;

  /// No description provided for @captchaLabel.
  ///
  /// In fa, this message translates to:
  /// **'کد تصویر'**
  String get captchaLabel;

  /// No description provided for @usePassword.
  ///
  /// In fa, this message translates to:
  /// **'رمز عبور'**
  String get usePassword;

  /// No description provided for @useOtp.
  ///
  /// In fa, this message translates to:
  /// **'کد یک‌بارمصرف'**
  String get useOtp;

  /// No description provided for @continueLabel.
  ///
  /// In fa, this message translates to:
  /// **'ادامه'**
  String get continueLabel;

  /// No description provided for @createAccount.
  ///
  /// In fa, this message translates to:
  /// **'عضویت'**
  String get createAccount;

  /// No description provided for @signIn.
  ///
  /// In fa, this message translates to:
  /// **'ورود'**
  String get signIn;

  /// No description provided for @forgotPassword.
  ///
  /// In fa, this message translates to:
  /// **'رمز را فراموش کرده‌اید؟'**
  String get forgotPassword;

  /// No description provided for @noAccountPrompt.
  ///
  /// In fa, this message translates to:
  /// **'حساب ندارید؟'**
  String get noAccountPrompt;

  /// No description provided for @hasAccountPrompt.
  ///
  /// In fa, this message translates to:
  /// **'حساب دارید؟'**
  String get hasAccountPrompt;

  /// No description provided for @signOut.
  ///
  /// In fa, this message translates to:
  /// **'خروج'**
  String get signOut;

  /// No description provided for @signedInGreeting.
  ///
  /// In fa, this message translates to:
  /// **'سلام، {name}'**
  String signedInGreeting(String name);

  /// No description provided for @channelEmailHint.
  ///
  /// In fa, this message translates to:
  /// **'کد به ایمیل می‌آید.'**
  String get channelEmailHint;

  /// No description provided for @channelSmsHint.
  ///
  /// In fa, this message translates to:
  /// **'کد با پیامک می‌آید.'**
  String get channelSmsHint;

  /// No description provided for @otpUnavailable.
  ///
  /// In fa, this message translates to:
  /// **'ورود با کد الان فعال نیست.'**
  String get otpUnavailable;

  /// No description provided for @resetMailSent.
  ///
  /// In fa, this message translates to:
  /// **'اگر این شناسه در آرک باشد، پیام بازیابی فرستاده می‌شود.'**
  String get resetMailSent;

  /// No description provided for @passwordChanged.
  ///
  /// In fa, this message translates to:
  /// **'رمز عوض شد. حالا با رمز تازه وارد شوید.'**
  String get passwordChanged;

  /// No description provided for @backLabel.
  ///
  /// In fa, this message translates to:
  /// **'بازگشت'**
  String get backLabel;

  /// No description provided for @resendCode.
  ///
  /// In fa, this message translates to:
  /// **'ارسال دوباره'**
  String get resendCode;

  /// No description provided for @refreshCaptcha.
  ///
  /// In fa, this message translates to:
  /// **'تصویر تازه'**
  String get refreshCaptcha;

  /// No description provided for @errorRequired.
  ///
  /// In fa, this message translates to:
  /// **'این را پر کنید.'**
  String get errorRequired;

  /// No description provided for @errorPasswordShort.
  ///
  /// In fa, this message translates to:
  /// **'رمز باید حداقل ۸ کاراکتر باشد.'**
  String get errorPasswordShort;

  /// No description provided for @errorPasswordMismatch.
  ///
  /// In fa, this message translates to:
  /// **'تکرار رمز یکسان نیست.'**
  String get errorPasswordMismatch;

  /// No description provided for @errorCodeLength.
  ///
  /// In fa, this message translates to:
  /// **'کد باید ۶ رقم باشد.'**
  String get errorCodeLength;

  /// No description provided for @errorCaptcha.
  ///
  /// In fa, this message translates to:
  /// **'کد تصویر درست نیست.'**
  String get errorCaptcha;

  /// No description provided for @errorCredentials.
  ///
  /// In fa, this message translates to:
  /// **'ایمیل، موبایل یا رمز درست نیست.'**
  String get errorCredentials;

  /// No description provided for @errorIdentifier.
  ///
  /// In fa, this message translates to:
  /// **'ایمیل یا موبایل درست نیست.'**
  String get errorIdentifier;

  /// No description provided for @errorDisabled.
  ///
  /// In fa, this message translates to:
  /// **'این حساب غیرفعال است.'**
  String get errorDisabled;

  /// No description provided for @errorRegistrationClosed.
  ///
  /// In fa, this message translates to:
  /// **'عضویت الان بسته است.'**
  String get errorRegistrationClosed;

  /// No description provided for @errorEmailInUse.
  ///
  /// In fa, this message translates to:
  /// **'این ایمیل قبلاً ثبت شده.'**
  String get errorEmailInUse;

  /// No description provided for @errorMobileInUse.
  ///
  /// In fa, this message translates to:
  /// **'این شماره قبلاً ثبت شده.'**
  String get errorMobileInUse;

  /// No description provided for @errorOtp.
  ///
  /// In fa, this message translates to:
  /// **'کد درست نیست یا منقضی شده.'**
  String get errorOtp;

  /// No description provided for @errorToken.
  ///
  /// In fa, this message translates to:
  /// **'این کد دیگر معتبر نیست.'**
  String get errorToken;

  /// No description provided for @errorChannel.
  ///
  /// In fa, this message translates to:
  /// **'ارسال کد از این راه ممکن نیست.'**
  String get errorChannel;

  /// No description provided for @errorRateLimit.
  ///
  /// In fa, this message translates to:
  /// **'درخواست‌ها زیاد شده. کمی بعد دوباره امتحان کنید.'**
  String get errorRateLimit;

  /// No description provided for @errorNetwork.
  ///
  /// In fa, this message translates to:
  /// **'اتصال به آرک برقرار نشد.'**
  String get errorNetwork;

  /// No description provided for @errorGeneric.
  ///
  /// In fa, this message translates to:
  /// **'انجام نشد. دوباره امتحان کنید.'**
  String get errorGeneric;

  /// No description provided for @settingsTitle.
  ///
  /// In fa, this message translates to:
  /// **'تنظیمات'**
  String get settingsTitle;

  /// No description provided for @settingsGeneral.
  ///
  /// In fa, this message translates to:
  /// **'عمومی'**
  String get settingsGeneral;

  /// No description provided for @settingsAccount.
  ///
  /// In fa, this message translates to:
  /// **'حساب'**
  String get settingsAccount;

  /// No description provided for @settingsConversation.
  ///
  /// In fa, this message translates to:
  /// **'گفتگو'**
  String get settingsConversation;

  /// No description provided for @languageLabel.
  ///
  /// In fa, this message translates to:
  /// **'زبان'**
  String get languageLabel;

  /// No description provided for @appearanceLabel.
  ///
  /// In fa, this message translates to:
  /// **'ظاهر'**
  String get appearanceLabel;

  /// No description provided for @themeSystem.
  ///
  /// In fa, this message translates to:
  /// **'سیستم'**
  String get themeSystem;

  /// No description provided for @themeLight.
  ///
  /// In fa, this message translates to:
  /// **'روشن'**
  String get themeLight;

  /// No description provided for @themeDark.
  ///
  /// In fa, this message translates to:
  /// **'تاریک'**
  String get themeDark;

  /// No description provided for @newChat.
  ///
  /// In fa, this message translates to:
  /// **'گفتگوی تازه'**
  String get newChat;

  /// No description provided for @businessesLabel.
  ///
  /// In fa, this message translates to:
  /// **'کسب‌وکار'**
  String get businessesLabel;

  /// No description provided for @recentsLabel.
  ///
  /// In fa, this message translates to:
  /// **'اخیر'**
  String get recentsLabel;

  /// No description provided for @searchChats.
  ///
  /// In fa, this message translates to:
  /// **'جستجو'**
  String get searchChats;

  /// No description provided for @searchHint.
  ///
  /// In fa, this message translates to:
  /// **'نام گفتگو'**
  String get searchHint;

  /// No description provided for @emptyChats.
  ///
  /// In fa, this message translates to:
  /// **'هنوز گفتگویی نیست'**
  String get emptyChats;

  /// No description provided for @nothingFound.
  ///
  /// In fa, this message translates to:
  /// **'چیزی پیدا نشد'**
  String get nothingFound;

  /// No description provided for @noBusinessTitle.
  ///
  /// In fa, this message translates to:
  /// **'هنوز کسب‌وکاری ندارید'**
  String get noBusinessTitle;

  /// No description provided for @noBusinessBody.
  ///
  /// In fa, this message translates to:
  /// **'آیون روی یک کسب‌وکار آرک کار می‌کند. وقتی کسب‌وکاری به این حساب وصل باشد، گفتگو از همین‌جا شروع می‌شود.'**
  String get noBusinessBody;

  /// No description provided for @startTitle.
  ///
  /// In fa, this message translates to:
  /// **'از کجا شروع کنیم؟'**
  String get startTitle;

  /// No description provided for @composerHint.
  ///
  /// In fa, this message translates to:
  /// **'بنویسید یا ‎/goal هدف را بنویسید'**
  String get composerHint;

  /// No description provided for @todosTitle.
  ///
  /// In fa, this message translates to:
  /// **'برنامه کار'**
  String get todosTitle;

  /// No description provided for @questionTitle.
  ///
  /// In fa, this message translates to:
  /// **'پرسش دستیار'**
  String get questionTitle;

  /// No description provided for @questionAnswerHint.
  ///
  /// In fa, this message translates to:
  /// **'پاسخ را بنویسید'**
  String get questionAnswerHint;

  /// No description provided for @skillsTitle.
  ///
  /// In fa, this message translates to:
  /// **'مهارت‌ها'**
  String get skillsTitle;

  /// No description provided for @skillsHint.
  ///
  /// In fa, this message translates to:
  /// **'مهارت‌های روشن در پاسخ دستیار استفاده می‌شوند.'**
  String get skillsHint;

  /// No description provided for @skillsInstalled.
  ///
  /// In fa, this message translates to:
  /// **'نصب‌شده'**
  String get skillsInstalled;

  /// No description provided for @skillsMarketplace.
  ///
  /// In fa, this message translates to:
  /// **'بازار مهارت'**
  String get skillsMarketplace;

  /// No description provided for @skillsEmpty.
  ///
  /// In fa, this message translates to:
  /// **'هنوز مهارتی نصب نشده است.'**
  String get skillsEmpty;

  /// No description provided for @skillsInstall.
  ///
  /// In fa, this message translates to:
  /// **'نصب'**
  String get skillsInstall;

  /// No description provided for @skillsInstalledBadge.
  ///
  /// In fa, this message translates to:
  /// **'نصب شده'**
  String get skillsInstalledBadge;

  /// No description provided for @skillsLoadFailed.
  ///
  /// In fa, this message translates to:
  /// **'مهارت‌ها بارگذاری نشد.'**
  String get skillsLoadFailed;

  /// No description provided for @skillsOpen.
  ///
  /// In fa, this message translates to:
  /// **'مدیریت مهارت‌ها'**
  String get skillsOpen;

  /// No description provided for @memoryTitle.
  ///
  /// In fa, this message translates to:
  /// **'حافظه دستیار'**
  String get memoryTitle;

  /// No description provided for @memoryHint.
  ///
  /// In fa, this message translates to:
  /// **'دستورهای همیشگی و چیزهایی که دستیار یاد گرفته است.'**
  String get memoryHint;

  /// No description provided for @memoryInstructionsHint.
  ///
  /// In fa, this message translates to:
  /// **'مثلاً همیشه مبالغ را به تومان بگو.'**
  String get memoryInstructionsHint;

  /// No description provided for @memorySave.
  ///
  /// In fa, this message translates to:
  /// **'ذخیره'**
  String get memorySave;

  /// No description provided for @memoryClear.
  ///
  /// In fa, this message translates to:
  /// **'پاک کردن حافظه'**
  String get memoryClear;

  /// No description provided for @memoryLearned.
  ///
  /// In fa, this message translates to:
  /// **'یادگرفته‌ها'**
  String get memoryLearned;

  /// No description provided for @memoryEmpty.
  ///
  /// In fa, this message translates to:
  /// **'مورد یادگرفته‌ای نیست.'**
  String get memoryEmpty;

  /// No description provided for @memoryDeleteItem.
  ///
  /// In fa, this message translates to:
  /// **'حذف'**
  String get memoryDeleteItem;

  /// No description provided for @memoryLoadFailed.
  ///
  /// In fa, this message translates to:
  /// **'حافظه بارگذاری نشد.'**
  String get memoryLoadFailed;

  /// No description provided for @memoryOpen.
  ///
  /// In fa, this message translates to:
  /// **'مشاهده حافظه'**
  String get memoryOpen;

  /// No description provided for @sendLabel.
  ///
  /// In fa, this message translates to:
  /// **'ارسال'**
  String get sendLabel;

  /// No description provided for @stopLabel.
  ///
  /// In fa, this message translates to:
  /// **'توقف'**
  String get stopLabel;

  /// No description provided for @voiceLive.
  ///
  /// In fa, this message translates to:
  /// **'گفتگوی صوتی'**
  String get voiceLive;

  /// No description provided for @voiceDictate.
  ///
  /// In fa, this message translates to:
  /// **'دیکته'**
  String get voiceDictate;

  /// No description provided for @voiceStopDictate.
  ///
  /// In fa, this message translates to:
  /// **'توقف دیکته'**
  String get voiceStopDictate;

  /// No description provided for @voiceUnavailable.
  ///
  /// In fa, this message translates to:
  /// **'میکروفون باز نشد.'**
  String get voiceUnavailable;

  /// No description provided for @voiceMicDenied.
  ///
  /// In fa, this message translates to:
  /// **'برای گفتگوی صوتی باید دسترسی میکروفون را بدهید.'**
  String get voiceMicDenied;

  /// No description provided for @voiceConnecting.
  ///
  /// In fa, this message translates to:
  /// **'در حال وصل شدن'**
  String get voiceConnecting;

  /// No description provided for @voiceListening.
  ///
  /// In fa, this message translates to:
  /// **'در حال شنیدن'**
  String get voiceListening;

  /// No description provided for @voiceThinking.
  ///
  /// In fa, this message translates to:
  /// **'در حال فکر کردن'**
  String get voiceThinking;

  /// No description provided for @voiceSpeaking.
  ///
  /// In fa, this message translates to:
  /// **'در حال گفتن'**
  String get voiceSpeaking;

  /// No description provided for @voiceDictateHint.
  ///
  /// In fa, this message translates to:
  /// **'میکروفون را بزنید و حرف بزنید. متن همان‌جا داخل پیام می‌نشیند.'**
  String get voiceDictateHint;

  /// No description provided for @voiceDictateConnecting.
  ///
  /// In fa, this message translates to:
  /// **'در حال اتصال…'**
  String get voiceDictateConnecting;

  /// No description provided for @voiceSpeakNow.
  ///
  /// In fa, this message translates to:
  /// **'اکنون صحبت کنید'**
  String get voiceSpeakNow;

  /// No description provided for @voiceDictateRetry.
  ///
  /// In fa, this message translates to:
  /// **'ارتباط برقرار نشد، دوباره تلاش کنید'**
  String get voiceDictateRetry;

  /// No description provided for @voiceCapture.
  ///
  /// In fa, this message translates to:
  /// **'شروع ضبط'**
  String get voiceCapture;

  /// No description provided for @voiceFinish.
  ///
  /// In fa, this message translates to:
  /// **'تمام'**
  String get voiceFinish;

  /// No description provided for @voiceTranscribing.
  ///
  /// In fa, this message translates to:
  /// **'در حال تبدیل صدا به متن'**
  String get voiceTranscribing;

  /// No description provided for @modelNotAllowed.
  ///
  /// In fa, this message translates to:
  /// **'این مدل در پلن این کسب‌وکار پشتیبانی نمی‌شود.'**
  String get modelNotAllowed;

  /// No description provided for @dismissError.
  ///
  /// In fa, this message translates to:
  /// **'بستن خطا'**
  String get dismissError;

  /// No description provided for @modeLabel.
  ///
  /// In fa, this message translates to:
  /// **'مود کاری'**
  String get modeLabel;

  /// No description provided for @modeAnalyze.
  ///
  /// In fa, this message translates to:
  /// **'تحلیل'**
  String get modeAnalyze;

  /// No description provided for @modeAnalyzeHint.
  ///
  /// In fa, this message translates to:
  /// **'فقط خواندن و تحلیل، بدون تغییر در سیستم'**
  String get modeAnalyzeHint;

  /// No description provided for @modeConfirm.
  ///
  /// In fa, this message translates to:
  /// **'اجرا با تأیید'**
  String get modeConfirm;

  /// No description provided for @modeConfirmHint.
  ///
  /// In fa, this message translates to:
  /// **'هر تغییر پیش از اجرا تأیید شما را می‌خواهد'**
  String get modeConfirmHint;

  /// No description provided for @modeAutomatic.
  ///
  /// In fa, this message translates to:
  /// **'خودکار'**
  String get modeAutomatic;

  /// No description provided for @modeAutomaticHint.
  ///
  /// In fa, this message translates to:
  /// **'تغییرهای معمولی مستقیم انجام می‌شوند؛ عملیات پرریسک تأیید می‌خواهند'**
  String get modeAutomaticHint;

  /// No description provided for @modeSovereign.
  ///
  /// In fa, this message translates to:
  /// **'خودمختار'**
  String get modeSovereign;

  /// No description provided for @modeSovereignHint.
  ///
  /// In fa, this message translates to:
  /// **'همهٔ تغییرهای مجاز مستقیم انجام می‌شوند و تأییدی نمی‌خواهند'**
  String get modeSovereignHint;

  /// No description provided for @voiceClose.
  ///
  /// In fa, this message translates to:
  /// **'بستن'**
  String get voiceClose;

  /// No description provided for @groupToday.
  ///
  /// In fa, this message translates to:
  /// **'امروز'**
  String get groupToday;

  /// No description provided for @groupYesterday.
  ///
  /// In fa, this message translates to:
  /// **'دیروز'**
  String get groupYesterday;

  /// No description provided for @groupWeek.
  ///
  /// In fa, this message translates to:
  /// **'این هفته'**
  String get groupWeek;

  /// No description provided for @groupOlder.
  ///
  /// In fa, this message translates to:
  /// **'قدیمی‌تر'**
  String get groupOlder;

  /// No description provided for @deleteChat.
  ///
  /// In fa, this message translates to:
  /// **'حذف گفتگو'**
  String get deleteChat;

  /// No description provided for @deleteChatConfirm.
  ///
  /// In fa, this message translates to:
  /// **'این گفتگو حذف شود؟'**
  String get deleteChatConfirm;

  /// No description provided for @approvalTitle.
  ///
  /// In fa, this message translates to:
  /// **'برای ادامه باید این کار تأیید شود.'**
  String get approvalTitle;

  /// No description provided for @approvalConfirm.
  ///
  /// In fa, this message translates to:
  /// **'تأیید'**
  String get approvalConfirm;

  /// No description provided for @workingLabel.
  ///
  /// In fa, this message translates to:
  /// **'در حال انجام'**
  String get workingLabel;

  /// No description provided for @reconnectingLabel.
  ///
  /// In fa, this message translates to:
  /// **'در حال اتصال مجدد…'**
  String get reconnectingLabel;

  /// No description provided for @runKeepAliveBody.
  ///
  /// In fa, this message translates to:
  /// **'گفتگو در حال انجام است'**
  String get runKeepAliveBody;

  /// No description provided for @enterToSend.
  ///
  /// In fa, this message translates to:
  /// **'Enter پیام را بفرستد'**
  String get enterToSend;

  /// No description provided for @enterToSendHint.
  ///
  /// In fa, this message translates to:
  /// **'اگر خاموش باشد، Enter خط تازه می‌سازد.'**
  String get enterToSendHint;

  /// No description provided for @webSearchEnabled.
  ///
  /// In fa, this message translates to:
  /// **'جستجوی اینترنت'**
  String get webSearchEnabled;

  /// No description provided for @webSearchEnabledHint.
  ///
  /// In fa, this message translates to:
  /// **'دستیار می‌تواند برای اطلاعات تازه در وب جستجو کند. پیش‌فرض روشن است.'**
  String get webSearchEnabledHint;

  /// No description provided for @busySendLabel.
  ///
  /// In fa, this message translates to:
  /// **'ارسال هنگام کار دستیار'**
  String get busySendLabel;

  /// No description provided for @busySendHint.
  ///
  /// In fa, this message translates to:
  /// **'وقتی پاسخ هنوز تمام نشده، پیام تازه چه شود.'**
  String get busySendHint;

  /// No description provided for @busySendQueue.
  ///
  /// In fa, this message translates to:
  /// **'صف'**
  String get busySendQueue;

  /// No description provided for @busySendQueueHint.
  ///
  /// In fa, this message translates to:
  /// **'بعد از پایان کار فعلی، پیام تازه فرستاده شود.'**
  String get busySendQueueHint;

  /// No description provided for @busySendSteer.
  ///
  /// In fa, this message translates to:
  /// **'ارسال وسط کار'**
  String get busySendSteer;

  /// No description provided for @busySendSteerHint.
  ///
  /// In fa, this message translates to:
  /// **'متن همین حالا به کار جاری برسد. پیوست در صف می‌ماند.'**
  String get busySendSteerHint;

  /// No description provided for @queuedLabel.
  ///
  /// In fa, this message translates to:
  /// **'در صف'**
  String get queuedLabel;

  /// No description provided for @suggestToday.
  ///
  /// In fa, this message translates to:
  /// **'وضعیت امروز'**
  String get suggestToday;

  /// No description provided for @suggestTodayPrompt.
  ///
  /// In fa, this message translates to:
  /// **'وضعیت امروز این کسب‌وکار را کوتاه بگو.'**
  String get suggestTodayPrompt;

  /// No description provided for @suggestBalances.
  ///
  /// In fa, this message translates to:
  /// **'مانده‌ها'**
  String get suggestBalances;

  /// No description provided for @suggestBalancesPrompt.
  ///
  /// In fa, this message translates to:
  /// **'چه کسانی ماندهٔ باز دارند؟'**
  String get suggestBalancesPrompt;

  /// No description provided for @suggestNext.
  ///
  /// In fa, this message translates to:
  /// **'کار بعدی'**
  String get suggestNext;

  /// No description provided for @suggestNextPrompt.
  ///
  /// In fa, this message translates to:
  /// **'مهم‌ترین کار امروز چیست؟'**
  String get suggestNextPrompt;

  /// No description provided for @retryLabel.
  ///
  /// In fa, this message translates to:
  /// **'دوباره'**
  String get retryLabel;

  /// No description provided for @openMenu.
  ///
  /// In fa, this message translates to:
  /// **'منو'**
  String get openMenu;

  /// No description provided for @packageTitle.
  ///
  /// In fa, this message translates to:
  /// **'ارتقا پلن هوش مصنوعی'**
  String get packageTitle;

  /// No description provided for @packageBody.
  ///
  /// In fa, this message translates to:
  /// **'پلن رایگان بدون فعال‌سازی در دسترس است. خرید پلن برای حساب کاربری شماست و روی همه کسب‌وکارها اعمال می‌شود. پرداخت مستقل از کیف پول کسب‌وکار است.'**
  String get packageBody;

  /// No description provided for @packageWallet.
  ///
  /// In fa, this message translates to:
  /// **'موجودی کیف پول'**
  String get packageWallet;

  /// No description provided for @packageMonthly.
  ///
  /// In fa, this message translates to:
  /// **'ماهانه'**
  String get packageMonthly;

  /// No description provided for @packageYearly.
  ///
  /// In fa, this message translates to:
  /// **'سالانه'**
  String get packageYearly;

  /// No description provided for @packagePerMonth.
  ///
  /// In fa, this message translates to:
  /// **'در ماه'**
  String get packagePerMonth;

  /// No description provided for @packagePerYear.
  ///
  /// In fa, this message translates to:
  /// **'در سال'**
  String get packagePerYear;

  /// No description provided for @packageToman.
  ///
  /// In fa, this message translates to:
  /// **'تومان'**
  String get packageToman;

  /// No description provided for @packageFree.
  ///
  /// In fa, this message translates to:
  /// **'رایگان'**
  String get packageFree;

  /// No description provided for @packageBuy.
  ///
  /// In fa, this message translates to:
  /// **'خرید و فعال‌سازی'**
  String get packageBuy;

  /// No description provided for @packageBuying.
  ///
  /// In fa, this message translates to:
  /// **'در حال خرید'**
  String get packageBuying;

  /// No description provided for @packagePaymentPending.
  ///
  /// In fa, this message translates to:
  /// **'پرداخت را در صفحهٔ بانک تمام کنید. با برگشت به آیون، خرید پکیج کامل می‌شود.'**
  String get packagePaymentPending;

  /// No description provided for @packageOpenPayment.
  ///
  /// In fa, this message translates to:
  /// **'رفتن به درگاه'**
  String get packageOpenPayment;

  /// No description provided for @packagePaid.
  ///
  /// In fa, this message translates to:
  /// **'پرداخت را انجام دادم'**
  String get packagePaid;

  /// No description provided for @packagePaymentNotConfirmed.
  ///
  /// In fa, this message translates to:
  /// **'هنوز پرداخت تأیید نشده است. اگر مبلغ کم شده، کمی بعد دوباره بررسی کنید.'**
  String get packagePaymentNotConfirmed;

  /// No description provided for @packageNoGateway.
  ///
  /// In fa, this message translates to:
  /// **'درگاه پرداخت فعالی برای خرید پلن نیست.'**
  String get packageNoGateway;

  /// No description provided for @planUsageTitle.
  ///
  /// In fa, this message translates to:
  /// **'پلن و مصرف'**
  String get planUsageTitle;

  /// No description provided for @planUsageDaily.
  ///
  /// In fa, this message translates to:
  /// **'روزانه'**
  String get planUsageDaily;

  /// No description provided for @planUsageWeekly.
  ///
  /// In fa, this message translates to:
  /// **'هفتگی'**
  String get planUsageWeekly;

  /// No description provided for @planUsageMonthly.
  ///
  /// In fa, this message translates to:
  /// **'ماهانه'**
  String get planUsageMonthly;

  /// No description provided for @planUsageCredits.
  ///
  /// In fa, this message translates to:
  /// **'کردیت'**
  String get planUsageCredits;

  /// No description provided for @planUsageReset.
  ///
  /// In fa, this message translates to:
  /// **'بازنشانی'**
  String get planUsageReset;

  /// No description provided for @planUsageUpgrade.
  ///
  /// In fa, this message translates to:
  /// **'خرید یا ارتقا پلن'**
  String get planUsageUpgrade;

  /// No description provided for @upgradeForHigherUsage.
  ///
  /// In fa, this message translates to:
  /// **'برای مصرف بیشتر، پلن را ارتقا دهید'**
  String get upgradeForHigherUsage;

  /// No description provided for @upgradeForHigherUsageBody.
  ///
  /// In fa, this message translates to:
  /// **'الان روی پلن پایه هستید. با ارتقا، سقف روزانه، هفتگی و ماهانه بیشتر می‌شود.'**
  String get upgradeForHigherUsageBody;

  /// No description provided for @upgradeNow.
  ///
  /// In fa, this message translates to:
  /// **'ارتقا پلن'**
  String get upgradeNow;

  /// No description provided for @upgradeNearLimit.
  ///
  /// In fa, this message translates to:
  /// **'به سقف مصرف پلن پایه نزدیک شده‌اید. برای مصرف بیشتر ارتقا دهید.'**
  String get upgradeNearLimit;

  /// No description provided for @upgradeQuotaReached.
  ///
  /// In fa, this message translates to:
  /// **'سقف مصرف پلن پایه پر شده است. برای ادامه، پلن را ارتقا دهید.'**
  String get upgradeQuotaReached;

  /// No description provided for @packageEmpty.
  ///
  /// In fa, this message translates to:
  /// **'الان پلنی برای خرید نیست.'**
  String get packageEmpty;

  /// No description provided for @attachFile.
  ///
  /// In fa, this message translates to:
  /// **'پیوست فایل'**
  String get attachFile;

  /// No description provided for @takePhoto.
  ///
  /// In fa, this message translates to:
  /// **'گرفتن عکس'**
  String get takePhoto;

  /// No description provided for @cameraClose.
  ///
  /// In fa, this message translates to:
  /// **'بستن دوربین'**
  String get cameraClose;

  /// No description provided for @cameraShutter.
  ///
  /// In fa, this message translates to:
  /// **'عکس گرفتن'**
  String get cameraShutter;

  /// No description provided for @cameraSwitch.
  ///
  /// In fa, this message translates to:
  /// **'تعویض دوربین جلو و عقب'**
  String get cameraSwitch;

  /// No description provided for @cameraFlashOn.
  ///
  /// In fa, this message translates to:
  /// **'روشن کردن فلش'**
  String get cameraFlashOn;

  /// No description provided for @cameraFlashOff.
  ///
  /// In fa, this message translates to:
  /// **'خاموش کردن فلش'**
  String get cameraFlashOff;

  /// No description provided for @cameraFlashUnavailable.
  ///
  /// In fa, this message translates to:
  /// **'فلش این دوربین در دسترس نیست'**
  String get cameraFlashUnavailable;

  /// No description provided for @cameraConfirmPhoto.
  ///
  /// In fa, this message translates to:
  /// **'تأیید عکس'**
  String get cameraConfirmPhoto;

  /// No description provided for @cameraRejectPhoto.
  ///
  /// In fa, this message translates to:
  /// **'رد عکس'**
  String get cameraRejectPhoto;

  /// No description provided for @takeAnotherPhotoTitle.
  ///
  /// In fa, this message translates to:
  /// **'عکس دیگری هم می‌گیرید؟'**
  String get takeAnotherPhotoTitle;

  /// No description provided for @takeAnotherPhotoBody.
  ///
  /// In fa, this message translates to:
  /// **'می‌توانید چند عکس را پشت‌سرهم پیوست کنید.'**
  String get takeAnotherPhotoBody;

  /// No description provided for @takeAnotherPhotoYes.
  ///
  /// In fa, this message translates to:
  /// **'عکس بعدی'**
  String get takeAnotherPhotoYes;

  /// No description provided for @takeAnotherPhotoNo.
  ///
  /// In fa, this message translates to:
  /// **'تمام'**
  String get takeAnotherPhotoNo;

  /// No description provided for @cameraPermissionDenied.
  ///
  /// In fa, this message translates to:
  /// **'دسترسی به دوربین داده نشد. مجوز دوربین را در تنظیمات دستگاه بررسی کنید.'**
  String get cameraPermissionDenied;

  /// No description provided for @cameraNotFound.
  ///
  /// In fa, this message translates to:
  /// **'دوربینی پیدا نشد.'**
  String get cameraNotFound;

  /// No description provided for @cameraUnavailable.
  ///
  /// In fa, this message translates to:
  /// **'دوربین در دسترس نیست. برنامه‌های دیگری را که از آن استفاده می‌کنند ببندید و دوباره تلاش کنید.'**
  String get cameraUnavailable;

  /// No description provided for @cameraCaptureFailed.
  ///
  /// In fa, this message translates to:
  /// **'گرفتن عکس انجام نشد. دوباره تلاش کنید.'**
  String get cameraCaptureFailed;

  /// No description provided for @cameraTooManyAttachments.
  ///
  /// In fa, this message translates to:
  /// **'سقف پیوست این گفتگو پر است.'**
  String get cameraTooManyAttachments;

  /// No description provided for @uploadingFile.
  ///
  /// In fa, this message translates to:
  /// **'در حال آپلود {name}'**
  String uploadingFile(String name);

  /// No description provided for @removeAttachment.
  ///
  /// In fa, this message translates to:
  /// **'حذف پیوست'**
  String get removeAttachment;

  /// No description provided for @attachmentFailed.
  ///
  /// In fa, this message translates to:
  /// **'آپلود فایل انجام نشد.'**
  String get attachmentFailed;

  /// No description provided for @downloadFile.
  ///
  /// In fa, this message translates to:
  /// **'دانلود فایل'**
  String get downloadFile;

  /// No description provided for @emptyFile.
  ///
  /// In fa, this message translates to:
  /// **'فایل خالی است یا قابل خواندن نیست.'**
  String get emptyFile;

  /// No description provided for @reviewAttachments.
  ///
  /// In fa, this message translates to:
  /// **'پیوست‌های این پیام را بررسی کن.'**
  String get reviewAttachments;

  /// No description provided for @subagentLabel.
  ///
  /// In fa, this message translates to:
  /// **'کار فرعی'**
  String get subagentLabel;

  /// No description provided for @subagentActive.
  ///
  /// In fa, this message translates to:
  /// **'در حال انجام'**
  String get subagentActive;

  /// No description provided for @subagentDone.
  ///
  /// In fa, this message translates to:
  /// **'تمام شد'**
  String get subagentDone;

  /// No description provided for @subagentError.
  ///
  /// In fa, this message translates to:
  /// **'ناموفق'**
  String get subagentError;

  /// No description provided for @messengerLinkPromptTitle.
  ///
  /// In fa, this message translates to:
  /// **'اتصال به تلگرام یا بله'**
  String get messengerLinkPromptTitle;

  /// No description provided for @messengerLinkPromptMessage.
  ///
  /// In fa, this message translates to:
  /// **'حساب شما هنوز به ربات وصل نشده است. تلگرام یا بله را وصل کنید تا اعلان‌ها و دستیار آنجا در دسترس باشد.'**
  String get messengerLinkPromptMessage;

  /// No description provided for @messengerLinkPromptLater.
  ///
  /// In fa, this message translates to:
  /// **'بعداً'**
  String get messengerLinkPromptLater;

  /// No description provided for @messengerLinkPromptDontShowAgain.
  ///
  /// In fa, this message translates to:
  /// **'دیگر نشان نده'**
  String get messengerLinkPromptDontShowAgain;

  /// No description provided for @messengerConnectTelegram.
  ///
  /// In fa, this message translates to:
  /// **'اتصال به تلگرام'**
  String get messengerConnectTelegram;

  /// No description provided for @messengerConnectBale.
  ///
  /// In fa, this message translates to:
  /// **'اتصال به بله'**
  String get messengerConnectBale;

  /// No description provided for @messengerTelegramLinkInstructions.
  ///
  /// In fa, this message translates to:
  /// **'ربات تلگرام را باز کنید یا این کد را اسکن کنید و دستور /start {token} را بفرستید.'**
  String messengerTelegramLinkInstructions(String token);

  /// No description provided for @messengerBaleLinkInstructions.
  ///
  /// In fa, this message translates to:
  /// **'ربات بله را باز کنید یا این کد را اسکن کنید و دستور /start {token} را بفرستید.'**
  String messengerBaleLinkInstructions(String token);

  /// No description provided for @messengerCopyLink.
  ///
  /// In fa, this message translates to:
  /// **'کپی لینک'**
  String get messengerCopyLink;

  /// No description provided for @messengerOpenBot.
  ///
  /// In fa, this message translates to:
  /// **'باز کردن ربات'**
  String get messengerOpenBot;

  /// No description provided for @messengerLinkWaiting.
  ///
  /// In fa, this message translates to:
  /// **'منتظر تکمیل اتصال…'**
  String get messengerLinkWaiting;

  /// No description provided for @messengerLinkExpired.
  ///
  /// In fa, this message translates to:
  /// **'لینک اتصال منقضی شد. لینک تازه بسازید.'**
  String get messengerLinkExpired;

  /// No description provided for @messengerLinkNewLink.
  ///
  /// In fa, this message translates to:
  /// **'ساخت لینک تازه'**
  String get messengerLinkNewLink;

  /// No description provided for @messengerLinkBack.
  ///
  /// In fa, this message translates to:
  /// **'بازگشت'**
  String get messengerLinkBack;

  /// No description provided for @messengerPromptSettingTitle.
  ///
  /// In fa, this message translates to:
  /// **'یادآوری اتصال تلگرام یا بله'**
  String get messengerPromptSettingTitle;

  /// No description provided for @messengerPromptSettingHint.
  ///
  /// In fa, this message translates to:
  /// **'اگر روشن باشد و حساب به هیچ پیام‌رسانی وصل نباشد، با هر بار باز شدن برنامه دیالوگ اتصال نشان داده می‌شود.'**
  String get messengerPromptSettingHint;

  /// No description provided for @messengerConnectionsTitle.
  ///
  /// In fa, this message translates to:
  /// **'اتصال به تلگرام و بله'**
  String get messengerConnectionsTitle;

  /// No description provided for @messengerTelegram.
  ///
  /// In fa, this message translates to:
  /// **'تلگرام'**
  String get messengerTelegram;

  /// No description provided for @messengerBale.
  ///
  /// In fa, this message translates to:
  /// **'بله'**
  String get messengerBale;

  /// No description provided for @messengerLinked.
  ///
  /// In fa, this message translates to:
  /// **'متصل'**
  String get messengerLinked;

  /// No description provided for @messengerNotLinked.
  ///
  /// In fa, this message translates to:
  /// **'وصل نشده'**
  String get messengerNotLinked;

  /// No description provided for @messengerDisconnect.
  ///
  /// In fa, this message translates to:
  /// **'قطع اتصال'**
  String get messengerDisconnect;

  /// No description provided for @messengerNotConfigured.
  ///
  /// In fa, this message translates to:
  /// **'ربات تلگرام یا بله روی سرور پیکربندی نشده است.'**
  String get messengerNotConfigured;

  /// No description provided for @messengerConnectFailed.
  ///
  /// In fa, this message translates to:
  /// **'اتصال انجام نشد.'**
  String get messengerConnectFailed;

  /// No description provided for @messengerDisconnectFailed.
  ///
  /// In fa, this message translates to:
  /// **'قطع اتصال انجام نشد.'**
  String get messengerDisconnectFailed;

  /// No description provided for @completionNotifyTitle.
  ///
  /// In fa, this message translates to:
  /// **'اطلاع پایان کار'**
  String get completionNotifyTitle;

  /// No description provided for @completionNotifyHint.
  ///
  /// In fa, this message translates to:
  /// **'اگر هنگام تمام شدن پاسخ روی آیون نباشید، از کانال‌های روشن خبر می‌دهیم.'**
  String get completionNotifyHint;

  /// No description provided for @completionNotifyTelegram.
  ///
  /// In fa, this message translates to:
  /// **'اطلاع در تلگرام'**
  String get completionNotifyTelegram;

  /// No description provided for @completionNotifyBale.
  ///
  /// In fa, this message translates to:
  /// **'اطلاع در بله'**
  String get completionNotifyBale;

  /// No description provided for @completionNotifyEmail.
  ///
  /// In fa, this message translates to:
  /// **'اطلاع در ایمیل'**
  String get completionNotifyEmail;

  /// No description provided for @completionNotifyNeedLink.
  ///
  /// In fa, this message translates to:
  /// **'اول این پیام‌رسان را وصل کنید.'**
  String get completionNotifyNeedLink;

  /// No description provided for @completionNotifyNeedEmail.
  ///
  /// In fa, this message translates to:
  /// **'برای ایمیل باید نشانی تأییدشده داشته باشید.'**
  String get completionNotifyNeedEmail;

  /// No description provided for @archiveLabel.
  ///
  /// In fa, this message translates to:
  /// **'آرشیو'**
  String get archiveLabel;

  /// No description provided for @archiveChat.
  ///
  /// In fa, this message translates to:
  /// **'آرشیو گفتگو'**
  String get archiveChat;

  /// No description provided for @unarchiveChat.
  ///
  /// In fa, this message translates to:
  /// **'خروج از آرشیو'**
  String get unarchiveChat;

  /// No description provided for @chatActions.
  ///
  /// In fa, this message translates to:
  /// **'کارهای گفتگو'**
  String get chatActions;

  /// No description provided for @updateTitle.
  ///
  /// In fa, this message translates to:
  /// **'به‌روزرسانی برنامه'**
  String get updateTitle;

  /// No description provided for @updateCurrentVersion.
  ///
  /// In fa, this message translates to:
  /// **'نسخهٔ فعلی: {version}'**
  String updateCurrentVersion(String version);

  /// No description provided for @updateCheck.
  ///
  /// In fa, this message translates to:
  /// **'بررسی به‌روزرسانی'**
  String get updateCheck;

  /// No description provided for @updateChecking.
  ///
  /// In fa, this message translates to:
  /// **'در حال بررسی'**
  String get updateChecking;

  /// No description provided for @updateAvailableTitle.
  ///
  /// In fa, this message translates to:
  /// **'نسخهٔ تازه آماده است'**
  String get updateAvailableTitle;

  /// No description provided for @updateAvailableMessage.
  ///
  /// In fa, this message translates to:
  /// **'نسخهٔ {remote} آماده است. نسخهٔ نصب‌شده {installed} است.'**
  String updateAvailableMessage(String remote, String installed);

  /// No description provided for @updateUpToDate.
  ///
  /// In fa, this message translates to:
  /// **'همین نسخه به‌روز است.'**
  String get updateUpToDate;

  /// No description provided for @updateCheckFailed.
  ///
  /// In fa, this message translates to:
  /// **'بررسی به‌روزرسانی انجام نشد.'**
  String get updateCheckFailed;

  /// No description provided for @updateDownloadAndInstall.
  ///
  /// In fa, this message translates to:
  /// **'دانلود و نصب'**
  String get updateDownloadAndInstall;

  /// No description provided for @updateLater.
  ///
  /// In fa, this message translates to:
  /// **'بعداً'**
  String get updateLater;

  /// No description provided for @updateDownloading.
  ///
  /// In fa, this message translates to:
  /// **'در حال دانلود به‌روزرسانی'**
  String get updateDownloading;

  /// No description provided for @updateDownloadCancelled.
  ///
  /// In fa, this message translates to:
  /// **'دانلود به‌روزرسانی لغو شد.'**
  String get updateDownloadCancelled;

  /// No description provided for @updateDownloadFailed.
  ///
  /// In fa, this message translates to:
  /// **'دانلود به‌روزرسانی انجام نشد: {error}'**
  String updateDownloadFailed(String error);

  /// No description provided for @updateInstallStarted.
  ///
  /// In fa, this message translates to:
  /// **'نصب‌کننده باز شد.'**
  String get updateInstallStarted;

  /// No description provided for @updateInstallFailed.
  ///
  /// In fa, this message translates to:
  /// **'نصب به‌روزرسانی انجام نشد: {error}'**
  String updateInstallFailed(String error);

  /// No description provided for @updatePermissionTitle.
  ///
  /// In fa, this message translates to:
  /// **'اجازهٔ نصب لازم است'**
  String get updatePermissionTitle;

  /// No description provided for @updatePermissionMessage.
  ///
  /// In fa, this message translates to:
  /// **'برای نصب نسخهٔ تازه، نصب از این منبع را در تنظیمات اندروید روشن کنید.'**
  String get updatePermissionMessage;

  /// No description provided for @updateOpenPermissionSettings.
  ///
  /// In fa, this message translates to:
  /// **'باز کردن تنظیمات'**
  String get updateOpenPermissionSettings;

  /// No description provided for @updateChangelogTitle.
  ///
  /// In fa, this message translates to:
  /// **'تغییرها'**
  String get updateChangelogTitle;

  /// No description provided for @updateUnsupported.
  ///
  /// In fa, this message translates to:
  /// **'به‌روزرسانی از داخل برنامه روی این دستگاه پشتیبانی نمی‌شود.'**
  String get updateUnsupported;

  /// No description provided for @updatePackageSize.
  ///
  /// In fa, this message translates to:
  /// **'حجم فایل: {size}'**
  String updatePackageSize(String size);

  /// No description provided for @updateAutoCheck.
  ///
  /// In fa, this message translates to:
  /// **'با هر بار باز شدن برنامه، نسخهٔ تازه را بررسی کن.'**
  String get updateAutoCheck;

  /// No description provided for @quotaReachedTitle.
  ///
  /// In fa, this message translates to:
  /// **'سهمیه تمام شده است'**
  String get quotaReachedTitle;

  /// No description provided for @quotaReachedBody.
  ///
  /// In fa, this message translates to:
  /// **'سهمیه {window} این پلن پر شده و تا ریست محدودیت نمی‌توان پیام فرستاد یا گفتگوی صوتی شروع کرد.'**
  String quotaReachedBody(String window);

  /// No description provided for @quotaWindowDaily.
  ///
  /// In fa, this message translates to:
  /// **'روزانه'**
  String get quotaWindowDaily;

  /// No description provided for @quotaWindowWeekly.
  ///
  /// In fa, this message translates to:
  /// **'هفتگی'**
  String get quotaWindowWeekly;

  /// No description provided for @quotaWindowMonthly.
  ///
  /// In fa, this message translates to:
  /// **'ماهانه'**
  String get quotaWindowMonthly;

  /// No description provided for @quotaResetSoon.
  ///
  /// In fa, this message translates to:
  /// **'محدودیت به‌زودی ریست می‌شود.'**
  String get quotaResetSoon;

  /// No description provided for @quotaResetIn.
  ///
  /// In fa, this message translates to:
  /// **'ریست محدودیت {when} دیگر'**
  String quotaResetIn(String when);

  /// No description provided for @quotaResetDaysHoursMinutes.
  ///
  /// In fa, this message translates to:
  /// **'{days} روز و {hours} ساعت و {minutes} دقیقه'**
  String quotaResetDaysHoursMinutes(int days, int hours, int minutes);

  /// No description provided for @quotaResetHoursMinutes.
  ///
  /// In fa, this message translates to:
  /// **'{hours} ساعت و {minutes} دقیقه'**
  String quotaResetHoursMinutes(int hours, int minutes);

  /// No description provided for @quotaResetMinutes.
  ///
  /// In fa, this message translates to:
  /// **'{minutes} دقیقه'**
  String quotaResetMinutes(int minutes);

  /// No description provided for @createBusinessTitle.
  ///
  /// In fa, this message translates to:
  /// **'ایجاد کسب‌وکار'**
  String get createBusinessTitle;

  /// No description provided for @createBusinessBody.
  ///
  /// In fa, this message translates to:
  /// **'آیون روی یک کسب‌وکار آرک کار می‌کند. یکی بسازید تا گفتگو شروع شود.'**
  String get createBusinessBody;

  /// No description provided for @createBusinessManual.
  ///
  /// In fa, this message translates to:
  /// **'ایجاد دستی'**
  String get createBusinessManual;

  /// No description provided for @createBusinessAi.
  ///
  /// In fa, this message translates to:
  /// **'ساخت با هوش مصنوعی'**
  String get createBusinessAi;

  /// No description provided for @createBusinessAiHint.
  ///
  /// In fa, this message translates to:
  /// **'مثلاً بگویید فروشگاه پوشاک گل‌پوش در تهران.'**
  String get createBusinessAiHint;

  /// No description provided for @createBusinessName.
  ///
  /// In fa, this message translates to:
  /// **'نام کسب‌وکار'**
  String get createBusinessName;

  /// No description provided for @createBusinessType.
  ///
  /// In fa, this message translates to:
  /// **'نوع'**
  String get createBusinessType;

  /// No description provided for @createBusinessField.
  ///
  /// In fa, this message translates to:
  /// **'زمینه'**
  String get createBusinessField;

  /// No description provided for @createBusinessSubmit.
  ///
  /// In fa, this message translates to:
  /// **'ایجاد'**
  String get createBusinessSubmit;

  /// No description provided for @createBusinessAiSubmit.
  ///
  /// In fa, this message translates to:
  /// **'بساز'**
  String get createBusinessAiSubmit;

  /// No description provided for @businessTypeStore.
  ///
  /// In fa, this message translates to:
  /// **'فروشگاه'**
  String get businessTypeStore;

  /// No description provided for @businessTypeShop.
  ///
  /// In fa, this message translates to:
  /// **'مغازه'**
  String get businessTypeShop;

  /// No description provided for @businessTypeCompany.
  ///
  /// In fa, this message translates to:
  /// **'شرکت'**
  String get businessTypeCompany;

  /// No description provided for @businessTypeInstitute.
  ///
  /// In fa, this message translates to:
  /// **'موسسه'**
  String get businessTypeInstitute;

  /// No description provided for @businessTypeClub.
  ///
  /// In fa, this message translates to:
  /// **'باشگاه'**
  String get businessTypeClub;

  /// No description provided for @businessTypeUnion.
  ///
  /// In fa, this message translates to:
  /// **'اتحادیه'**
  String get businessTypeUnion;

  /// No description provided for @businessTypeIndividual.
  ///
  /// In fa, this message translates to:
  /// **'شخصی'**
  String get businessTypeIndividual;

  /// No description provided for @businessFieldCommercial.
  ///
  /// In fa, this message translates to:
  /// **'بازرگانی'**
  String get businessFieldCommercial;

  /// No description provided for @businessFieldManufacturing.
  ///
  /// In fa, this message translates to:
  /// **'تولیدی'**
  String get businessFieldManufacturing;

  /// No description provided for @businessFieldService.
  ///
  /// In fa, this message translates to:
  /// **'خدماتی'**
  String get businessFieldService;

  /// No description provided for @businessFieldOther.
  ///
  /// In fa, this message translates to:
  /// **'سایر'**
  String get businessFieldOther;
}

class _AppLocalizationsDelegate
    extends LocalizationsDelegate<AppLocalizations> {
  const _AppLocalizationsDelegate();

  @override
  Future<AppLocalizations> load(Locale locale) {
    return SynchronousFuture<AppLocalizations>(lookupAppLocalizations(locale));
  }

  @override
  bool isSupported(Locale locale) =>
      <String>['en', 'fa'].contains(locale.languageCode);

  @override
  bool shouldReload(_AppLocalizationsDelegate old) => false;
}

AppLocalizations lookupAppLocalizations(Locale locale) {
  // Lookup logic when only language code is specified.
  switch (locale.languageCode) {
    case 'en':
      return AppLocalizationsEn();
    case 'fa':
      return AppLocalizationsFa();
  }

  throw FlutterError(
    'AppLocalizations.delegate failed to load unsupported locale "$locale". This is likely '
    'an issue with the localizations generation tool. Please file an issue '
    'on GitHub with a reproducible sample app and the gen-l10n configuration '
    'that was used.',
  );
}
