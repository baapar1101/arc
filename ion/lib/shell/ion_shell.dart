import 'package:ion/auth/arc_auth_api.dart';
import 'package:ion/auth/auth_session.dart';
import 'package:ion/locale/locale_controller.dart';
import 'package:ion/messenger/messenger_api.dart';
import 'package:ion/messenger/messenger_link_dialog.dart';
import 'package:ion/settings/chat_preferences.dart';
import 'package:ion/settings/settings_page.dart';
import 'package:ion/shell/chat_column.dart';
import 'package:ion/shell/create_business_dialog.dart';
import 'package:ion/shell/ion_sidebar.dart';
import 'package:ion/theme/theme_controller.dart';
import 'package:ion/voice/dictation_stt.dart';
import 'package:ion/voice/voice_host.dart';
import 'package:ion/runtime/run_keepalive.dart';
import 'package:ion/workspace/workspace_api.dart';
import 'package:ion/workspace/workspace_controller.dart';
import 'package:material_ui/material_ui.dart';

const double ionSidebarBreakpoint = 1024;

class IonShell extends StatefulWidget {
  const IonShell({
    required this.locales,
    required this.themes,
    required this.chat,
    required this.session,
    required this.api,
    required this.messengerApi,
    this.authApi,
    this.voiceHost,
    this.liveDictation,
    super.key,
  });

  final LocaleController locales;
  final ThemeController themes;
  final ChatPreferences chat;
  final AuthSession session;
  final WorkspaceApi api;
  final MessengerApi messengerApi;
  final ArcAuthApi? authApi;
  final VoiceHost? voiceHost;
  final LiveDictation? liveDictation;

  @override
  State<IonShell> createState() => _IonShellState();
}

class _IonShellState extends State<IonShell> {
  final GlobalKey<ScaffoldState> _scaffold = GlobalKey<ScaffoldState>();
  late final WorkspaceController _workspace = WorkspaceController(
    api: widget.api,
    apiKey: widget.session.apiKey ?? '',
    voiceHost: widget.voiceHost,
    liveDictation: widget.liveDictation,
    chat: widget.chat,
    keepAlive: DeviceRunKeepAlive(),
  );

  bool _promptShown = false;
  bool _businessPromptShown = false;

  @override
  void initState() {
    super.initState();
    _workspace.languageCode = widget.locales.locale.languageCode;
    _workspace.attachLifecycle();
    _workspace.load();
    _workspace.addListener(_maybeShowBusinessPrompt);
    widget.session.addListener(_onSession);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _maybeShowMessengerPrompt();
      _maybeShowBusinessPrompt();
      _refreshAvatar();
    });
  }

  void _onSession() {
    if (mounted) setState(() {});
  }

  Future<void> _refreshAvatar() async {
    await widget.session.refreshAvatar(
      languageCode: widget.locales.locale.languageCode,
      api: widget.authApi,
    );
  }

  Future<void> _maybeShowMessengerPrompt() async {
    if (!mounted || _promptShown) return;
    final apiKey = widget.session.apiKey ?? '';
    if (apiKey.isEmpty) return;
    try {
      final status = await widget.messengerApi.linkPrompt(
        apiKey: apiKey,
        languageCode: widget.locales.locale.languageCode,
      );
      if (!mounted || !status.shouldPrompt) {
        _promptShown = true;
        return;
      }
      _promptShown = true;
      await showMessengerLinkDialog(
        context,
        api: widget.messengerApi,
        apiKey: apiKey,
        languageCode: widget.locales.locale.languageCode,
        status: status,
      );
    } catch (_) {
      // Keep Ion usable if messenger status cannot be loaded.
    }
  }

  @override
  void didUpdateWidget(IonShell oldWidget) {
    super.didUpdateWidget(oldWidget);
    _workspace.apiKey = widget.session.apiKey ?? '';
    _workspace.languageCode = widget.locales.locale.languageCode;
  }

  void _maybeShowBusinessPrompt() {
    if (!mounted || _businessPromptShown) return;
    if (_workspace.loading || _workspace.hasBusiness) return;
    if (_workspace.errorCode != null) return;
    _businessPromptShown = true;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted || _workspace.hasBusiness) return;
      showCreateBusinessDialog(context, _workspace);
    });
  }

  @override
  void dispose() {
    widget.session.removeListener(_onSession);
    _workspace.removeListener(_maybeShowBusinessPrompt);
    _workspace.dispose();
    super.dispose();
  }

  void _openSettings() {
    _scaffold.currentState?.closeDrawer();
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (context) => SettingsPage(
          locales: widget.locales,
          themes: widget.themes,
          chat: widget.chat,
          session: widget.session,
          messengerApi: widget.messengerApi,
          workspace: _workspace,
          showAccount: true,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: _workspace,
      builder: (context, _) {
        return LayoutBuilder(
          builder: (context, constraints) {
            final wide = constraints.maxWidth >= ionSidebarBreakpoint;
            final sidebar = IonSidebar(
              workspace: _workspace,
              displayName: widget.session.displayName,
              avatarBytes: widget.session.avatarBytes,
              onOpenSettings: _openSettings,
            );
            return Scaffold(
              key: _scaffold,
              drawer: wide
                  ? null
                  : Drawer(
                      width: 300,
                      backgroundColor: Theme.of(context)
                          .colorScheme
                          .surfaceContainerLow,
                      child: sidebar,
                    ),
              body: Row(
                children: [
                  if (wide)
                    SizedBox(
                      width: 280,
                      child: DecoratedBox(
                        decoration: BoxDecoration(
                          border: BorderDirectional(
                            end: BorderSide(
                              color: Theme.of(context).colorScheme.outline,
                            ),
                          ),
                        ),
                        child: sidebar,
                      ),
                    ),
                  Expanded(
                    child: ChatColumn(
                      workspace: _workspace,
                      chat: widget.chat,
                      showMenu: !wide,
                      onMenu: () => _scaffold.currentState?.openDrawer(),
                    ),
                  ),
                ],
              ),
            );
          },
        );
      },
    );
  }
}
