import 'package:ion/auth/auth_session.dart';
import 'package:ion/l10n/generated/app_localizations.dart';
import 'package:ion/locale/language_switch.dart';
import 'package:ion/locale/locale_controller.dart';
import 'package:ion/settings/chat_preferences.dart';
import 'package:ion/theme/ion_theme.dart';
import 'package:ion/theme/theme_controller.dart';
import 'package:ion/widgets/ion_segmented.dart';
import 'package:material_ui/material_ui.dart';

enum SettingsSection { general, account, conversation }

class SettingsPage extends StatefulWidget {
  const SettingsPage({
    required this.locales,
    required this.themes,
    required this.chat,
    required this.session,
    required this.showAccount,
    super.key,
  });

  final LocaleController locales;
  final ThemeController themes;
  final ChatPreferences chat;
  final AuthSession session;
  final bool showAccount;

  @override
  State<SettingsPage> createState() => _SettingsPageState();
}

class _SettingsPageState extends State<SettingsPage> {
  SettingsSection _section = SettingsSection.general;
  bool _detail = false;

  List<SettingsSection> get _sections {
    if (!widget.showAccount) return const [SettingsSection.general];
    return const [
      SettingsSection.general,
      SettingsSection.account,
      SettingsSection.conversation,
    ];
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final scheme = Theme.of(context).colorScheme;
    final wide = MediaQuery.sizeOf(context).width >= 720;
    final onlyGeneral = _sections.length == 1;
    final showList = wide || (!onlyGeneral && !_detail);

    return Scaffold(
      backgroundColor: scheme.surface,
      body: SafeArea(
        child: Column(
          children: [
            _Bar(
              title: l10n.settingsTitle,
              onBack: () {
                if (!wide && _detail && !onlyGeneral) {
                  setState(() => _detail = false);
                  return;
                }
                Navigator.of(context).pop();
              },
            ),
            Expanded(
              child: wide
                  ? Row(
                      children: [
                        SizedBox(width: 240, child: _sectionList(l10n)),
                        Expanded(child: _sectionBody(l10n)),
                      ],
                    )
                  : showList
                  ? _sectionList(l10n)
                  : _sectionBody(l10n),
            ),
          ],
        ),
      ),
    );
  }

  Widget _sectionList(AppLocalizations l10n) {
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
      children: [
        for (final section in _sections)
          _SectionTile(
            label: _label(l10n, section),
            selected: _section == section,
            onTap: () {
              setState(() {
                _section = section;
                _detail = true;
              });
            },
          ),
      ],
    );
  }

  Widget _sectionBody(AppLocalizations l10n) {
    return Align(
      alignment: Alignment.topCenter,
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 560),
        child: ListView(
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
          children: [_body(l10n)],
        ),
      ),
    );
  }

  Widget _body(AppLocalizations l10n) {
    switch (_section) {
      case SettingsSection.general:
        return _GeneralSection(locales: widget.locales, themes: widget.themes);
      case SettingsSection.account:
        return _AccountSection(session: widget.session);
      case SettingsSection.conversation:
        return _ConversationSection(chat: widget.chat);
    }
  }

  String _label(AppLocalizations l10n, SettingsSection section) {
    switch (section) {
      case SettingsSection.general:
        return l10n.settingsGeneral;
      case SettingsSection.account:
        return l10n.settingsAccount;
      case SettingsSection.conversation:
        return l10n.settingsConversation;
    }
  }
}

class _Bar extends StatelessWidget {
  const _Bar({required this.title, required this.onBack});

  final String title;
  final VoidCallback onBack;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.fromLTRB(8, 4, 16, 4),
      child: Row(
        children: [
          IconButton(
            onPressed: onBack,
            tooltip: AppLocalizations.of(context).backLabel,
            icon: Icon(
              Directionality.of(context) == TextDirection.rtl
                  ? Icons.arrow_forward_rounded
                  : Icons.arrow_back_rounded,
              color: scheme.onSurface,
            ),
          ),
          Expanded(
            child: Text(
              title,
              style: ionText(size: 20, weight: FontWeight.w600, height: 1.5),
            ),
          ),
        ],
      ),
    );
  }
}

class _SectionTile extends StatelessWidget {
  const _SectionTile({
    required this.label,
    required this.selected,
    required this.onTap,
  });

  final String label;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.only(bottom: 6),
      child: Material(
        color: selected ? scheme.surfaceContainerHighest : const Color(0x00000000),
        borderRadius: BorderRadius.circular(14),
        child: InkWell(
          onTap: onTap,
          borderRadius: BorderRadius.circular(14),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
            child: Text(
              label,
              style: ionText(
                size: 15,
                weight: selected ? FontWeight.w700 : FontWeight.w500,
                color: selected ? scheme.onSurface : scheme.onSurfaceVariant,
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _GeneralSection extends StatelessWidget {
  const _GeneralSection({required this.locales, required this.themes});

  final LocaleController locales;
  final ThemeController themes;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return ListenableBuilder(
      listenable: themes,
      builder: (context, _) {
        return Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            _Block(
              title: l10n.languageLabel,
              child: LanguageSwitch(locales: locales),
            ),
            const SizedBox(height: 18),
            _Block(
              title: l10n.appearanceLabel,
              child: IonSegmented(
                segments: [
                  IonSegment(
                    label: l10n.themeSystem,
                    selected: themes.mode == ThemeMode.system,
                    onPressed: () => themes.setMode(ThemeMode.system),
                  ),
                  IonSegment(
                    label: l10n.themeLight,
                    selected: themes.mode == ThemeMode.light,
                    onPressed: () => themes.setMode(ThemeMode.light),
                  ),
                  IonSegment(
                    label: l10n.themeDark,
                    selected: themes.mode == ThemeMode.dark,
                    onPressed: () => themes.setMode(ThemeMode.dark),
                  ),
                ],
              ),
            ),
          ],
        );
      },
    );
  }
}

class _AccountSection extends StatelessWidget {
  const _AccountSection({required this.session});

  final AuthSession session;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final name = session.displayName.trim();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (name.isNotEmpty) ...[
          _Block(
            title: l10n.settingsAccount,
            child: Text(name, style: ionText(size: 16, weight: FontWeight.w600)),
          ),
          const SizedBox(height: 18),
        ],
        FilledButton(
          onPressed: () {
            Navigator.of(context).pop();
            session.signOut();
          },
          child: Text(l10n.signOut),
        ),
      ],
    );
  }
}

class _ConversationSection extends StatelessWidget {
  const _ConversationSection({required this.chat});

  final ChatPreferences chat;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final scheme = Theme.of(context).colorScheme;
    return ListenableBuilder(
      listenable: chat,
      builder: (context, _) {
        return _Block(
          title: l10n.settingsConversation,
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      l10n.enterToSend,
                      style: ionText(size: 15, weight: FontWeight.w600),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      l10n.enterToSendHint,
                      style: ionText(size: 13, color: scheme.onSurfaceVariant),
                    ),
                  ],
                ),
              ),
              Switch(
                value: chat.enterToSend,
                onChanged: chat.setEnterToSend,
              ),
            ],
          ),
        );
      },
    );
  }
}

class _Block extends StatelessWidget {
  const _Block({required this.title, required this.child});

  final String title;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return DecoratedBox(
      decoration: BoxDecoration(
        color: scheme.surfaceContainerHighest.withValues(alpha: 0.45),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 14, 16, 16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              title,
              style: ionText(size: 13, color: scheme.onSurfaceVariant),
            ),
            const SizedBox(height: 12),
            child,
          ],
        ),
      ),
    );
  }
}
