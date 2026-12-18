import 'package:ion/l10n/generated/app_localizations.dart';
import 'package:ion/shell/package_offer.dart';
import 'package:ion/theme/ion_theme.dart';
import 'package:ion/workspace/workspace_api.dart';
import 'package:ion/workspace/workspace_controller.dart';
import 'package:material_ui/material_ui.dart';

enum _ChatGroup { today, yesterday, week, older }

class IonSidebar extends StatefulWidget {
  const IonSidebar({
    required this.workspace,
    required this.displayName,
    required this.onOpenSettings,
    super.key,
  });

  final WorkspaceController workspace;
  final String displayName;
  final VoidCallback onOpenSettings;

  @override
  State<IonSidebar> createState() => _IonSidebarState();
}

class _IonSidebarState extends State<IonSidebar> {
  bool _searching = false;
  final TextEditingController _search = TextEditingController();

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final scheme = Theme.of(context).colorScheme;
    final workspace = widget.workspace;
    return ColoredBox(
      key: const Key('ion-sidebar'),
      color: scheme.surfaceContainerLow,
      child: SafeArea(
        child: Column(
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 12, 12, 4),
              child: _searching
                  ? _searchField(l10n, scheme)
                  : _brand(l10n, scheme),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(12, 8, 12, 8),
              child: _NewChatButton(
                label: l10n.newChat,
                enabled: workspace.hasBusiness && !workspace.sending,
                onPressed: workspace.startNewChat,
              ),
            ),
            Expanded(
              child: ListView(
                padding: const EdgeInsets.fromLTRB(12, 4, 12, 12),
                children: [
                  _SectionLabel(l10n.recentsLabel),
                  ..._conversations(l10n, scheme, workspace),
                ],
              ),
            ),
            if (workspace.onBasePlan)
              Padding(
                padding: const EdgeInsets.fromLTRB(12, 0, 12, 8),
                child: OutlinedButton(
                  key: const Key('upgrade-sidebar'),
                  onPressed: () => openPackageOffer(context, workspace),
                  child: Text(l10n.upgradeForHigherUsage),
                ),
              ),
            DecoratedBox(
              decoration: BoxDecoration(
                border: Border(top: BorderSide(color: scheme.outline)),
              ),
              child: _UserRow(
                name: widget.displayName,
                onTap: widget.onOpenSettings,
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _brand(AppLocalizations l10n, ColorScheme scheme) {
    return Row(
      children: [
        Image.asset('assets/brand/ion.png', width: 28, height: 28),
        const SizedBox(width: 10),
        Expanded(
          child: Text(
            l10n.appTitle,
            style: ionText(size: 18, weight: FontWeight.w700, height: 1.4),
          ),
        ),
        IconButton(
          tooltip: l10n.searchChats,
          onPressed: () => setState(() => _searching = true),
          icon: Icon(Icons.search_rounded, color: scheme.onSurfaceVariant),
        ),
      ],
    );
  }

  Widget _searchField(AppLocalizations l10n, ColorScheme scheme) {
    return Row(
      children: [
        IconButton(
          tooltip: l10n.backLabel,
          onPressed: () {
            _search.clear();
            widget.workspace.setSearch('');
            setState(() => _searching = false);
          },
          icon: Icon(Icons.arrow_back_rounded, color: scheme.onSurface),
        ),
        Expanded(
          child: TextField(
            controller: _search,
            autofocus: true,
            onChanged: widget.workspace.setSearch,
            style: ionText(size: 15),
            decoration: ionBareField(
              hint: l10n.searchHint,
              hintStyle: ionText(size: 15, color: scheme.onSurfaceVariant),
            ),
          ),
        ),
      ],
    );
  }

  List<Widget> _conversations(
    AppLocalizations l10n,
    ColorScheme scheme,
    WorkspaceController workspace,
  ) {
    if (!workspace.hasBusiness) return const [];
    if (workspace.conversations.isEmpty) {
      return [
        _Hint(
          workspace.search.trim().isEmpty ? l10n.emptyChats : l10n.nothingFound,
        ),
      ];
    }
    final groups = <_ChatGroup, List<IonConversation>>{};
    for (final conversation in workspace.conversations) {
      groups
          .putIfAbsent(_group(conversation.updatedAt), () => [])
          .add(conversation);
    }
    final widgets = <Widget>[];
    for (final group in _ChatGroup.values) {
      final items = groups[group];
      if (items == null || items.isEmpty) continue;
      widgets.add(_SectionLabel(_groupLabel(l10n, group), compact: true));
      for (final conversation in items) {
        widgets.add(
          _ConversationTile(
            title: conversation.title.isEmpty
                ? l10n.newChat
                : conversation.title,
            selected: workspace.conversation?.id == conversation.id,
            onTap: () => workspace.selectConversation(conversation),
            onDelete: () => _confirmDelete(conversation),
          ),
        );
      }
    }
    return widgets;
  }

  Future<void> _confirmDelete(IonConversation conversation) async {
    final l10n = AppLocalizations.of(context);
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) {
        return AlertDialog(
          title: Text(
            l10n.deleteChat,
            style: ionText(size: 18, weight: FontWeight.w600),
          ),
          content: Text(l10n.deleteChatConfirm, style: ionText(size: 15)),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(context).pop(false),
              child: Text(l10n.backLabel),
            ),
            TextButton(
              onPressed: () => Navigator.of(context).pop(true),
              child: Text(l10n.deleteChat),
            ),
          ],
        );
      },
    );
    if (confirmed == true) {
      await widget.workspace.deleteConversation(conversation);
    }
  }
}

_ChatGroup _group(DateTime? time) {
  if (time == null) return _ChatGroup.older;
  final now = DateTime.now();
  final day = DateTime(time.year, time.month, time.day);
  final today = DateTime(now.year, now.month, now.day);
  final diff = today.difference(day).inDays;
  if (diff <= 0) return _ChatGroup.today;
  if (diff == 1) return _ChatGroup.yesterday;
  if (diff < 7) return _ChatGroup.week;
  return _ChatGroup.older;
}

String _groupLabel(AppLocalizations l10n, _ChatGroup group) {
  switch (group) {
    case _ChatGroup.today:
      return l10n.groupToday;
    case _ChatGroup.yesterday:
      return l10n.groupYesterday;
    case _ChatGroup.week:
      return l10n.groupWeek;
    case _ChatGroup.older:
      return l10n.groupOlder;
  }
}

class _NewChatButton extends StatelessWidget {
  const _NewChatButton({
    required this.label,
    required this.enabled,
    required this.onPressed,
  });

  final String label;
  final bool enabled;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Material(
      color: ionRaised(scheme),
      borderRadius: BorderRadius.circular(14),
      child: InkWell(
        key: const Key('new-chat'),
        onTap: enabled ? onPressed : null,
        borderRadius: BorderRadius.circular(14),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 12),
          child: Row(
            children: [
              Icon(Icons.edit_outlined, size: 18, color: scheme.onSurface),
              const SizedBox(width: 10),
              Expanded(
                child: Text(
                  label,
                  style: ionText(size: 15, weight: FontWeight.w600),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _SectionLabel extends StatelessWidget {
  const _SectionLabel(this.label, {this.compact = false});

  final String label;
  final bool compact;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: EdgeInsets.fromLTRB(8, compact ? 10 : 4, 8, 6),
      child: Text(
        label,
        style: ionText(
          size: 12,
          weight: FontWeight.w600,
          color: scheme.onSurfaceVariant,
        ),
      ),
    );
  }
}

class _Hint extends StatelessWidget {
  const _Hint(this.text);

  final String text;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
      child: Text(
        text,
        style: ionText(size: 13, color: scheme.onSurfaceVariant),
      ),
    );
  }
}

class _ConversationTile extends StatelessWidget {
  const _ConversationTile({
    required this.title,
    required this.selected,
    required this.onTap,
    required this.onDelete,
  });

  final String title;
  final bool selected;
  final VoidCallback onTap;
  final VoidCallback onDelete;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.only(bottom: 2),
      child: Material(
        color: selected ? ionRaised(scheme) : const Color(0x00000000),
        borderRadius: BorderRadius.circular(12),
        child: InkWell(
          onTap: onTap,
          borderRadius: BorderRadius.circular(12),
          child: Padding(
            padding: const EdgeInsetsDirectional.fromSTEB(10, 8, 4, 8),
            child: Row(
              children: [
                Expanded(
                  child: Text(
                    title,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: ionText(
                      size: 14,
                      weight: selected ? FontWeight.w600 : FontWeight.w500,
                    ),
                  ),
                ),
                if (selected)
                  IconButton(
                    tooltip: AppLocalizations.of(context).deleteChat,
                    visualDensity: VisualDensity.compact,
                    onPressed: onDelete,
                    icon: Icon(
                      Icons.delete_outline_rounded,
                      size: 18,
                      color: scheme.onSurfaceVariant,
                    ),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _UserRow extends StatelessWidget {
  const _UserRow({required this.name, required this.onTap});

  final String name;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final trimmed = name.trim();
    final letter = trimmed.isEmpty
        ? '•'
        : String.fromCharCode(trimmed.runes.first);
    return InkWell(
      key: const Key('open-settings'),
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
        child: Row(
          children: [
            CircleAvatar(
              radius: 16,
              backgroundColor: scheme.surfaceContainerHighest,
              child: Text(
                letter,
                style: ionText(size: 13, weight: FontWeight.w700),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Text(
                name,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: ionText(size: 14, weight: FontWeight.w600),
              ),
            ),
            Icon(
              Icons.more_horiz_rounded,
              color: scheme.onSurfaceVariant,
              size: 18,
            ),
          ],
        ),
      ),
    );
  }
}
