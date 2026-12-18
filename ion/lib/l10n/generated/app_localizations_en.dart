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
  String get composerHint => 'Write';

  @override
  String get sendLabel => 'Send';

  @override
  String get stopLabel => 'Stop';

  @override
  String get voiceLive => 'Voice';

  @override
  String get voiceDictate => 'Dictate';

  @override
  String get voiceUnavailable => 'The microphone could not be opened.';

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
      'Tap the button and speak. Finish places the text in the message.';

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
      'Changes run directly and do not ask for confirmation';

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
  String get enterToSend => 'Enter sends the message';

  @override
  String get enterToSendHint => 'When this is off, Enter starts a new line.';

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
  String get packageTitle => 'This business has no package';

  @override
  String get packageBody =>
      'AI chat is closed for this business. If the wallet is short, the purchase charges only the difference and activates the package when payment succeeds.';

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
  String get packageNoGateway => 'This business has no active payment gateway.';

  @override
  String get packageEmpty => 'There is no plan to buy right now.';

  @override
  String get attachFile => 'Attach file';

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
}
