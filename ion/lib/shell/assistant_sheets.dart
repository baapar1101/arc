import 'package:ion/l10n/generated/app_localizations.dart';
import 'package:ion/theme/ion_theme.dart';
import 'package:ion/workspace/workspace_api.dart';
import 'package:ion/workspace/workspace_controller.dart';
import 'package:material_ui/material_ui.dart';

Future<void> showSkillsSheet(BuildContext context, WorkspaceController workspace) {
  return showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (ctx) => _SkillsSheet(workspace: workspace),
  );
}

Future<void> showMemorySheet(BuildContext context, WorkspaceController workspace) {
  return showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (ctx) => _MemorySheet(workspace: workspace),
  );
}

class _SkillsSheet extends StatefulWidget {
  const _SkillsSheet({required this.workspace});

  final WorkspaceController workspace;

  @override
  State<_SkillsSheet> createState() => _SkillsSheetState();
}

class _SkillsSheetState extends State<_SkillsSheet> {
  bool _loading = true;
  String? _error;
  List<IonSkill> _installed = const [];
  List<IonSkill> _market = const [];

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final business = widget.workspace.business;
    if (business == null) {
      setState(() {
        _loading = false;
        _error = 'business';
      });
      return;
    }
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final installed = await widget.workspace.api.installedSkills(
        apiKey: widget.workspace.apiKey,
        languageCode: widget.workspace.languageCode,
        businessId: business.id,
      );
      final market = await widget.workspace.api.marketplaceSkills(
        apiKey: widget.workspace.apiKey,
        languageCode: widget.workspace.languageCode,
        businessId: business.id,
      );
      if (!mounted) return;
      setState(() {
        _installed = installed;
        _market = market;
        _loading = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _error = 'load';
      });
    }
  }

  Future<void> _toggle(IonSkill skill, bool enabled) async {
    final business = widget.workspace.business;
    if (business == null) return;
    await widget.workspace.api.setSkillEnabled(
      apiKey: widget.workspace.apiKey,
      languageCode: widget.workspace.languageCode,
      businessId: business.id,
      installId: skill.installId,
      enabled: enabled,
    );
    await _load();
  }

  Future<void> _install(IonSkill skill) async {
    final business = widget.workspace.business;
    if (business == null) return;
    await widget.workspace.api.installSkill(
      apiKey: widget.workspace.apiKey,
      languageCode: widget.workspace.languageCode,
      businessId: business.id,
      packageId: skill.packageId,
    );
    await _load();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final installedIds = {for (final skill in _installed) skill.packageId};
    return SafeArea(
      child: SizedBox(
        height: MediaQuery.sizeOf(context).height * 0.72,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(l10n.skillsTitle, style: ionText(size: 18, weight: FontWeight.w600)),
              const SizedBox(height: 6),
              Text(l10n.skillsHint, style: ionText(size: 13)),
              const SizedBox(height: 16),
              if (_loading)
                const Expanded(child: Center(child: CircularProgressIndicator(strokeWidth: 2)))
              else if (_error != null)
                Expanded(child: Center(child: Text(l10n.skillsLoadFailed)))
              else
                Expanded(
                  child: ListView(
                    children: [
                      Text(l10n.skillsInstalled, style: ionText(size: 14, weight: FontWeight.w600)),
                      const SizedBox(height: 8),
                      if (_installed.isEmpty) Text(l10n.skillsEmpty, style: ionText(size: 13)),
                      for (final skill in _installed)
                        SwitchListTile(
                          key: Key('skill-enabled-${skill.installId}'),
                          contentPadding: EdgeInsets.zero,
                          title: Text(skill.title, style: ionText(size: 14)),
                          subtitle: skill.description.isEmpty
                              ? null
                              : Text(skill.description, style: ionText(size: 12)),
                          value: skill.enabled,
                          onChanged: (value) => _toggle(skill, value),
                        ),
                      const SizedBox(height: 16),
                      Text(l10n.skillsMarketplace, style: ionText(size: 14, weight: FontWeight.w600)),
                      const SizedBox(height: 8),
                      for (final skill in _market)
                        ListTile(
                          contentPadding: EdgeInsets.zero,
                          title: Text(skill.title, style: ionText(size: 14)),
                          subtitle: skill.description.isEmpty
                              ? null
                              : Text(skill.description, style: ionText(size: 12)),
                          trailing: installedIds.contains(skill.packageId)
                              ? Text(l10n.skillsInstalledBadge, style: ionText(size: 12))
                              : TextButton(
                                  key: Key('skill-install-${skill.packageId}'),
                                  onPressed: () => _install(skill),
                                  child: Text(l10n.skillsInstall),
                                ),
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

class _MemorySheet extends StatefulWidget {
  const _MemorySheet({required this.workspace});

  final WorkspaceController workspace;

  @override
  State<_MemorySheet> createState() => _MemorySheetState();
}

class _MemorySheetState extends State<_MemorySheet> {
  final TextEditingController _instructions = TextEditingController();
  bool _loading = true;
  bool _saving = false;
  String? _error;
  List<IonMemoryItem> _items = const [];

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _instructions.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    final business = widget.workspace.business;
    if (business == null) {
      setState(() {
        _loading = false;
        _error = 'business';
      });
      return;
    }
    try {
      final memory = await widget.workspace.api.memory(
        apiKey: widget.workspace.apiKey,
        languageCode: widget.workspace.languageCode,
        businessId: business.id,
      );
      if (!mounted) return;
      _instructions.text = memory.instructions;
      setState(() {
        _items = memory.items;
        _loading = false;
        _error = null;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _error = 'load';
      });
    }
  }

  Future<void> _save() async {
    final business = widget.workspace.business;
    if (business == null) return;
    setState(() => _saving = true);
    try {
      final memory = await widget.workspace.api.saveMemory(
        apiKey: widget.workspace.apiKey,
        languageCode: widget.workspace.languageCode,
        businessId: business.id,
        instructions: _instructions.text,
      );
      if (!mounted) return;
      _instructions.text = memory.instructions;
      setState(() => _items = memory.items);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _clear() async {
    final business = widget.workspace.business;
    if (business == null) return;
    await widget.workspace.api.clearMemory(
      apiKey: widget.workspace.apiKey,
      languageCode: widget.workspace.languageCode,
      businessId: business.id,
    );
    _instructions.clear();
    if (mounted) setState(() => _items = const []);
  }

  Future<void> _deleteItem(IonMemoryItem item) async {
    final business = widget.workspace.business;
    if (business == null) return;
    await widget.workspace.api.deleteMemoryItem(
      apiKey: widget.workspace.apiKey,
      languageCode: widget.workspace.languageCode,
      businessId: business.id,
      itemId: item.id,
    );
    if (!mounted) return;
    setState(() => _items = _items.where((row) => row.id != item.id).toList());
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return SafeArea(
      child: SizedBox(
        height: MediaQuery.sizeOf(context).height * 0.72,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(l10n.memoryTitle, style: ionText(size: 18, weight: FontWeight.w600)),
              const SizedBox(height: 6),
              Text(l10n.memoryHint, style: ionText(size: 13)),
              const SizedBox(height: 16),
              if (_loading)
                const Expanded(child: Center(child: CircularProgressIndicator(strokeWidth: 2)))
              else if (_error != null)
                Expanded(child: Center(child: Text(l10n.memoryLoadFailed)))
              else
                Expanded(
                  child: ListView(
                    children: [
                      TextField(
                        key: const Key('memory-instructions'),
                        controller: _instructions,
                        minLines: 4,
                        maxLines: 8,
                        decoration: InputDecoration(hintText: l10n.memoryInstructionsHint),
                      ),
                      const SizedBox(height: 12),
                      Row(
                        children: [
                          FilledButton(
                            key: const Key('memory-save'),
                            onPressed: _saving ? null : _save,
                            child: Text(l10n.memorySave),
                          ),
                          const SizedBox(width: 8),
                          TextButton(
                            key: const Key('memory-clear'),
                            onPressed: _clear,
                            child: Text(l10n.memoryClear),
                          ),
                        ],
                      ),
                      const SizedBox(height: 18),
                      Text(l10n.memoryLearned, style: ionText(size: 14, weight: FontWeight.w600)),
                      const SizedBox(height: 8),
                      if (_items.isEmpty) Text(l10n.memoryEmpty, style: ionText(size: 13)),
                      for (final item in _items)
                        ListTile(
                          contentPadding: EdgeInsets.zero,
                          title: Text(item.content, style: ionText(size: 13)),
                          trailing: IconButton(
                            key: Key('memory-delete-${item.id}'),
                            tooltip: l10n.memoryDeleteItem,
                            onPressed: () => _deleteItem(item),
                            icon: const Icon(Icons.close_rounded, size: 18),
                          ),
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
