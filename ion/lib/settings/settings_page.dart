import 'package:ion/auth/auth_session.dart';
import 'package:ion/l10n/generated/app_localizations.dart';
import 'package:ion/locale/language_switch.dart';
import 'package:ion/locale/locale_controller.dart';
import 'package:ion/messenger/messenger_api.dart';
import 'package:ion/messenger/messenger_link_dialog.dart';
import 'package:ion/settings/chat_preferences.dart';
import 'package:ion/shell/assistant_sheets.dart';
import 'package:ion/shell/package_offer.dart';
import 'package:ion/theme/ion_theme.dart';
import 'package:ion/theme/theme_controller.dart';
import 'package:ion/update/app_update_panel.dart';
import 'package:ion/widgets/ion_segmented.dart';
import 'package:ion/workspace/workspace_api.dart';
import 'package:ion/workspace/workspace_controller.dart';
import 'package:material_ui/material_ui.dart';

enum SettingsSection { general, account, conversation }

class SettingsPage extends StatefulWidget {
  const SettingsPage({
    required this.locales,
    required this.themes,
    required this.chat,
    required this.session,
    required this.showAccount,
    this.messengerApi,
    this.workspace,
    super.key,
  });

  final LocaleController locales;
  final ThemeController themes;
  final ChatPreferences chat;
  final AuthSession session;
  final bool showAccount;
  final MessengerApi? messengerApi;
  final WorkspaceController? workspace;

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

    final inDetail = !wide && _detail && !onlyGeneral;
    return Scaffold(
      backgroundColor: scheme.surface,
      body: SafeArea(
        child: Column(
          children: [
            _Bar(
              title: inDetail ? _label(l10n, _section) : l10n.settingsTitle,
              onBack: () {
                if (inDetail) {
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
                        DecoratedBox(
                          decoration: BoxDecoration(
                            color: scheme.surfaceContainerLow,
                            border: BorderDirectional(
                              end: BorderSide(color: scheme.outline),
                            ),
                          ),
                          child: SizedBox(
                            width: 240,
                            child: _sectionList(l10n, wide: true),
                          ),
                        ),
                        Expanded(child: _sectionBody(l10n)),
                      ],
                    )
                  : showList
                  ? _sectionList(l10n, wide: false)
                  : _sectionBody(l10n),
            ),
          ],
        ),
      ),
    );
  }

  Widget _sectionList(AppLocalizations l10n, {required bool wide}) {
    final tiles = [
      for (final section in _sections)
        _SectionTile(
          label: _label(l10n, section),
          icon: _icon(section),
          selected: wide && _section == section,
          showChevron: !wide,
          onTap: () {
            setState(() {
              _section = section;
              _detail = true;
            });
          },
        ),
    ];
    if (wide) {
      return ListView(
        padding: const EdgeInsets.fromLTRB(12, 12, 12, 24),
        children: [
          for (final tile in tiles)
            Padding(padding: const EdgeInsets.only(bottom: 4), child: tile),
        ],
      );
    }
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
      children: [
        _Block(
          title: null,
          child: Column(
            children: [
              for (var i = 0; i < tiles.length; i++) ...[
                if (i > 0)
                  Divider(
                    height: 1,
                    color: Theme.of(context).colorScheme.outline,
                  ),
                tiles[i],
              ],
            ],
          ),
        ),
      ],
    );
  }

  IconData _icon(SettingsSection section) {
    switch (section) {
      case SettingsSection.general:
        return Icons.tune_rounded;
      case SettingsSection.account:
        return Icons.person_outline_rounded;
      case SettingsSection.conversation:
        return Icons.chat_bubble_outline_rounded;
    }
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
        return _AccountSection(
          session: widget.session,
          locales: widget.locales,
          messengerApi: widget.messengerApi,
          workspace: widget.workspace,
        );
      case SettingsSection.conversation:
        return _ConversationSection(chat: widget.chat, workspace: widget.workspace);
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
            icon: Icon(Icons.arrow_back_rounded, color: scheme.onSurface),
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
    required this.icon,
    required this.selected,
    required this.showChevron,
    required this.onTap,
  });

  final String label;
  final IconData icon;
  final bool selected;
  final bool showChevron;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Material(
      color: selected ? ionRaised(scheme) : const Color(0x00000000),
      borderRadius: BorderRadius.circular(14),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(14),
        child: Padding(
          padding: EdgeInsets.symmetric(
            horizontal: showChevron ? 4 : 12,
            vertical: 12,
          ),
          child: Row(
            children: [
              Icon(
                icon,
                size: 20,
                color: selected ? scheme.onSurface : scheme.onSurfaceVariant,
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Text(
                  label,
                  style: ionText(
                    size: 15,
                    weight: selected ? FontWeight.w700 : FontWeight.w500,
                    color: selected
                        ? scheme.onSurface
                        : scheme.onSurfaceVariant,
                  ),
                ),
              ),
              if (showChevron)
                Icon(
                  Icons.chevron_right_rounded,
                  color: scheme.onSurfaceVariant,
                ),
            ],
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
            const SizedBox(height: 18),
            _Block(title: l10n.updateTitle, child: const AppUpdatePanel()),
          ],
        );
      },
    );
  }
}

class _AccountSection extends StatefulWidget {
  const _AccountSection({
    required this.session,
    required this.locales,
    this.messengerApi,
    this.workspace,
  });

  final AuthSession session;
  final LocaleController locales;
  final MessengerApi? messengerApi;
  final WorkspaceController? workspace;

  @override
  State<_AccountSection> createState() => _AccountSectionState();
}

class _AccountSectionState extends State<_AccountSection> {
  bool _promptEnabled = true;
  bool _loadingPrompt = true;
  bool _savingPrompt = false;
  MessengerLinkPromptStatus _status = const MessengerLinkPromptStatus();
  String? _busyChannel;
  String? _messengerError;
  IonCompletionNotify _notify = const IonCompletionNotify();
  bool _loadingNotify = true;
  String? _notifyBusy;
  String? _notifyError;

  @override
  void initState() {
    super.initState();
    _loadPrompt();
    _loadNotify();
  }

  Future<void> _loadNotify() async {
    final workspace = widget.workspace;
    final apiKey = widget.session.apiKey ?? '';
    if (workspace == null || apiKey.isEmpty) {
      _loadingNotify = false;
      return;
    }
    try {
      final settings = await workspace.api.completionNotify(
        apiKey: apiKey,
        languageCode: widget.locales.locale.languageCode,
      );
      if (!mounted) return;
      setState(() {
        _notify = settings;
        _loadingNotify = false;
        _notifyError = null;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() => _loadingNotify = false);
    }
  }

  Future<void> _setNotifyChannel(String channel, bool enabled) async {
    final workspace = widget.workspace;
    final apiKey = widget.session.apiKey ?? '';
    if (workspace == null || apiKey.isEmpty) return;
    setState(() {
      _notifyBusy = channel;
      _notifyError = null;
    });
    try {
      final settings = await workspace.api.updateCompletionNotify(
        apiKey: apiKey,
        languageCode: widget.locales.locale.languageCode,
        telegramEnabled: channel == 'telegram' ? enabled : null,
        baleEnabled: channel == 'bale' ? enabled : null,
        emailEnabled: channel == 'email' ? enabled : null,
      );
      if (!mounted) return;
      setState(() {
        _notify = settings;
        _notifyBusy = null;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _notifyBusy = null;
        _notifyError = AppLocalizations.of(context).messengerConnectFailed;
      });
    }
  }

  Future<void> _loadPrompt() async {
    final api = widget.messengerApi;
    final apiKey = widget.session.apiKey ?? '';
    if (api == null || apiKey.isEmpty) {
      setState(() => _loadingPrompt = false);
      return;
    }
    try {
      final status = await api.linkPrompt(
        apiKey: apiKey,
        languageCode: widget.locales.locale.languageCode,
      );
      if (!mounted) return;
      setState(() {
        _status = status;
        _promptEnabled = !status.dismissed;
        _loadingPrompt = false;
        _messengerError = null;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() => _loadingPrompt = false);
    }
  }

  Future<void> _connect(String channel) async {
    final api = widget.messengerApi;
    final apiKey = widget.session.apiKey ?? '';
    if (api == null || apiKey.isEmpty) return;
    await showMessengerLinkDialog(
      context,
      api: api,
      apiKey: apiKey,
      languageCode: widget.locales.locale.languageCode,
      status: _status,
      channel: channel,
      promptMode: false,
    );
    if (!mounted) return;
    await _loadPrompt();
  }

  Future<void> _disconnect(String channel) async {
    final api = widget.messengerApi;
    final apiKey = widget.session.apiKey ?? '';
    if (api == null || apiKey.isEmpty) return;
    setState(() {
      _busyChannel = channel;
      _messengerError = null;
    });
    try {
      await api.unlink(
        apiKey: apiKey,
        languageCode: widget.locales.locale.languageCode,
        channel: channel,
      );
      if (!mounted) return;
      await _loadPrompt();
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _messengerError = AppLocalizations.of(context)
            .messengerDisconnectFailed;
      });
    } finally {
      if (mounted) setState(() => _busyChannel = null);
    }
  }

  Future<void> _setPromptEnabled(bool enabled) async {
    final api = widget.messengerApi;
    final apiKey = widget.session.apiKey ?? '';
    if (api == null || apiKey.isEmpty) return;
    setState(() {
      _promptEnabled = enabled;
      _savingPrompt = true;
    });
    try {
      final status = await api.setPromptDismissed(
        apiKey: apiKey,
        languageCode: widget.locales.locale.languageCode,
        dismissed: !enabled,
      );
      if (!mounted) return;
      setState(() {
        _promptEnabled = !status.dismissed;
        _savingPrompt = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _promptEnabled = !enabled;
        _savingPrompt = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final scheme = Theme.of(context).colorScheme;
    final name = widget.session.displayName.trim();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (widget.workspace != null) ...[
          _PlanUsageBlock(workspace: widget.workspace!, l10n: l10n),
          const SizedBox(height: 18),
        ],
        if (name.isNotEmpty) ...[
          _Block(
            title: l10n.settingsAccount,
            child: Row(
              children: [
                CircleAvatar(
                  radius: 18,
                  backgroundColor: scheme.surfaceContainerHighest,
                  child: Text(
                    String.fromCharCode(name.runes.first),
                    style: ionText(size: 14, weight: FontWeight.w700),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Text(
                    name,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: ionText(size: 16, weight: FontWeight.w600),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 18),
        ],
        if (widget.messengerApi != null) ...[
          _Block(
            title: l10n.messengerConnectionsTitle,
            child: _loadingPrompt
                ? const Center(child: CircularProgressIndicator())
                : Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      if (!_status.telegramConfigured &&
                          !_status.baleConfigured)
                        Text(
                          l10n.messengerNotConfigured,
                          style: ionText(
                            size: 13,
                            color: scheme.onSurfaceVariant,
                          ),
                        ),
                      if (_status.telegramConfigured)
                        _MessengerChannelRow(
                          title: l10n.messengerTelegram,
                          linked: _status.telegramLinked,
                          busy: _busyChannel == 'telegram',
                          connectLabel: l10n.messengerConnectTelegram,
                          disconnectLabel: l10n.messengerDisconnect,
                          linkedLabel: l10n.messengerLinked,
                          notLinkedLabel: l10n.messengerNotLinked,
                          onConnect: () => _connect('telegram'),
                          onDisconnect: () => _disconnect('telegram'),
                        ),
                      if (_status.telegramConfigured && _status.baleConfigured)
                        const SizedBox(height: 12),
                      if (_status.baleConfigured)
                        _MessengerChannelRow(
                          title: l10n.messengerBale,
                          linked: _status.baleLinked,
                          busy: _busyChannel == 'bale',
                          connectLabel: l10n.messengerConnectBale,
                          disconnectLabel: l10n.messengerDisconnect,
                          linkedLabel: l10n.messengerLinked,
                          notLinkedLabel: l10n.messengerNotLinked,
                          onConnect: () => _connect('bale'),
                          onDisconnect: () => _disconnect('bale'),
                        ),
                      if (_messengerError != null) ...[
                        const SizedBox(height: 10),
                        Text(
                          _messengerError!,
                          style: ionText(size: 13, color: scheme.error),
                        ),
                      ],
                    ],
                  ),
          ),
          const SizedBox(height: 18),
        ],
        if (widget.workspace != null) ...[
          _Block(
            title: l10n.completionNotifyTitle,
            child: _loadingNotify
                ? const Center(child: CircularProgressIndicator())
                : Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Text(
                        l10n.completionNotifyHint,
                        style: ionText(size: 13, color: scheme.onSurfaceVariant),
                      ),
                      const SizedBox(height: 12),
                      _NotifyChannelSwitch(
                        switchKey: const Key('completion-notify-telegram'),
                        title: l10n.completionNotifyTelegram,
                        hint: _notify.telegramLinked
                            ? null
                            : l10n.completionNotifyNeedLink,
                        value: _notify.telegramEnabled && _notify.telegramLinked,
                        enabled: _notify.telegramLinked && _notifyBusy == null,
                        onChanged: (value) => _setNotifyChannel('telegram', value),
                      ),
                      const SizedBox(height: 8),
                      _NotifyChannelSwitch(
                        switchKey: const Key('completion-notify-bale'),
                        title: l10n.completionNotifyBale,
                        hint: _notify.baleLinked ? null : l10n.completionNotifyNeedLink,
                        value: _notify.baleEnabled && _notify.baleLinked,
                        enabled: _notify.baleLinked && _notifyBusy == null,
                        onChanged: (value) => _setNotifyChannel('bale', value),
                      ),
                      const SizedBox(height: 8),
                      _NotifyChannelSwitch(
                        switchKey: const Key('completion-notify-email'),
                        title: l10n.completionNotifyEmail,
                        hint: _notify.emailVerified
                            ? null
                            : l10n.completionNotifyNeedEmail,
                        value: _notify.emailEnabled && _notify.emailVerified,
                        enabled: _notify.emailVerified && _notifyBusy == null,
                        onChanged: (value) => _setNotifyChannel('email', value),
                      ),
                      if (_notifyError != null) ...[
                        const SizedBox(height: 10),
                        Text(
                          _notifyError!,
                          style: ionText(size: 13, color: scheme.error),
                        ),
                      ],
                    ],
                  ),
          ),
          const SizedBox(height: 18),
        ],
        if (widget.messengerApi != null) ...[
          _Block(
            title: l10n.messengerPromptSettingTitle,
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: Text(
                    l10n.messengerPromptSettingHint,
                    style: ionText(size: 13, color: scheme.onSurfaceVariant),
                  ),
                ),
                Switch(
                  value: _promptEnabled,
                  onChanged: (_loadingPrompt || _savingPrompt)
                      ? null
                      : _setPromptEnabled,
                ),
              ],
            ),
          ),
          const SizedBox(height: 18),
        ],
        OutlinedButton(
          style: OutlinedButton.styleFrom(
            foregroundColor: scheme.error,
            side: BorderSide(color: scheme.error.withValues(alpha: 0.4)),
            minimumSize: const Size(48, 48),
          ),
          onPressed: () {
            Navigator.of(context).pop();
            widget.session.signOut();
          },
          child: Text(l10n.signOut),
        ),
      ],
    );
  }
}

class _PlanUsageBlock extends StatefulWidget {
  const _PlanUsageBlock({required this.workspace, required this.l10n});

  final WorkspaceController workspace;
  final AppLocalizations l10n;

  @override
  State<_PlanUsageBlock> createState() => _PlanUsageBlockState();
}

class _PlanUsageBlockState extends State<_PlanUsageBlock> {
  @override
  void initState() {
    super.initState();
    widget.workspace.addListener(_onWorkspace);
    widget.workspace.refreshCredits();
  }

  @override
  void dispose() {
    widget.workspace.removeListener(_onWorkspace);
    super.dispose();
  }

  void _onWorkspace() {
    if (mounted) setState(() {});
  }

  @override
  Widget build(BuildContext context) {
    final l10n = widget.l10n;
    final workspace = widget.workspace;
    final credits = workspace.credits;
    return _Block(
      title: l10n.planUsageTitle,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            workspace.packageName.isEmpty ? l10n.packageFree : workspace.packageName,
            style: ionText(size: 16, weight: FontWeight.w600),
          ),
          const SizedBox(height: 12),
          _CreditBar(label: l10n.planUsageDaily, window: credits?.daily, l10n: l10n),
          const SizedBox(height: 10),
          _CreditBar(label: l10n.planUsageWeekly, window: credits?.weekly, l10n: l10n),
          const SizedBox(height: 10),
          _CreditBar(label: l10n.planUsageMonthly, window: credits?.monthly, l10n: l10n),
          if (workspace.onBasePlan) ...[
            const SizedBox(height: 14),
            Text(
              l10n.upgradeForHigherUsage,
              style: ionText(size: 14, weight: FontWeight.w600),
            ),
            const SizedBox(height: 6),
            Text(
              l10n.upgradeForHigherUsageBody,
              style: ionText(
                size: 13,
                height: 1.6,
                color: Theme.of(context).colorScheme.onSurfaceVariant,
              ),
            ),
            const SizedBox(height: 12),
            FilledButton(
              key: const Key('upgrade-settings'),
              onPressed: () => openPackageOffer(context, workspace),
              child: Text(l10n.upgradeNow),
            ),
          ],
        ],
      ),
    );
  }
}

class _CreditBar extends StatelessWidget {
  const _CreditBar({
    required this.label,
    required this.window,
    required this.l10n,
  });

  final String label;
  final IonCreditWindow? window;
  final AppLocalizations l10n;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final capped = window?.capped == true && (window?.limit ?? 0) > 0;
    final used = window?.used ?? 0;
    final limit = window?.limit;
    final percent = capped ? ((window?.percent ?? 0) / 100).clamp(0.0, 1.0) : 0.0;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            Expanded(child: Text(label, style: ionText(size: 13))),
            Text(
              capped
                  ? '${used.toStringAsFixed(0)} / $limit ${l10n.planUsageCredits}'
                  : '${used.toStringAsFixed(0)} ${l10n.planUsageCredits}',
              style: ionText(size: 13, color: scheme.onSurfaceVariant),
            ),
          ],
        ),
        const SizedBox(height: 6),
        LinearProgressIndicator(value: capped ? percent : 0),
      ],
    );
  }
}

class _NotifyChannelSwitch extends StatelessWidget {
  const _NotifyChannelSwitch({
    required this.switchKey,
    required this.title,
    required this.value,
    required this.enabled,
    required this.onChanged,
    this.hint,
  });

  final Key switchKey;
  final String title;
  final String? hint;
  final bool value;
  final bool enabled;
  final ValueChanged<bool> onChanged;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(title, style: ionText(size: 15, weight: FontWeight.w600)),
              if (hint != null) ...[
                const SizedBox(height: 2),
                Text(
                  hint!,
                  style: ionText(size: 13, color: scheme.onSurfaceVariant),
                ),
              ],
            ],
          ),
        ),
        Switch(
          key: switchKey,
          value: value,
          onChanged: enabled ? onChanged : null,
        ),
      ],
    );
  }
}

class _MessengerChannelRow extends StatelessWidget {
  const _MessengerChannelRow({
    required this.title,
    required this.linked,
    required this.busy,
    required this.connectLabel,
    required this.disconnectLabel,
    required this.linkedLabel,
    required this.notLinkedLabel,
    required this.onConnect,
    required this.onDisconnect,
  });

  final String title;
  final bool linked;
  final bool busy;
  final String connectLabel;
  final String disconnectLabel;
  final String linkedLabel;
  final String notLinkedLabel;
  final VoidCallback onConnect;
  final VoidCallback onDisconnect;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final compact = ButtonStyle(
      minimumSize: const WidgetStatePropertyAll(Size(0, 40)),
      padding: const WidgetStatePropertyAll(
        EdgeInsets.symmetric(horizontal: 14, vertical: 8),
      ),
      tapTargetSize: MaterialTapTargetSize.shrinkWrap,
      visualDensity: VisualDensity.compact,
    );
    return Row(
      crossAxisAlignment: CrossAxisAlignment.center,
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(title, style: ionText(size: 15, weight: FontWeight.w600)),
              const SizedBox(height: 2),
              Text(
                linked ? linkedLabel : notLinkedLabel,
                style: ionText(size: 13, color: scheme.onSurfaceVariant),
              ),
            ],
          ),
        ),
        const SizedBox(width: 12),
        if (busy)
          const SizedBox(
            width: 18,
            height: 18,
            child: CircularProgressIndicator(strokeWidth: 2),
          )
        else if (linked)
          OutlinedButton(
            style: compact,
            onPressed: onDisconnect,
            child: Text(disconnectLabel),
          )
        else
          FilledButton(
            style: compact,
            onPressed: onConnect,
            child: Text(connectLabel),
          ),
      ],
    );
  }
}

class _ConversationSection extends StatelessWidget {
  const _ConversationSection({required this.chat, this.workspace});

  final ChatPreferences chat;
  final WorkspaceController? workspace;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final scheme = Theme.of(context).colorScheme;
    return ListenableBuilder(
      listenable: chat,
      builder: (context, _) {
        return Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            _Block(
              title: l10n.enterToSend,
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(
                    child: Text(
                      l10n.enterToSendHint,
                      style: ionText(size: 13, color: scheme.onSurfaceVariant),
                    ),
                  ),
                  Switch(
                    value: chat.enterToSend,
                    onChanged: chat.setEnterToSend,
                  ),
                ],
              ),
            ),
            const SizedBox(height: 18),
            _Block(
              title: l10n.webSearchEnabled,
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(
                    child: Text(
                      l10n.webSearchEnabledHint,
                      style: ionText(size: 13, color: scheme.onSurfaceVariant),
                    ),
                  ),
                  Switch(
                    key: const Key('web-search-enabled'),
                    value: chat.webSearchEnabled,
                    onChanged: chat.setWebSearchEnabled,
                  ),
                ],
              ),
            ),
            const SizedBox(height: 18),
            _BusySendChoice(chat: chat),
            if (workspace != null) ...[
              const SizedBox(height: 18),
              _Block(
                title: l10n.skillsTitle,
                child: Align(
                  alignment: AlignmentDirectional.centerStart,
                  child: TextButton(
                    key: const Key('settings-skills'),
                    onPressed: () => showSkillsSheet(context, workspace!),
                    child: Text(l10n.skillsOpen),
                  ),
                ),
              ),
              const SizedBox(height: 18),
              _Block(
                title: l10n.memoryTitle,
                child: Align(
                  alignment: AlignmentDirectional.centerStart,
                  child: TextButton(
                    key: const Key('settings-memory'),
                    onPressed: () => showMemorySheet(context, workspace!),
                    child: Text(l10n.memoryOpen),
                  ),
                ),
              ),
            ],
          ],
        );
      },
    );
  }
}

class _BusySendChoice extends StatelessWidget {
  const _BusySendChoice({required this.chat});

  final ChatPreferences chat;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final scheme = Theme.of(context).colorScheme;
    return ListenableBuilder(
      listenable: chat,
      builder: (context, _) {
        return _Block(
          title: l10n.busySendLabel,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                l10n.busySendHint,
                style: ionText(size: 13, color: scheme.onSurfaceVariant),
              ),
              const SizedBox(height: 10),
              _BusySendTile(
                selected: chat.busySendMode == 'queue',
                title: l10n.busySendQueue,
                hint: l10n.busySendQueueHint,
                onTap: () => chat.setBusySendMode('queue'),
              ),
              const SizedBox(height: 8),
              _BusySendTile(
                selected: chat.busySendMode == 'steer',
                title: l10n.busySendSteer,
                hint: l10n.busySendSteerHint,
                onTap: () => chat.setBusySendMode('steer'),
              ),
            ],
          ),
        );
      },
    );
  }
}

class _BusySendTile extends StatelessWidget {
  const _BusySendTile({
    required this.selected,
    required this.title,
    required this.hint,
    required this.onTap,
  });

  final bool selected;
  final String title;
  final String hint;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Material(
      color: selected
          ? scheme.surfaceContainerHighest
          : const Color(0x00000000),
      borderRadius: BorderRadius.circular(14),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(14),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 10),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(
                padding: const EdgeInsets.only(top: 2),
                child: Icon(
                  selected
                      ? Icons.radio_button_checked
                      : Icons.radio_button_off,
                  size: 20,
                  color: selected ? scheme.primary : scheme.onSurfaceVariant,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      title,
                      style: ionText(size: 14, weight: FontWeight.w600),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      hint,
                      style: ionText(size: 12, color: scheme.onSurfaceVariant),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _Block extends StatelessWidget {
  const _Block({required this.child, this.title});

  final String? title;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Material(
      color: ionRaised(scheme),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(20),
        side: BorderSide(color: scheme.outline),
      ),
      clipBehavior: Clip.antiAlias,
      child: Padding(
        padding: EdgeInsets.fromLTRB(
          16,
          title == null ? 8 : 14,
          16,
          title == null ? 8 : 16,
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (title != null) ...[
              Text(
                title!,
                style: ionText(size: 13, color: scheme.onSurfaceVariant),
              ),
              const SizedBox(height: 12),
            ],
            child,
          ],
        ),
      ),
    );
  }
}
