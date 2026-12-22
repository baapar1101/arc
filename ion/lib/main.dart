import 'package:ion/auth/arc_auth_api.dart';
import 'package:ion/auth/auth_page.dart';
import 'package:ion/auth/auth_session.dart';
import 'package:ion/messenger/messenger_api.dart';
import 'package:ion/l10n/generated/app_localizations.dart';
import 'package:ion/locale/locale_controller.dart';
import 'package:ion/settings/chat_preferences.dart';
import 'package:ion/shell/ion_shell.dart';
import 'package:ion/theme/ion_theme.dart';
import 'package:ion/theme/theme_controller.dart';
import 'package:ion/update/app_update_gate.dart';
import 'package:ion/voice/dictation_stt.dart';
import 'package:ion/voice/voice_host.dart';
import 'package:ion/workspace/workspace_api.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final locales = LocaleController();
  final themes = ThemeController();
  final chat = ChatPreferences();
  final session = AuthSession();
  await Future.wait([
    locales.load(),
    themes.load(),
    chat.load(),
    session.load(),
  ]);
  runApp(
    IonApp(locales: locales, themes: themes, chat: chat, session: session),
  );
}

class IonApp extends StatelessWidget {
  IonApp({
    required this.locales,
    required this.session,
    this.authApi,
    this.workspaceApi,
    this.messengerApi,
    this.voiceHost,
    this.liveDictation,
    ThemeController? themes,
    ChatPreferences? chat,
    super.key,
  }) : themes = themes ?? ThemeController(),
       chat = chat ?? ChatPreferences();

  final LocaleController locales;
  final ThemeController themes;
  final ChatPreferences chat;
  final AuthSession session;
  final ArcAuthApi? authApi;
  final WorkspaceApi? workspaceApi;
  final MessengerApi? messengerApi;
  final VoiceHost? voiceHost;
  final LiveDictation? liveDictation;

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: Listenable.merge([locales, themes, session]),
      builder: (context, _) {
        return MaterialApp(
          onGenerateTitle: (context) => AppLocalizations.of(context).appTitle,
          theme: ionTheme(Brightness.light),
          darkTheme: ionTheme(Brightness.dark),
          themeMode: themes.mode,
          builder: (context, child) {
            final brightness = Theme.of(context).brightness;
            final dark = brightness == Brightness.dark;
            final overlay = SystemUiOverlayStyle(
              statusBarColor: Colors.transparent,
              statusBarIconBrightness: dark
                  ? Brightness.light
                  : Brightness.dark,
              statusBarBrightness: dark ? Brightness.dark : Brightness.light,
              systemNavigationBarColor: Theme.of(context).colorScheme.surface,
              systemNavigationBarIconBrightness: dark
                  ? Brightness.light
                  : Brightness.dark,
              systemNavigationBarContrastEnforced: false,
            );
            return AnnotatedRegion<SystemUiOverlayStyle>(
              value: overlay,
              child: DefaultTextStyle.merge(
                style: ionText(),
                textHeightBehavior: ionTextHeight,
                child: child ?? const SizedBox.shrink(),
              ),
            );
          },
          locale: locales.locale,
          supportedLocales: AppLocalizations.supportedLocales,
          localizationsDelegates: AppLocalizations.localizationsDelegates,
          home: AppUpdateGate(
            child: session.isSignedIn
                ? IonShell(
                    locales: locales,
                    themes: themes,
                    chat: chat,
                    session: session,
                    api: workspaceApi ?? ArcWorkspaceApi(),
                    messengerApi: messengerApi ?? ArcMessengerApi(),
                    authApi: authApi,
                    voiceHost: voiceHost,
                    liveDictation: liveDictation,
                  )
                : AuthPage(
                    locales: locales,
                    themes: themes,
                    chat: chat,
                    session: session,
                    api: authApi ?? ArcAuthApi(),
                  ),
          ),
        );
      },
    );
  }
}
