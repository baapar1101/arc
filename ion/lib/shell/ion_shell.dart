import 'package:ion/auth/auth_session.dart';
import 'package:ion/locale/locale_controller.dart';
import 'package:ion/settings/chat_preferences.dart';
import 'package:ion/settings/settings_page.dart';
import 'package:ion/shell/chat_column.dart';
import 'package:ion/shell/ion_sidebar.dart';
import 'package:ion/theme/theme_controller.dart';
import 'package:ion/voice/voice_host.dart';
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
    this.voiceHost,
    super.key,
  });

  final LocaleController locales;
  final ThemeController themes;
  final ChatPreferences chat;
  final AuthSession session;
  final WorkspaceApi api;
  final VoiceHost? voiceHost;

  @override
  State<IonShell> createState() => _IonShellState();
}

class _IonShellState extends State<IonShell> {
  final GlobalKey<ScaffoldState> _scaffold = GlobalKey<ScaffoldState>();
  late final WorkspaceController _workspace = WorkspaceController(
    api: widget.api,
    apiKey: widget.session.apiKey ?? '',
    voiceHost: widget.voiceHost,
  );

  @override
  void initState() {
    super.initState();
    _workspace.languageCode = widget.locales.locale.languageCode;
    _workspace.load();
  }

  @override
  void didUpdateWidget(IonShell oldWidget) {
    super.didUpdateWidget(oldWidget);
    _workspace.apiKey = widget.session.apiKey ?? '';
    _workspace.languageCode = widget.locales.locale.languageCode;
  }

  @override
  void dispose() {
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
              onOpenSettings: _openSettings,
            );
            return Scaffold(
              key: _scaffold,
              drawer: wide
                  ? null
                  : Drawer(
                      width: 300,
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
                            end: BorderSide(color: Theme.of(context).colorScheme.outline),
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
