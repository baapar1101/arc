// ignore: unused_import
import 'package:intl/intl.dart' as intl;

import 'app_localizations.dart';

// ignore_for_file: type=lint

/// The translations for English (`en`).
class AppLocalizationsEn extends AppLocalizations {
  AppLocalizationsEn([String locale = 'en']) : super(locale);

  @override
  String get appTitle => 'Ion';

  @override
  String get homeMessage =>
      'Ion is built on Arc. Change the app language here.';

  @override
  String get languageName => 'English';

  @override
  String get welcomeTitle => 'Welcome back';

  @override
  String get welcomeSubtitle => 'Sign in with your Hesabix Arc account.';

  @override
  String get registerTitle => 'Create account';

  @override
  String get registerSubtitle => 'Create an Arc account for Ion.';

  @override
  String get forgotTitle => 'Reset password';

  @override
  String get forgotSubtitle => 'Enter your email or mobile number.';

  @override
  String get otpTitle => 'Sign-in code';

  @override
  String get otpSubtitle => 'Enter the 6-digit code.';

  @override
  String get newPasswordTitle => 'New password';

  @override
  String get newPasswordSubtitle => 'Choose a password you will remember.';

  @override
  String get identifierLabel => 'Email or mobile';

  @override
  String get passwordLabel => 'Password';

  @override
  String get newPasswordLabel => 'New password';

  @override
  String get confirmPasswordLabel => 'Repeat password';

  @override
  String get firstNameLabel => 'First name';

  @override
  String get lastNameLabel => 'Last name';

  @override
  String get captchaLabel => 'Image code';

  @override
  String get usePassword => 'Password';

  @override
  String get useOtp => 'One-time code';

  @override
  String get continueLabel => 'Continue';

  @override
  String get createAccount => 'Sign up';

  @override
  String get signIn => 'Sign in';

  @override
  String get forgotPassword => 'Forgot password?';

  @override
  String get noAccountPrompt => 'No account?';

  @override
  String get hasAccountPrompt => 'Already have an account?';

  @override
  String get signOut => 'Sign out';

  @override
  String signedInGreeting(String name) {
    return 'Hello, $name';
  }

  @override
  String get channelEmailHint => 'The code goes to your email.';

  @override
  String get channelSmsHint => 'The code arrives by text.';

  @override
  String get otpUnavailable => 'Code sign-in is not available right now.';

  @override
  String get resetMailSent =>
      'If this account exists, a reset message is on its way.';

  @override
  String get passwordChanged => 'Password updated. Sign in with the new one.';

  @override
  String get backLabel => 'Back';

  @override
  String get resendCode => 'Send again';

  @override
  String get refreshCaptcha => 'New image';

  @override
  String get errorRequired => 'Fill this in.';

  @override
  String get errorPasswordShort => 'Use at least 8 characters.';

  @override
  String get errorPasswordMismatch => 'The passwords do not match.';

  @override
  String get errorCodeLength => 'The code must be 6 digits.';

  @override
  String get errorCaptcha => 'That image code is not right.';

  @override
  String get errorCredentials => 'The email, mobile, or password is not right.';

  @override
  String get errorIdentifier => 'That email or mobile is not valid.';

  @override
  String get errorDisabled => 'This account is disabled.';

  @override
  String get errorRegistrationClosed => 'Sign-up is closed right now.';

  @override
  String get errorEmailInUse => 'This email is already registered.';

  @override
  String get errorMobileInUse => 'This number is already registered.';

  @override
  String get errorOtp => 'That code is wrong or expired.';

  @override
  String get errorToken => 'This code is no longer valid.';

  @override
  String get errorChannel => 'A code cannot be sent this way.';

  @override
  String get errorRateLimit =>
      'Too many attempts. Wait a moment and try again.';

  @override
  String get errorNetwork => 'Could not reach Arc.';

  @override
  String get errorGeneric => 'That did not work. Try again.';

  @override
  String get settingsTitle => 'Settings';

  @override
  String get settingsGeneral => 'General';

  @override
  String get settingsAccount => 'Account';

  @override
  String get settingsConversation => 'Chat';

  @override
  String get languageLabel => 'Language';

  @override
  String get appearanceLabel => 'Appearance';

  @override
  String get themeSystem => 'System';

  @override
  String get themeLight => 'Light';

  @override
  String get themeDark => 'Dark';

  @override
  String get newChat => 'New chat';

  @override
  String get businessesLabel => 'Business';

  @override
  String get recentsLabel => 'Recents';

  @override
  String get searchChats => 'Search';

  @override
  String get searchHint => 'Chat name';

  @override
  String get emptyChats => 'No chats yet';

  @override
  String get nothingFound => 'Nothing matched';

  @override
  String get noBusinessTitle => 'No business yet';

  @override
  String get noBusinessBody =>
      'Ion works on an Arc business. When one is on this account, the chat starts here.';

  @override
  String get startTitle => 'Where should we begin?';

  @override
  String get composerHint => 'Write, or start with /goal';

  @override
  String get todosTitle => 'Plan';

  @override
  String get questionTitle => 'Assistant question';

  @override
  String get questionAnswerHint => 'Write your answer';

  @override
  String get skillsTitle => 'Skills';

  @override
  String get skillsHint => 'Enabled skills are used in the assistant reply.';

  @override
  String get skillsInstalled => 'Installed';

  @override
  String get skillsMarketplace => 'Marketplace';

  @override
  String get skillsEmpty => 'No skills are installed yet.';

  @override
  String get skillsInstall => 'Install';

  @override
  String get skillsInstalledBadge => 'Installed';

  @override
  String get skillsLoadFailed => 'Skills could not be loaded.';

  @override
  String get skillsOpen => 'Manage skills';

  @override
  String get memoryTitle => 'Assistant memory';

  @override
  String get memoryHint =>
      'Standing instructions and facts the assistant has learned.';

  @override
  String get memoryInstructionsHint =>
      'For example, always speak amounts in Toman.';

  @override
  String get memorySave => 'Save';

  @override
  String get memoryClear => 'Clear memory';

  @override
  String get memoryLearned => 'Learned';

  @override
  String get memoryEmpty => 'Nothing learned yet.';

  @override
  String get memoryDeleteItem => 'Delete';

  @override
  String get memoryLoadFailed => 'Memory could not be loaded.';

  @override
  String get memoryOpen => 'View memory';

  @override
  String get sendLabel => 'Send';

  @override
  String get stopLabel => 'Stop';

  @override
  String get voiceLive => 'Voice';

  @override
  String get voiceDictate => 'Dictate';

  @override
  String get voiceStopDictate => 'Stop dictation';

  @override
  String get voiceUnavailable => 'The microphone could not be opened.';

  @override
  String get voiceMicDenied => 'Microphone access is required for voice chat.';

  @override
  String get voiceConnecting => 'Connecting';

  @override
  String get voiceListening => 'Listening';

  @override
  String get voiceThinking => 'Thinking';

  @override
  String get voiceSpeaking => 'Speaking';

  @override
  String get voiceDictateHint =>
      'Tap the microphone and speak. Text appears in the message as you talk.';

  @override
  String get voiceDictateConnecting => 'Connecting…';

  @override
  String get voiceSpeakNow => 'Speak now';

  @override
  String get voiceDictateRetry => 'Couldn\'t connect. Try again.';

  @override
  String get voiceCapture => 'Start recording';

  @override
  String get voiceFinish => 'Finish';

  @override
  String get voiceTranscribing => 'Turning speech into text';

  @override
  String get modelNotAllowed =>
      'This model is not included in this business plan.';

  @override
  String get dismissError => 'Dismiss error';

  @override
  String get modeLabel => 'Work mode';

  @override
  String get modeAnalyze => 'Analyze';

  @override
  String get modeAnalyzeHint => 'Read and analyze only, with no changes';

  @override
  String get modeConfirm => 'Confirm first';

  @override
  String get modeConfirmHint => 'Each change waits for your confirmation';

  @override
  String get modeAutomatic => 'Automatic';

  @override
  String get modeAutomaticHint =>
      'Ordinary changes run directly; high-risk operations still ask for confirmation';

  @override
  String get modeSovereign => 'Unattended';

  @override
  String get modeSovereignHint =>
      'Every allowed change runs directly and does not ask for confirmation';

  @override
  String get voiceClose => 'Close';

  @override
  String get groupToday => 'Today';

  @override
  String get groupYesterday => 'Yesterday';

  @override
  String get groupWeek => 'This week';

  @override
  String get groupOlder => 'Older';

  @override
  String get deleteChat => 'Delete chat';

  @override
  String get deleteChatConfirm => 'Delete this chat?';

  @override
  String get approvalTitle =>
      'This step needs a confirmation before it continues.';

  @override
  String get approvalConfirm => 'Confirm';

  @override
  String get workingLabel => 'Working';

  @override
  String get reconnectingLabel => 'Reconnecting…';

  @override
  String get runKeepAliveBody => 'A conversation is in progress';

  @override
  String get enterToSend => 'Enter sends the message';

  @override
  String get enterToSendHint => 'When this is off, Enter starts a new line.';

  @override
  String get webSearchEnabled => 'Internet search';

  @override
  String get webSearchEnabledHint =>
      'The assistant can search the web for current information. This is on by default.';

  @override
  String get busySendLabel => 'Sending while the assistant works';

  @override
  String get busySendHint =>
      'What to do with a new message before the current reply finishes.';

  @override
  String get busySendQueue => 'Queue';

  @override
  String get busySendQueueHint =>
      'Send the new message after the current work finishes.';

  @override
  String get busySendSteer => 'Send into the current work';

  @override
  String get busySendSteerHint =>
      'Deliver the text now. Attachments stay in the queue.';

  @override
  String get queuedLabel => 'Queued';

  @override
  String get suggestToday => 'Today';

  @override
  String get suggestTodayPrompt =>
      'Give a short picture of this business today.';

  @override
  String get suggestBalances => 'Balances';

  @override
  String get suggestBalancesPrompt => 'Who still has an open balance?';

  @override
  String get suggestNext => 'Next';

  @override
  String get suggestNextPrompt => 'What is the most useful thing to do today?';

  @override
  String get retryLabel => 'Try again';

  @override
  String get openMenu => 'Menu';

  @override
  String get packageTitle => 'Upgrade the AI plan';

  @override
  String get packageBody =>
      'The free plan works without activation. A purchased plan belongs to your user account and covers every business. Payment is independent of the business wallet.';

  @override
  String get packageWallet => 'Wallet balance';

  @override
  String get packageMonthly => 'Monthly';

  @override
  String get packageYearly => 'Yearly';

  @override
  String get packagePerMonth => 'per month';

  @override
  String get packagePerYear => 'per year';

  @override
  String get packageToman => 'Toman';

  @override
  String get packageFree => 'Free';

  @override
  String get packageBuy => 'Buy and activate';

  @override
  String get packageBuying => 'Buying';

  @override
  String get packagePaymentPending =>
      'Finish the payment in the bank page. Coming back completes the package purchase.';

  @override
  String get packageOpenPayment => 'Open payment';

  @override
  String get packagePaid => 'I have paid';

  @override
  String get packagePaymentNotConfirmed =>
      'Payment is not confirmed yet. If the amount was deducted, check again in a moment.';

  @override
  String get packageNoGateway =>
      'There is no active payment gateway for plan purchase.';

  @override
  String get planUsageTitle => 'Plan and usage';

  @override
  String get planUsageDaily => 'Daily';

  @override
  String get planUsageWeekly => 'Weekly';

  @override
  String get planUsageMonthly => 'Monthly';

  @override
  String get planUsageCredits => 'credits';

  @override
  String get planUsageReset => 'Resets';

  @override
  String get planUsageUpgrade => 'Buy or upgrade plan';

  @override
  String get upgradeForHigherUsage => 'Upgrade for higher usage';

  @override
  String get upgradeForHigherUsageBody =>
      'You are on the free plan. Upgrade to raise the daily, weekly, and monthly limits.';

  @override
  String get upgradeNow => 'Upgrade';

  @override
  String get upgradeNearLimit =>
      'You are close to the free plan limit. Upgrade for higher usage.';

  @override
  String get upgradeQuotaReached =>
      'The free plan limit is used up. Upgrade to continue.';

  @override
  String get packageEmpty => 'There is no plan to buy right now.';

  @override
  String get attachFile => 'Attach file';

  @override
  String get takePhoto => 'Take photo';

  @override
  String get cameraClose => 'Close camera';

  @override
  String get cameraShutter => 'Take photo';

  @override
  String get cameraSwitch => 'Switch front and back camera';

  @override
  String get cameraFlashOn => 'Turn flash on';

  @override
  String get cameraFlashOff => 'Turn flash off';

  @override
  String get cameraFlashUnavailable => 'Flash is not available on this camera';

  @override
  String get cameraConfirmPhoto => 'Use photo';

  @override
  String get cameraRejectPhoto => 'Discard photo';

  @override
  String get takeAnotherPhotoTitle => 'Take another photo?';

  @override
  String get takeAnotherPhotoBody =>
      'You can attach several photos one after another.';

  @override
  String get takeAnotherPhotoYes => 'Next photo';

  @override
  String get takeAnotherPhotoNo => 'Done';

  @override
  String get cameraPermissionDenied =>
      'Camera access was denied. Check camera permission in device settings.';

  @override
  String get cameraNotFound => 'No camera was found.';

  @override
  String get cameraUnavailable =>
      'The camera is unavailable. Close other apps that are using it and try again.';

  @override
  String get cameraCaptureFailed => 'Could not take a photo. Try again.';

  @override
  String get cameraTooManyAttachments =>
      'This conversation already has the maximum number of attachments.';

  @override
  String uploadingFile(String name) {
    return 'Uploading $name';
  }

  @override
  String get removeAttachment => 'Remove attachment';

  @override
  String get attachmentFailed => 'The file could not be uploaded.';

  @override
  String get downloadFile => 'Download file';

  @override
  String get emptyFile => 'The file is empty or could not be read.';

  @override
  String get reviewAttachments => 'Please review the attached files.';

  @override
  String get subagentLabel => 'Subagent';

  @override
  String get subagentActive => 'Working';

  @override
  String get subagentDone => 'Done';

  @override
  String get subagentError => 'Failed';

  @override
  String get messengerLinkPromptTitle => 'Connect Telegram or Bale';

  @override
  String get messengerLinkPromptMessage =>
      'Your account is not connected to a bot yet. Connect Telegram or Bale to receive alerts and use the assistant there.';

  @override
  String get messengerLinkPromptLater => 'Later';

  @override
  String get messengerLinkPromptDontShowAgain => 'Don\'t show again';

  @override
  String get messengerConnectTelegram => 'Connect Telegram';

  @override
  String get messengerConnectBale => 'Connect Bale';

  @override
  String messengerTelegramLinkInstructions(String token) {
    return 'Open the Telegram bot or scan this code and send /start $token.';
  }

  @override
  String messengerBaleLinkInstructions(String token) {
    return 'Open the Bale bot or scan this code and send /start $token.';
  }

  @override
  String get messengerCopyLink => 'Copy link';

  @override
  String get messengerOpenBot => 'Open bot';

  @override
  String get messengerLinkWaiting => 'Waiting for the connection to finish…';

  @override
  String get messengerLinkExpired =>
      'The connection link expired. Create a new link.';

  @override
  String get messengerLinkNewLink => 'Create a new link';

  @override
  String get messengerLinkBack => 'Back';

  @override
  String get messengerPromptSettingTitle =>
      'Remind me to connect Telegram or Bale';

  @override
  String get messengerPromptSettingHint =>
      'When on, Ion asks you to connect a bot each time it opens if neither Telegram nor Bale is linked.';

  @override
  String get messengerConnectionsTitle => 'Connect Telegram and Bale';

  @override
  String get messengerTelegram => 'Telegram';

  @override
  String get messengerBale => 'Bale';

  @override
  String get messengerLinked => 'Connected';

  @override
  String get messengerNotLinked => 'Not connected';

  @override
  String get messengerDisconnect => 'Disconnect';

  @override
  String get messengerNotConfigured =>
      'The Telegram or Bale bot is not configured on the server.';

  @override
  String get messengerConnectFailed => 'The connection could not be started.';

  @override
  String get messengerDisconnectFailed =>
      'The connection could not be removed.';

  @override
  String get completionNotifyTitle => 'Notify when work finishes';

  @override
  String get completionNotifyHint =>
      'If you are away from Ion when a reply finishes, we can tell you on the channels you leave on.';

  @override
  String get completionNotifyTelegram => 'Notify on Telegram';

  @override
  String get completionNotifyBale => 'Notify on Bale';

  @override
  String get completionNotifyEmail => 'Notify by email';

  @override
  String get completionNotifyNeedLink => 'Connect this messenger first.';

  @override
  String get completionNotifyNeedEmail =>
      'A verified email address is required.';

  @override
  String get archiveLabel => 'Archive';

  @override
  String get archiveChat => 'Archive chat';

  @override
  String get unarchiveChat => 'Unarchive';

  @override
  String get chatActions => 'Chat actions';

  @override
  String get updateTitle => 'App update';

  @override
  String updateCurrentVersion(String version) {
    return 'Current version: $version';
  }

  @override
  String get updateCheck => 'Check for update';

  @override
  String get updateChecking => 'Checking';

  @override
  String get updateAvailableTitle => 'A new version is ready';

  @override
  String updateAvailableMessage(String remote, String installed) {
    return 'Version $remote is ready. Installed version is $installed.';
  }

  @override
  String get updateUpToDate => 'This version is up to date.';

  @override
  String get updateCheckFailed => 'The update check could not finish.';

  @override
  String get updateDownloadAndInstall => 'Download and install';

  @override
  String get updateLater => 'Later';

  @override
  String get updateDownloading => 'Downloading the update';

  @override
  String get updateDownloadCancelled => 'The update download was cancelled.';

  @override
  String updateDownloadFailed(String error) {
    return 'The update could not be downloaded: $error';
  }

  @override
  String get updateInstallStarted => 'The installer opened.';

  @override
  String updateInstallFailed(String error) {
    return 'The update could not be installed: $error';
  }

  @override
  String get updatePermissionTitle => 'Install permission is needed';

  @override
  String get updatePermissionMessage =>
      'To install the new version, allow installs from this source in Android settings.';

  @override
  String get updateOpenPermissionSettings => 'Open settings';

  @override
  String get updateChangelogTitle => 'Changes';

  @override
  String get updateUnsupported =>
      'In-app updates are not supported on this device.';

  @override
  String updatePackageSize(String size) {
    return 'File size: $size';
  }

  @override
  String get updateAutoCheck =>
      'Check for a new version each time the app opens.';

  @override
  String get quotaReachedTitle => 'The quota is used up';

  @override
  String quotaReachedBody(String window) {
    return 'The $window quota for this plan is full. You cannot send a message or start voice chat until it resets.';
  }

  @override
  String get quotaWindowDaily => 'daily';

  @override
  String get quotaWindowWeekly => 'weekly';

  @override
  String get quotaWindowMonthly => 'monthly';

  @override
  String get quotaResetSoon => 'The limit resets shortly.';

  @override
  String quotaResetIn(String when) {
    return 'The limit resets in $when';
  }

  @override
  String quotaResetDaysHoursMinutes(int days, int hours, int minutes) {
    return '$days days, $hours hours and $minutes minutes';
  }

  @override
  String quotaResetHoursMinutes(int hours, int minutes) {
    return '$hours hours and $minutes minutes';
  }

  @override
  String quotaResetMinutes(int minutes) {
    return '$minutes minutes';
  }

  @override
  String get createBusinessTitle => 'Create a business';

  @override
  String get createBusinessBody =>
      'Ion works on an Arc business. Create one so the chat can start.';

  @override
  String get createBusinessManual => 'Create manually';

  @override
  String get createBusinessAi => 'Create with AI';

  @override
  String get createBusinessAiHint =>
      'For example: a clothing store named Golpoosh in Tehran.';

  @override
  String get createBusinessName => 'Business name';

  @override
  String get createBusinessType => 'Type';

  @override
  String get createBusinessField => 'Field';

  @override
  String get createBusinessSubmit => 'Create';

  @override
  String get createBusinessAiSubmit => 'Create';

  @override
  String get businessTypeStore => 'Store';

  @override
  String get businessTypeShop => 'Shop';

  @override
  String get businessTypeCompany => 'Company';

  @override
  String get businessTypeInstitute => 'Institute';

  @override
  String get businessTypeClub => 'Club';

  @override
  String get businessTypeUnion => 'Union';

  @override
  String get businessTypeIndividual => 'Personal';

  @override
  String get businessFieldCommercial => 'Commerce';

  @override
  String get businessFieldManufacturing => 'Manufacturing';

  @override
  String get businessFieldService => 'Services';

  @override
  String get businessFieldOther => 'Other';
}
