part of 'document_studio_page.dart';

typedef _StudioContent = ({
  StudioSnapshot snapshot,
  String? htmlSource,
  bool useHtml,
});

_Json _encodeStudioContent(_StudioContent content) {
  final design = encodeStudioSnapshot(content.snapshot);
  final html = content.htmlSource;
  if (html != null) {
    design.addAll({
      'schema_version': 2,
      'mode': content.useHtml ? 'html' : 'visual',
      'html_source': html,
    });
  }
  return design;
}

_StudioContent _decodeStudioContent(Object? raw) {
  if (raw is Map<String, dynamic> && raw['schema_version'] == 2) {
    final mode = raw['mode'];
    final html = raw['html_source'];
    if ((mode != 'visual' && mode != 'html') || html is! String) {
      throw const StudioSnapshotException();
    }
    return (
      snapshot: decodeStudioSnapshot({
        'schema_version': studioSnapshotVersion,
        'nodes': raw['nodes'],
        if (raw.containsKey('paper')) 'paper': raw['paper'],
      }),
      htmlSource: html,
      useHtml: mode == 'html',
    );
  }
  return (
    snapshot: decodeStudioSnapshot(raw),
    htmlSource: null,
    useHtml: false,
  );
}

class _StudioDraft {
  _StudioDraft({_StudioContent? content, this.id, this.name, this.version})
    : document = content == null
          ? StudioDocument()
          : StudioDocument.fromSnapshot(content.snapshot),
      htmlSource = content?.htmlSource,
      useHtml = content?.useHtml ?? false {
    saved = this.content;
    savedName = name;
  }

  final StudioDocument document;
  final htmlDesign = _StudioHtmlDesign();
  String? htmlSource;
  String? pendingBlockHtml;
  String? blockHtmlError;
  bool useHtml;
  _StudioContent get content =>
      (snapshot: document.current, htmlSource: htmlSource, useHtml: useHtml);
  late _StudioContent saved;
  String? savedName;
  String? pendingName;
  String? requestId;
  int? id;
  int? version;
  String? name;

  bool get dirty =>
      pendingBlockHtml != null ||
      pendingName != null ||
      savedName != name ||
      saved.htmlSource != htmlSource ||
      saved.useHtml != useHtml ||
      saved.snapshot.paper != document.current.paper ||
      !mapEquals(saved.snapshot.nodes, document.current.nodes);
}

class _SavedDesign {
  _SavedDesign(_Json json)
    : id = json['id'] as int,
      version = json['version'] as int,
      name = json['name'] as String,
      content = _decodeStudioContent(json['design']);

  final int id, version;
  final String name;
  final _StudioContent content;
}

extension _StudioPersistence on _DocumentStudioPageState {
  String get _savedDesignsUrl => '$_url/document-studio/designs';

  _Json _designScope(StudioScope scope) => {
    'module_key': scope.module,
    if (scope.subtype != null) 'subtype': scope.subtype,
  };

  void _announce(String message) {
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
  }

  String _persistenceError(Object error, {required bool saving}) {
    final response = error is DioException ? error.response : null;
    final body = response?.data;
    final payload = body is Map ? body['error'] ?? body['detail'] : null;
    final reason = payload is Map ? payload['error'] ?? payload : null;
    final code = reason is Map ? reason['code'] : null;
    if (response?.statusCode == 409) return _t.docStudioSaveConflict;
    if (response?.statusCode == 403) return _t.docStudioSaveForbidden;
    if (code == 'DOCUMENT_STUDIO_UNSUPPORTED_VERSION' ||
        error is StudioSnapshotException && error.unsupported) {
      return _t.docStudioUnsupportedDesign;
    }
    if (code == 'DOCUMENT_STUDIO_INVALID_DESIGN' ||
        error is StudioSnapshotException) {
      return _t.docStudioInvalidDesign;
    }
    return saving ? _t.docStudioSaveFailed : _t.docStudioOpenFailed;
  }

  Future<String?> _askDesignName(String? initialName) => showDialog<String>(
    context: context,
    builder: (_) => _StudioNameDialog(t: _t, initialName: initialName),
  );

  Future<bool> _confirmDiscard() async =>
      await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: Text(_t.docStudioUnsaved),
          content: Text(_t.docStudioDiscardQuestion),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: Text(_t.cancel),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(context, true),
              child: Text(_t.docStudioDiscard),
            ),
          ],
        ),
      ) ??
      false;

  Future<void> _leaveStudio() async {
    if (_persistenceBusy || _confirmingLeave) return;
    _confirmingLeave = true;
    final leave = await _confirmDiscard();
    _confirmingLeave = false;
    if (!mounted || !leave) return;
    _refresh(() => _allowLeaving = true);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted && ModalRoute.of(context)?.isCurrent == true) {
        Navigator.of(context).pop();
      }
    });
  }

  Future<T> _storageRequest<T>(Future<T> Function() send) async {
    _refresh(() => _persistenceLoading = true);
    try {
      return await send();
    } finally {
      if (mounted) _refresh(() => _persistenceLoading = false);
    }
  }

  Future<void> _saveDesign() async {
    final scope = _scope;
    final draft = _draft;
    if (_persistenceBusy || scope == null || _catalog == null) return;
    if (!_applyPendingBlockHtml()) return;
    _refresh(() => _persistenceBusy = true);
    try {
      final name = draft.name ?? await _askDesignName(draft.pendingName);
      if (name == null || !mounted) return;
      final submitted = draft.content;
      final design = _encodeStudioContent(submitted);
      final id = draft.id;
      if (id == null) draft.pendingName = name;
      final options = Options(extra: {ApiClient.preserveRequestText: true});
      final response = await _storageRequest(
        () => id == null
            ? _api.post<_Json>(
                _savedDesignsUrl,
                query: _designScope(scope),
                options: options,
                data: {
                  'name': name,
                  'design': design,
                  'request_id': draft.requestId ??= const Uuid().v4(),
                },
              )
            : _api.put<_Json>(
                '$_savedDesignsUrl/$id',
                query: _designScope(scope),
                options: options,
                data: {
                  'name': name,
                  'design': design,
                  'expected_version': draft.version,
                },
              ),
      );
      if (!mounted) return;
      final saved = _SavedDesign(response.data!);
      final same =
          jsonEncode(design) == jsonEncode(_encodeStudioContent(saved.content));
      _refresh(() {
        draft
          ..id = saved.id
          ..version = saved.version
          ..name = name
          ..pendingName = null
          ..savedName = saved.name
          ..saved = same ? submitted : saved.content;
      });
      _announce(
        same && saved.name == name
            ? _t.docStudioSaved
            : _t.docStudioRetryNewerChanges,
      );
    } catch (error) {
      if (mounted) _announce(_persistenceError(error, saving: true));
    } finally {
      if (mounted) _refresh(() => _persistenceBusy = false);
    }
  }

  Future<void> _openDesign() async {
    final scope = _scope;
    if (_persistenceBusy || scope == null || _catalog == null) return;
    _refresh(() => _persistenceBusy = true);
    try {
      final query = _designScope(scope);
      final response = await _storageRequest(
        () => _api.get<_Json>(_savedDesignsUrl, query: query),
      );
      if (!mounted) return;
      final items = (response.data!['items'] as List).cast<_Json>();
      final id = await showDialog<int>(
        context: context,
        builder: (context) => SimpleDialog(
          title: Text(_t.docStudioOpenSaved),
          children: [
            if (items.isEmpty)
              Padding(
                padding: const EdgeInsets.all(24),
                child: Text(_t.docStudioNoSavedDesigns),
              ),
            for (final item in items)
              SimpleDialogOption(
                onPressed: () => Navigator.pop(context, item['id'] as int),
                child: Text(item['name'] as String),
              ),
            SimpleDialogOption(
              onPressed: () => Navigator.pop(context),
              child: Text(_t.cancel),
            ),
          ],
        ),
      );
      if (!mounted || id == null) return;
      if (_draft.dirty && !await _confirmDiscard()) return;
      if (!mounted) return;
      final detail = await _storageRequest(
        () => _api.get<_Json>('$_savedDesignsUrl/$id', query: query),
      );
      if (!mounted) return;
      final saved = _SavedDesign(detail.data!);
      _replaceDraft(
        scope,
        _StudioDraft(
          content: saved.content,
          id: saved.id,
          name: saved.name,
          version: saved.version,
        ),
      );
    } catch (error) {
      if (mounted) _announce(_persistenceError(error, saving: false));
    } finally {
      if (mounted) _refresh(() => _persistenceBusy = false);
    }
  }

  Future<void> _newDesign() async {
    final scope = _scope;
    if (_persistenceBusy || scope == null) return;
    _refresh(() => _persistenceBusy = true);
    try {
      if (_draft.dirty && !await _confirmDiscard()) return;
      if (mounted) _replaceDraft(scope, _StudioDraft());
    } finally {
      if (mounted) _refresh(() => _persistenceBusy = false);
    }
  }

  void _replaceDraft(StudioScope scope, _StudioDraft draft) => _refresh(() {
    _clearCanvasInteraction();
    _drafts[scope.id] = _draft = draft;
    _viewport = StudioViewport.desktop;
  });

  Widget _persistenceToolbar() => Material(
    color: Colors.white,
    child: Padding(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
      child: Wrap(
        spacing: 8,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          Text(_draft.name ?? _t.docStudioUntitled),
          if (_draft.dirty) Text(_t.docStudioUnsaved),
          TextButton.icon(
            onPressed: _persistenceBusy ? null : _newDesign,
            icon: const Icon(Icons.note_add_outlined),
            label: Text(_t.docStudioNewDesign),
          ),
          TextButton.icon(
            onPressed: _persistenceBusy ? null : _openDesign,
            icon: const Icon(Icons.folder_open_outlined),
            label: Text(_t.docStudioOpenSaved),
          ),
          FilledButton.tonalIcon(
            onPressed: _persistenceBusy || _draft.id != null && !_draft.dirty
                ? null
                : _saveDesign,
            icon: const Icon(Icons.save_outlined),
            label: Text(_t.docStudioSaveDesign),
          ),
        ],
      ),
    ),
  );
}

class _StudioNameDialog extends StatefulWidget {
  const _StudioNameDialog({required this.t, this.initialName});

  final AppLocalizations t;
  final String? initialName;

  @override
  State<_StudioNameDialog> createState() => _StudioNameDialogState();
}

class _StudioNameDialogState extends State<_StudioNameDialog> {
  late var _name = widget.initialName ?? '';

  void _submit() => Navigator.pop(context, _name);

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: Text(widget.t.docStudioSaveDesign),
    content: TextFormField(
      autofocus: true,
      initialValue: _name,
      maxLength: 160,
      decoration: InputDecoration(labelText: widget.t.docStudioDesignName),
      onChanged: (value) => setState(() => _name = value.trim()),
      onFieldSubmitted: (_) {
        if (_name.isNotEmpty) _submit();
      },
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: Text(widget.t.cancel),
      ),
      FilledButton(
        onPressed: _name.isEmpty ? null : _submit,
        child: Text(widget.t.docStudioSaveDesign),
      ),
    ],
  );
}
