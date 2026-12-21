// ignore: unused_import
import 'package:intl/intl.dart' as intl;

import 'app_localizations.dart';

// ignore_for_file: type=lint

/// The translations for Persian (`fa`).
class AppLocalizationsFa extends AppLocalizations {
  AppLocalizationsFa([String locale = 'fa']) : super(locale);

  @override
  String get appTitle => 'آیون';

  @override
  String get homeMessage =>
      'آیون روی آرک ساخته می‌شود. زبان برنامه را از همین‌جا عوض کنید.';

  @override
  String get languageName => 'فارسی';

  @override
  String get welcomeTitle => 'خوش آمدید';

  @override
  String get welcomeSubtitle => 'با حساب حسابیکس آرک وارد شوید.';

  @override
  String get registerTitle => 'ساخت حساب';

  @override
  String get registerSubtitle => 'یک حساب آرک برای آیون بسازید.';

  @override
  String get forgotTitle => 'بازیابی رمز';

  @override
  String get forgotSubtitle => 'ایمیل یا شماره موبایل را بنویسید.';

  @override
  String get otpTitle => 'کد ورود';

  @override
  String get otpSubtitle => 'کد شش‌رقمی را وارد کنید.';

  @override
  String get newPasswordTitle => 'رمز تازه';

  @override
  String get newPasswordSubtitle => 'رمزی بگذارید که یادتان بماند.';

  @override
  String get identifierLabel => 'ایمیل یا موبایل';

  @override
  String get passwordLabel => 'رمز عبور';

  @override
  String get newPasswordLabel => 'رمز تازه';

  @override
  String get confirmPasswordLabel => 'تکرار رمز';

  @override
  String get firstNameLabel => 'نام';

  @override
  String get lastNameLabel => 'نام خانوادگی';

  @override
  String get captchaLabel => 'کد تصویر';

  @override
  String get usePassword => 'رمز عبور';

  @override
  String get useOtp => 'کد یک‌بارمصرف';

  @override
  String get continueLabel => 'ادامه';

  @override
  String get createAccount => 'عضویت';

  @override
  String get signIn => 'ورود';

  @override
  String get forgotPassword => 'رمز را فراموش کرده‌اید؟';

  @override
  String get noAccountPrompt => 'حساب ندارید؟';

  @override
  String get hasAccountPrompt => 'حساب دارید؟';

  @override
  String get signOut => 'خروج';

  @override
  String signedInGreeting(String name) {
    return 'سلام، $name';
  }

  @override
  String get channelEmailHint => 'کد به ایمیل می‌آید.';

  @override
  String get channelSmsHint => 'کد با پیامک می‌آید.';

  @override
  String get otpUnavailable => 'ورود با کد الان فعال نیست.';

  @override
  String get resetMailSent =>
      'اگر این شناسه در آرک باشد، پیام بازیابی فرستاده می‌شود.';

  @override
  String get passwordChanged => 'رمز عوض شد. حالا با رمز تازه وارد شوید.';

  @override
  String get backLabel => 'بازگشت';

  @override
  String get resendCode => 'ارسال دوباره';

  @override
  String get refreshCaptcha => 'تصویر تازه';

  @override
  String get errorRequired => 'این را پر کنید.';

  @override
  String get errorPasswordShort => 'رمز باید حداقل ۸ کاراکتر باشد.';

  @override
  String get errorPasswordMismatch => 'تکرار رمز یکسان نیست.';

  @override
  String get errorCodeLength => 'کد باید ۶ رقم باشد.';

  @override
  String get errorCaptcha => 'کد تصویر درست نیست.';

  @override
  String get errorCredentials => 'ایمیل، موبایل یا رمز درست نیست.';

  @override
  String get errorIdentifier => 'ایمیل یا موبایل درست نیست.';

  @override
  String get errorDisabled => 'این حساب غیرفعال است.';

  @override
  String get errorRegistrationClosed => 'عضویت الان بسته است.';

  @override
  String get errorEmailInUse => 'این ایمیل قبلاً ثبت شده.';

  @override
  String get errorMobileInUse => 'این شماره قبلاً ثبت شده.';

  @override
  String get errorOtp => 'کد درست نیست یا منقضی شده.';

  @override
  String get errorToken => 'این کد دیگر معتبر نیست.';

  @override
  String get errorChannel => 'ارسال کد از این راه ممکن نیست.';

  @override
  String get errorRateLimit =>
      'درخواست‌ها زیاد شده. کمی بعد دوباره امتحان کنید.';

  @override
  String get errorNetwork => 'اتصال به آرک برقرار نشد.';

  @override
  String get errorGeneric => 'انجام نشد. دوباره امتحان کنید.';

  @override
  String get settingsTitle => 'تنظیمات';

  @override
  String get settingsGeneral => 'عمومی';

  @override
  String get settingsAccount => 'حساب';

  @override
  String get settingsConversation => 'گفتگو';

  @override
  String get languageLabel => 'زبان';

  @override
  String get appearanceLabel => 'ظاهر';

  @override
  String get themeSystem => 'سیستم';

  @override
  String get themeLight => 'روشن';

  @override
  String get themeDark => 'تاریک';

  @override
  String get newChat => 'گفتگوی تازه';

  @override
  String get businessesLabel => 'کسب‌وکار';

  @override
  String get recentsLabel => 'اخیر';

  @override
  String get searchChats => 'جستجو';

  @override
  String get searchHint => 'نام گفتگو';

  @override
  String get emptyChats => 'هنوز گفتگویی نیست';

  @override
  String get nothingFound => 'چیزی پیدا نشد';

  @override
  String get noBusinessTitle => 'هنوز کسب‌وکاری ندارید';

  @override
  String get noBusinessBody =>
      'آیون روی یک کسب‌وکار آرک کار می‌کند. وقتی کسب‌وکاری به این حساب وصل باشد، گفتگو از همین‌جا شروع می‌شود.';

  @override
  String get startTitle => 'از کجا شروع کنیم؟';

  @override
  String get composerHint => 'بنویسید یا ‎/goal هدف را بنویسید';

  @override
  String get todosTitle => 'برنامه کار';

  @override
  String get questionTitle => 'پرسش دستیار';

  @override
  String get questionAnswerHint => 'پاسخ را بنویسید';

  @override
  String get skillsTitle => 'مهارت‌ها';

  @override
  String get skillsHint => 'مهارت‌های روشن در پاسخ دستیار استفاده می‌شوند.';

  @override
  String get skillsInstalled => 'نصب‌شده';

  @override
  String get skillsMarketplace => 'بازار مهارت';

  @override
  String get skillsEmpty => 'هنوز مهارتی نصب نشده است.';

  @override
  String get skillsInstall => 'نصب';

  @override
  String get skillsInstalledBadge => 'نصب شده';

  @override
  String get skillsLoadFailed => 'مهارت‌ها بارگذاری نشد.';

  @override
  String get skillsOpen => 'مدیریت مهارت‌ها';

  @override
  String get memoryTitle => 'حافظه دستیار';

  @override
  String get memoryHint => 'دستورهای همیشگی و چیزهایی که دستیار یاد گرفته است.';

  @override
  String get memoryInstructionsHint => 'مثلاً همیشه مبالغ را به تومان بگو.';

  @override
  String get memorySave => 'ذخیره';

  @override
  String get memoryClear => 'پاک کردن حافظه';

  @override
  String get memoryLearned => 'یادگرفته‌ها';

  @override
  String get memoryEmpty => 'مورد یادگرفته‌ای نیست.';

  @override
  String get memoryDeleteItem => 'حذف';

  @override
  String get memoryLoadFailed => 'حافظه بارگذاری نشد.';

  @override
  String get memoryOpen => 'مشاهده حافظه';

  @override
  String get sendLabel => 'ارسال';

  @override
  String get stopLabel => 'توقف';

  @override
  String get voiceLive => 'گفتگوی صوتی';

  @override
  String get voiceDictate => 'دیکته';

  @override
  String get voiceStopDictate => 'توقف دیکته';

  @override
  String get voiceUnavailable => 'میکروفون باز نشد.';

  @override
  String get voiceMicDenied =>
      'برای گفتگوی صوتی باید دسترسی میکروفون را بدهید.';

  @override
  String get voiceConnecting => 'در حال وصل شدن';

  @override
  String get voiceListening => 'در حال شنیدن';

  @override
  String get voiceThinking => 'در حال فکر کردن';

  @override
  String get voiceSpeaking => 'در حال گفتن';

  @override
  String get voiceDictateHint =>
      'میکروفون را بزنید و حرف بزنید. متن همان‌جا داخل پیام می‌نشیند.';

  @override
  String get voiceDictateConnecting => 'در حال اتصال…';

  @override
  String get voiceSpeakNow => 'اکنون صحبت کنید';

  @override
  String get voiceDictateRetry => 'ارتباط برقرار نشد، دوباره تلاش کنید';

  @override
  String get voiceCapture => 'شروع ضبط';

  @override
  String get voiceFinish => 'تمام';

  @override
  String get voiceTranscribing => 'در حال تبدیل صدا به متن';

  @override
  String get modelNotAllowed => 'این مدل در پلن این کسب‌وکار پشتیبانی نمی‌شود.';

  @override
  String get dismissError => 'بستن خطا';

  @override
  String get modeLabel => 'مود کاری';

  @override
  String get modeAnalyze => 'تحلیل';

  @override
  String get modeAnalyzeHint => 'فقط خواندن و تحلیل، بدون تغییر در سیستم';

  @override
  String get modeConfirm => 'اجرا با تأیید';

  @override
  String get modeConfirmHint => 'هر تغییر پیش از اجرا تأیید شما را می‌خواهد';

  @override
  String get modeAutomatic => 'خودکار';

  @override
  String get modeAutomaticHint =>
      'تغییرهای معمولی مستقیم انجام می‌شوند؛ عملیات پرریسک تأیید می‌خواهند';

  @override
  String get modeSovereign => 'خودمختار';

  @override
  String get modeSovereignHint =>
      'همهٔ تغییرهای مجاز مستقیم انجام می‌شوند و تأییدی نمی‌خواهند';

  @override
  String get voiceClose => 'بستن';

  @override
  String get groupToday => 'امروز';

  @override
  String get groupYesterday => 'دیروز';

  @override
  String get groupWeek => 'این هفته';

  @override
  String get groupOlder => 'قدیمی‌تر';

  @override
  String get deleteChat => 'حذف گفتگو';

  @override
  String get deleteChatConfirm => 'این گفتگو حذف شود؟';

  @override
  String get approvalTitle => 'برای ادامه باید این کار تأیید شود.';

  @override
  String get approvalConfirm => 'تأیید';

  @override
  String get workingLabel => 'در حال انجام';

  @override
  String get reconnectingLabel => 'در حال اتصال مجدد…';

  @override
  String get runKeepAliveBody => 'گفتگو در حال انجام است';

  @override
  String get enterToSend => 'Enter پیام را بفرستد';

  @override
  String get enterToSendHint => 'اگر خاموش باشد، Enter خط تازه می‌سازد.';

  @override
  String get webSearchEnabled => 'جستجوی اینترنت';

  @override
  String get webSearchEnabledHint =>
      'دستیار می‌تواند برای اطلاعات تازه در وب جستجو کند. پیش‌فرض روشن است.';

  @override
  String get busySendLabel => 'ارسال هنگام کار دستیار';

  @override
  String get busySendHint => 'وقتی پاسخ هنوز تمام نشده، پیام تازه چه شود.';

  @override
  String get busySendQueue => 'صف';

  @override
  String get busySendQueueHint =>
      'بعد از پایان کار فعلی، پیام تازه فرستاده شود.';

  @override
  String get busySendSteer => 'ارسال وسط کار';

  @override
  String get busySendSteerHint =>
      'متن همین حالا به کار جاری برسد. پیوست در صف می‌ماند.';

  @override
  String get queuedLabel => 'در صف';

  @override
  String get suggestToday => 'وضعیت امروز';

  @override
  String get suggestTodayPrompt => 'وضعیت امروز این کسب‌وکار را کوتاه بگو.';

  @override
  String get suggestBalances => 'مانده‌ها';

  @override
  String get suggestBalancesPrompt => 'چه کسانی ماندهٔ باز دارند؟';

  @override
  String get suggestNext => 'کار بعدی';

  @override
  String get suggestNextPrompt => 'مهم‌ترین کار امروز چیست؟';

  @override
  String get retryLabel => 'دوباره';

  @override
  String get openMenu => 'منو';

  @override
  String get packageTitle => 'ارتقا پلن هوش مصنوعی';

  @override
  String get packageBody =>
      'پلن رایگان بدون فعال‌سازی در دسترس است. خرید پلن برای حساب کاربری شماست و روی همه کسب‌وکارها اعمال می‌شود. پرداخت مستقل از کیف پول کسب‌وکار است.';

  @override
  String get packageWallet => 'موجودی کیف پول';

  @override
  String get packageMonthly => 'ماهانه';

  @override
  String get packageYearly => 'سالانه';

  @override
  String get packagePerMonth => 'در ماه';

  @override
  String get packagePerYear => 'در سال';

  @override
  String get packageToman => 'تومان';

  @override
  String get packageFree => 'رایگان';

  @override
  String get packageBuy => 'خرید و فعال‌سازی';

  @override
  String get packageBuying => 'در حال خرید';

  @override
  String get packagePaymentPending =>
      'پرداخت را در صفحهٔ بانک تمام کنید. با برگشت به آیون، خرید پکیج کامل می‌شود.';

  @override
  String get packageOpenPayment => 'رفتن به درگاه';

  @override
  String get packagePaid => 'پرداخت را انجام دادم';

  @override
  String get packagePaymentNotConfirmed =>
      'هنوز پرداخت تأیید نشده است. اگر مبلغ کم شده، کمی بعد دوباره بررسی کنید.';

  @override
  String get packageNoGateway => 'درگاه پرداخت فعالی برای خرید پلن نیست.';

  @override
  String get planUsageTitle => 'پلن و مصرف';

  @override
  String get planUsageDaily => 'روزانه';

  @override
  String get planUsageWeekly => 'هفتگی';

  @override
  String get planUsageMonthly => 'ماهانه';

  @override
  String get planUsageCredits => 'کردیت';

  @override
  String get planUsageReset => 'بازنشانی';

  @override
  String get planUsageUpgrade => 'خرید یا ارتقا پلن';

  @override
  String get upgradeForHigherUsage => 'برای مصرف بیشتر، پلن را ارتقا دهید';

  @override
  String get upgradeForHigherUsageBody =>
      'الان روی پلن پایه هستید. با ارتقا، سقف روزانه، هفتگی و ماهانه بیشتر می‌شود.';

  @override
  String get upgradeNow => 'ارتقا پلن';

  @override
  String get upgradeNearLimit =>
      'به سقف مصرف پلن پایه نزدیک شده‌اید. برای مصرف بیشتر ارتقا دهید.';

  @override
  String get upgradeQuotaReached =>
      'سقف مصرف پلن پایه پر شده است. برای ادامه، پلن را ارتقا دهید.';

  @override
  String get packageEmpty => 'الان پلنی برای خرید نیست.';

  @override
  String get attachFile => 'پیوست فایل';

  @override
  String get takePhoto => 'گرفتن عکس';

  @override
  String get cameraClose => 'بستن دوربین';

  @override
  String get cameraShutter => 'عکس گرفتن';

  @override
  String get cameraSwitch => 'تعویض دوربین جلو و عقب';

  @override
  String get cameraFlashOn => 'روشن کردن فلش';

  @override
  String get cameraFlashOff => 'خاموش کردن فلش';

  @override
  String get cameraFlashUnavailable => 'فلش این دوربین در دسترس نیست';

  @override
  String get cameraConfirmPhoto => 'تأیید عکس';

  @override
  String get cameraRejectPhoto => 'رد عکس';

  @override
  String get takeAnotherPhotoTitle => 'عکس دیگری هم می‌گیرید؟';

  @override
  String get takeAnotherPhotoBody =>
      'می‌توانید چند عکس را پشت‌سرهم پیوست کنید.';

  @override
  String get takeAnotherPhotoYes => 'عکس بعدی';

  @override
  String get takeAnotherPhotoNo => 'تمام';

  @override
  String get cameraPermissionDenied =>
      'دسترسی به دوربین داده نشد. مجوز دوربین را در تنظیمات دستگاه بررسی کنید.';

  @override
  String get cameraNotFound => 'دوربینی پیدا نشد.';

  @override
  String get cameraUnavailable =>
      'دوربین در دسترس نیست. برنامه‌های دیگری را که از آن استفاده می‌کنند ببندید و دوباره تلاش کنید.';

  @override
  String get cameraCaptureFailed => 'گرفتن عکس انجام نشد. دوباره تلاش کنید.';

  @override
  String get cameraTooManyAttachments => 'سقف پیوست این گفتگو پر است.';

  @override
  String uploadingFile(String name) {
    return 'در حال آپلود $name';
  }

  @override
  String get removeAttachment => 'حذف پیوست';

  @override
  String get attachmentFailed => 'آپلود فایل انجام نشد.';

  @override
  String get downloadFile => 'دانلود فایل';

  @override
  String get emptyFile => 'فایل خالی است یا قابل خواندن نیست.';

  @override
  String get reviewAttachments => 'پیوست‌های این پیام را بررسی کن.';

  @override
  String get subagentLabel => 'کار فرعی';

  @override
  String get subagentActive => 'در حال انجام';

  @override
  String get subagentDone => 'تمام شد';

  @override
  String get subagentError => 'ناموفق';

  @override
  String get messengerLinkPromptTitle => 'اتصال به تلگرام یا بله';

  @override
  String get messengerLinkPromptMessage =>
      'حساب شما هنوز به ربات وصل نشده است. تلگرام یا بله را وصل کنید تا اعلان‌ها و دستیار آنجا در دسترس باشد.';

  @override
  String get messengerLinkPromptLater => 'بعداً';

  @override
  String get messengerLinkPromptDontShowAgain => 'دیگر نشان نده';

  @override
  String get messengerConnectTelegram => 'اتصال به تلگرام';

  @override
  String get messengerConnectBale => 'اتصال به بله';

  @override
  String messengerTelegramLinkInstructions(String token) {
    return 'ربات تلگرام را باز کنید یا این کد را اسکن کنید و دستور /start $token را بفرستید.';
  }

  @override
  String messengerBaleLinkInstructions(String token) {
    return 'ربات بله را باز کنید یا این کد را اسکن کنید و دستور /start $token را بفرستید.';
  }

  @override
  String get messengerCopyLink => 'کپی لینک';

  @override
  String get messengerOpenBot => 'باز کردن ربات';

  @override
  String get messengerLinkWaiting => 'منتظر تکمیل اتصال…';

  @override
  String get messengerLinkExpired => 'لینک اتصال منقضی شد. لینک تازه بسازید.';

  @override
  String get messengerLinkNewLink => 'ساخت لینک تازه';

  @override
  String get messengerLinkBack => 'بازگشت';

  @override
  String get messengerPromptSettingTitle => 'یادآوری اتصال تلگرام یا بله';

  @override
  String get messengerPromptSettingHint =>
      'اگر روشن باشد و حساب به هیچ پیام‌رسانی وصل نباشد، با هر بار باز شدن برنامه دیالوگ اتصال نشان داده می‌شود.';

  @override
  String get messengerConnectionsTitle => 'اتصال به تلگرام و بله';

  @override
  String get messengerTelegram => 'تلگرام';

  @override
  String get messengerBale => 'بله';

  @override
  String get messengerLinked => 'متصل';

  @override
  String get messengerNotLinked => 'وصل نشده';

  @override
  String get messengerDisconnect => 'قطع اتصال';

  @override
  String get messengerNotConfigured =>
      'ربات تلگرام یا بله روی سرور پیکربندی نشده است.';

  @override
  String get messengerConnectFailed => 'اتصال انجام نشد.';

  @override
  String get messengerDisconnectFailed => 'قطع اتصال انجام نشد.';

  @override
  String get completionNotifyTitle => 'اطلاع پایان کار';

  @override
  String get completionNotifyHint =>
      'اگر هنگام تمام شدن پاسخ روی آیون نباشید، از کانال‌های روشن خبر می‌دهیم.';

  @override
  String get completionNotifyTelegram => 'اطلاع در تلگرام';

  @override
  String get completionNotifyBale => 'اطلاع در بله';

  @override
  String get completionNotifyEmail => 'اطلاع در ایمیل';

  @override
  String get completionNotifyNeedLink => 'اول این پیام‌رسان را وصل کنید.';

  @override
  String get completionNotifyNeedEmail =>
      'برای ایمیل باید نشانی تأییدشده داشته باشید.';

  @override
  String get archiveLabel => 'آرشیو';

  @override
  String get archiveChat => 'آرشیو گفتگو';

  @override
  String get unarchiveChat => 'خروج از آرشیو';

  @override
  String get chatActions => 'کارهای گفتگو';

  @override
  String get updateTitle => 'به‌روزرسانی برنامه';

  @override
  String updateCurrentVersion(String version) {
    return 'نسخهٔ فعلی: $version';
  }

  @override
  String get updateCheck => 'بررسی به‌روزرسانی';

  @override
  String get updateChecking => 'در حال بررسی';

  @override
  String get updateAvailableTitle => 'نسخهٔ تازه آماده است';

  @override
  String updateAvailableMessage(String remote, String installed) {
    return 'نسخهٔ $remote آماده است. نسخهٔ نصب‌شده $installed است.';
  }

  @override
  String get updateUpToDate => 'همین نسخه به‌روز است.';

  @override
  String get updateCheckFailed => 'بررسی به‌روزرسانی انجام نشد.';

  @override
  String get updateDownloadAndInstall => 'دانلود و نصب';

  @override
  String get updateLater => 'بعداً';

  @override
  String get updateDownloading => 'در حال دانلود به‌روزرسانی';

  @override
  String get updateDownloadCancelled => 'دانلود به‌روزرسانی لغو شد.';

  @override
  String updateDownloadFailed(String error) {
    return 'دانلود به‌روزرسانی انجام نشد: $error';
  }

  @override
  String get updateInstallStarted => 'نصب‌کننده باز شد.';

  @override
  String updateInstallFailed(String error) {
    return 'نصب به‌روزرسانی انجام نشد: $error';
  }

  @override
  String get updatePermissionTitle => 'اجازهٔ نصب لازم است';

  @override
  String get updatePermissionMessage =>
      'برای نصب نسخهٔ تازه، نصب از این منبع را در تنظیمات اندروید روشن کنید.';

  @override
  String get updateOpenPermissionSettings => 'باز کردن تنظیمات';

  @override
  String get updateChangelogTitle => 'تغییرها';

  @override
  String get updateUnsupported =>
      'به‌روزرسانی از داخل برنامه روی این دستگاه پشتیبانی نمی‌شود.';

  @override
  String updatePackageSize(String size) {
    return 'حجم فایل: $size';
  }

  @override
  String get updateAutoCheck =>
      'با هر بار باز شدن برنامه، نسخهٔ تازه را بررسی کن.';

  @override
  String get quotaReachedTitle => 'سهمیه تمام شده است';

  @override
  String quotaReachedBody(String window) {
    return 'سهمیه $window این پلن پر شده و تا ریست محدودیت نمی‌توان پیام فرستاد یا گفتگوی صوتی شروع کرد.';
  }

  @override
  String get quotaWindowDaily => 'روزانه';

  @override
  String get quotaWindowWeekly => 'هفتگی';

  @override
  String get quotaWindowMonthly => 'ماهانه';

  @override
  String get quotaResetSoon => 'محدودیت به‌زودی ریست می‌شود.';

  @override
  String quotaResetIn(String when) {
    return 'ریست محدودیت $when دیگر';
  }

  @override
  String quotaResetDaysHoursMinutes(int days, int hours, int minutes) {
    return '$days روز و $hours ساعت و $minutes دقیقه';
  }

  @override
  String quotaResetHoursMinutes(int hours, int minutes) {
    return '$hours ساعت و $minutes دقیقه';
  }

  @override
  String quotaResetMinutes(int minutes) {
    return '$minutes دقیقه';
  }

  @override
  String get createBusinessTitle => 'ایجاد کسب‌وکار';

  @override
  String get createBusinessBody =>
      'آیون روی یک کسب‌وکار آرک کار می‌کند. یکی بسازید تا گفتگو شروع شود.';

  @override
  String get createBusinessManual => 'ایجاد دستی';

  @override
  String get createBusinessAi => 'ساخت با هوش مصنوعی';

  @override
  String get createBusinessAiHint =>
      'مثلاً بگویید فروشگاه پوشاک گل‌پوش در تهران.';

  @override
  String get createBusinessName => 'نام کسب‌وکار';

  @override
  String get createBusinessType => 'نوع';

  @override
  String get createBusinessField => 'زمینه';

  @override
  String get createBusinessSubmit => 'ایجاد';

  @override
  String get createBusinessAiSubmit => 'بساز';

  @override
  String get businessTypeStore => 'فروشگاه';

  @override
  String get businessTypeShop => 'مغازه';

  @override
  String get businessTypeCompany => 'شرکت';

  @override
  String get businessTypeInstitute => 'موسسه';

  @override
  String get businessTypeClub => 'باشگاه';

  @override
  String get businessTypeUnion => 'اتحادیه';

  @override
  String get businessTypeIndividual => 'شخصی';

  @override
  String get businessFieldCommercial => 'بازرگانی';

  @override
  String get businessFieldManufacturing => 'تولیدی';

  @override
  String get businessFieldService => 'خدماتی';

  @override
  String get businessFieldOther => 'سایر';
}
