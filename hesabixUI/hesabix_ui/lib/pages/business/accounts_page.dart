import 'dart:async';
import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/core/auth_store.dart';
import 'package:hesabix_ui/services/account_service.dart';
import '../../utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import '../../utils/tree_level_colors.dart';


class AccountNode {
	final String id;
	final String code;
	final String name;
	final String? accountType;
	final int? businessId;
	final List<AccountNode> children;
	final bool hasChildren;

	const AccountNode({
		required this.id,
		required this.code,
		required this.name,
		this.accountType,
		this.businessId,
		this.children = const [],
		this.hasChildren = false,
	});

	factory AccountNode.fromJson(Map<String, dynamic> json) {
		final rawChildren = (json['children'] as List?) ?? const [];
		final parsedChildren = rawChildren
			.map((c) => AccountNode.fromJson(Map<String, dynamic>.from(c as Map)))
			.toList();
		return AccountNode(
			id: (json['id']?.toString() ?? json['code']?.toString() ?? UniqueKey().toString()),
			code: json['code']?.toString() ?? '',
			name: json['name']?.toString() ?? '',
			accountType: json['account_type']?.toString(),
			businessId: json['business_id'] is int
				? (json['business_id'] as int)
				: (json['business_id'] != null ? int.tryParse(json['business_id'].toString()) : null),
			children: parsedChildren,
			hasChildren: (json['has_children'] == true) || parsedChildren.isNotEmpty,
		);
	}
}

class _VisibleNode {
	final AccountNode node;
	final int level;
	const _VisibleNode(this.node, this.level);
}

class AccountsPage extends StatefulWidget {
  final int businessId;
  final AuthStore authStore;
  const AccountsPage({super.key, required this.businessId, required this.authStore});

	@override
	State<AccountsPage> createState() => _AccountsPageState();
}

class _AccountsPageState extends State<AccountsPage> {
	bool _loading = true;
	String? _error;
	List<AccountNode> _roots = const [];
	final Set<String> _expandedIds = <String>{};
	
	// Search state
	final TextEditingController _searchController = TextEditingController();
	Timer? _searchDebounce;
	String? _searchQuery;
	bool _isSearchMode = false;
	List<AccountNode> _searchResults = const [];
	bool _searchLoading = false;

	@override
	void initState() {
		super.initState();
		_fetch();
	}
	
	@override
	void dispose() {
		_searchController.dispose();
		_searchDebounce?.cancel();
		super.dispose();
	}

	Future<void> _fetch() async {
		setState(() { _loading = true; _error = null; });
		try {
			final api = ApiClient();
			final res = await api.get('/api/v1/accounts/business/${widget.businessId}/tree');
			final items = (res.data['data']['items'] as List?) ?? const [];
			final parsed = items
				.map((n) => AccountNode.fromJson(Map<String, dynamic>.from(n as Map)))
				.toList();
			setState(() { _roots = parsed; });
		} catch (e) {
			if (!mounted) return;
			setState(() { _error = ErrorExtractor.forContext(e, context); });
		} finally {
			setState(() { _loading = false; });
		}
	}
	
	void _debounceSearch(String query) {
		_searchDebounce?.cancel();
		_searchDebounce = Timer(const Duration(milliseconds: 500), () {
			if (query.trim().isEmpty) {
				setState(() {
					_searchQuery = null;
					_isSearchMode = false;
					_searchResults = const [];
				});
				_fetch();
			} else {
				_performSearch(query.trim());
			}
		});
	}
	
	Future<void> _performSearch(String query) async {
		setState(() {
			_searchLoading = true;
			_searchQuery = query;
			_isSearchMode = true;
			_error = null;
		});
		
		try {
			final service = AccountService();
			final result = await service.searchAccounts(
				businessId: widget.businessId,
				searchQuery: query,
				limit: 100,
			);
			
			final items = (result['items'] as List?) ?? const [];
			final parsed = items
				.map((n) => AccountNode.fromJson(Map<String, dynamic>.from(n as Map)))
				.toList();
			
			setState(() {
				_searchResults = parsed;
				_searchLoading = false;
			});
		} catch (e) {
			if (!mounted) return;
			setState(() {
				_error = ErrorExtractor.forContext(e, context);
				_searchLoading = false;
			});
		}
	}
	
	void _clearSearch() {
		_searchController.clear();
		setState(() {
			_searchQuery = null;
			_isSearchMode = false;
			_searchResults = const [];
		});
		_fetch();
	}

	List<Map<String, String>> _flattenNodes() {
		final List<Map<String, String>> items = <Map<String, String>>[];
		void dfs(AccountNode n, int level) {
			items.add({
				"id": n.id,
				"title": ("\u200f" * level) + n.code + " - " + n.name,
				"business_id": n.businessId?.toString() ?? "",
				"has_children": n.hasChildren ? "1" : "0",
			});
			for (final c in n.children) {
				dfs(c, level + 1);
			}
		}
		for (final r in _roots) {
			dfs(r, 0);
		}
		return items;
	}

	String? _suggestNextCode({String? parentId}) {
		List<String> codes = <String>[];
		if (parentId == null || parentId.isEmpty) {
			codes = _roots.map((e) => e.code).toList();
		} else {
			AccountNode? find(AccountNode n) {
				if (n.id == parentId) return n;
				for (final c in n.children) {
					final x = find(c);
					if (x != null) return x;
				}
				return null;
			}
			AccountNode? parent;
			for (final r in _roots) {
				parent = find(r);
				if (parent != null) break;
			}
			if (parent != null) codes = parent.children.map((e) => e.code).toList();
		}
		final numeric = codes.map((c) => int.tryParse(c)).whereType<int>().toList();
		if (numeric.isEmpty) return null;
		final next = (numeric..sort()).last + 1;
		return next.toString();
	}

	Future<void> _openCreateDialog({AccountNode? parent}) async {
		final t = AppLocalizations.of(context);
		final codeCtrl = TextEditingController();
		final nameCtrl = TextEditingController();
		String? selectedType;
		String? selectedParentId = parent?.id;
		final parents = _flattenNodes();
		final result = await showDialog<bool>(
			context: context,
			builder: (ctx) {
				return AlertDialog(
					title: Text(t.addAccount),
					content: ConstrainedBox(
						constraints: const BoxConstraints(maxWidth: 460),
						child: SingleChildScrollView(
							child: Column(
								mainAxisSize: MainAxisSize.min,
								children: [
									Row(children: [
										Expanded(child: TextField(
											controller: codeCtrl,
											decoration: InputDecoration(labelText: t.code, prefixIcon: const Icon(Icons.numbers)),
										)),
										const SizedBox(width: 8),
										OutlinedButton.icon(
											onPressed: () {
												final s = _suggestNextCode(parentId: selectedParentId);
												if (s != null) codeCtrl.text = s;
											},
											icon: const Icon(Icons.auto_fix_high, size: 18),
											label: Text(AppLocalizations.of(context).acctPgSuggestCode),
										),
									]),
									const SizedBox(height: 10),
									TextField(
										controller: nameCtrl,
										decoration: InputDecoration(labelText: t.title, prefixIcon: const Icon(Icons.title)),
									),
									const SizedBox(height: 10),
									DropdownButtonFormField<String>(
										initialValue: selectedType,
										items: [
											DropdownMenuItem(value: 'bank', child: Text(AppLocalizations.of(context).accountTypeBank)),
											DropdownMenuItem(value: 'cash_register', child: Text(AppLocalizations.of(context).cashBox)),
											DropdownMenuItem(value: 'petty_cash', child: Text(AppLocalizations.of(context).fixedAssetsCounterpartyPetty)),
											DropdownMenuItem(value: 'check', child: Text(AppLocalizations.of(context).checks)),
											DropdownMenuItem(value: 'person', child: Text(AppLocalizations.of(context).person)),
											DropdownMenuItem(value: 'product', child: Text(AppLocalizations.of(context).product)),
											DropdownMenuItem(value: 'service', child: Text(AppLocalizations.of(context).serviceType)),
											DropdownMenuItem(value: 'accounting_document', child: Text(AppLocalizations.of(context).accountTypeAccountingDocument)),
										],
										onChanged: (v) { selectedType = v; },
										decoration: InputDecoration(labelText: t.type, prefixIcon: const Icon(Icons.category)),
									),
									const SizedBox(height: 10),
									DropdownButtonFormField<String>(
										initialValue: selectedParentId,
										items: [
											...(() {
												List<Map<String, String>> src = parents;
												if (parent != null) {
													return src.where((p) => p['id'] == parent.id).map((p) => DropdownMenuItem<String>(value: p["id"], child: Text(p["title"]!))).toList();
												}
												return src.where((p) {
													final bid = p['business_id'];
													final hc = p['has_children'];
													final isPublic = (bid == null || bid.isEmpty);
													final isSameBusiness = bid == widget.businessId.toString();
													return (isPublic && hc == '1') || isSameBusiness;
												}).map((p) => DropdownMenuItem<String>(value: p["id"], child: Text(p["title"]!))).toList();
											})(),
										],
										onChanged: parent != null ? null : (v) {
											selectedParentId = v;
											if ((codeCtrl.text).trim().isEmpty) {
												final s = _suggestNextCode(parentId: selectedParentId);
												if (s != null) codeCtrl.text = s;
											}
										},
										decoration: InputDecoration(labelText: AppLocalizations.of(context).acctPgParentAccount, prefixIcon: Icon(Icons.account_tree)),
									),
								],
							),
						),
					),
					actions: [
						TextButton(onPressed: () => Navigator.of(ctx).pop(false), child: Text(t.cancel)),
						FilledButton(
							onPressed: () async {
								final name = nameCtrl.text.trim();
								final code = codeCtrl.text.trim();
								final atype = (selectedType ?? '').trim();
								if (name.isEmpty || code.isEmpty || atype.isEmpty || selectedParentId == null || selectedParentId!.isEmpty) {
									return;
								}
								final Map<String, dynamic> payload = {
									"name": name,
									"code": code,
									"account_type": atype,
								};
								if (selectedParentId != null && selectedParentId!.isNotEmpty) {
									final pid = int.tryParse(selectedParentId!);
									if (pid != null) payload["parent_id"] = pid;
								}
								try {
									final api = ApiClient();
									await api.post(
										'/api/v1/accounts/business/${widget.businessId}/create',
										data: payload,
									);
									if (!ctx.mounted) return;
									Navigator.of(ctx).pop(true);
								} catch (e) {
									if (!ctx.mounted) return;
         SnackBarHelper.show(
         ctx,
         message: AppLocalizations.of(context).acctPgErrorCreatingAccountP0('${ErrorExtractor.forContext(e, ctx)}'),
       );
								}
							},
							child: Text(t.add),
						),
				],
				);
			},
		);
		if (result == true) {
			await _fetch();
		}
	}

	List<_VisibleNode> _buildVisibleNodes() {
		final List<_VisibleNode> result = <_VisibleNode>[];
		void dfs(AccountNode node, int level) {
			result.add(_VisibleNode(node, level));
			if (_expandedIds.contains(node.id)) {
				for (final child in node.children) {
					dfs(child, level + 1);
				}
			}
		}
		for (final r in _roots) {
			dfs(r, 0);
		}
		return result;
	}

	void _toggleExpand(AccountNode node) {
		setState(() {
			if (_expandedIds.contains(node.id)) {
				_expandedIds.remove(node.id);
			} else {
				if (node.hasChildren) {
					_expandedIds.add(node.id);
				}
			}
		});
	}

	Widget _buildTreeRow({
		required AppLocalizations t,
		required AccountNode node,
		required int level,
		required bool isExpanded,
		required bool canExpand,
	}) {
		final cs = Theme.of(context).colorScheme;
		final levelStyle = TreeLevelColors.styleFor(context, level);
		final titleStyle = TextStyle(
			fontWeight: canExpand ? FontWeight.w600 : FontWeight.w400,
		);
		final typeStyle = TextStyle(
			fontSize: 12,
			color: cs.onSurfaceVariant,
		);

		return Material(
			color: levelStyle.backgroundColor,
			child: InkWell(
				onTap: canExpand ? () => _toggleExpand(node) : null,
				child: DecoratedBox(
					decoration: BoxDecoration(
						border: BorderDirectional(
							start: BorderSide(
								color: levelStyle.accentColor,
								width: TreeLevelColors.accentBarWidth,
							),
							bottom: BorderSide(
								color: cs.outlineVariant.withValues(alpha: 0.12),
							),
						),
					),
					child: Padding(
						padding: const EdgeInsetsDirectional.only(end: 12, top: 6, bottom: 6),
						child: Row(
							children: [
								SizedBox(width: levelStyle.indent),
								SizedBox(
									width: 28,
									child: canExpand
										? IconButton(
											padding: EdgeInsets.zero,
											iconSize: 20,
											visualDensity: VisualDensity.compact,
											icon: Icon(isExpanded ? Icons.expand_more : Icons.chevron_right),
											onPressed: () => _toggleExpand(node),
										)
										: const SizedBox.shrink(),
								),
								if (node.businessId == null)
									SizedBox(
										width: 20,
										child: Icon(Icons.lock_outline, size: 16, color: cs.onSurfaceVariant),
									),
								Expanded(
									flex: 2,
									child: Text(node.code, style: titleStyle),
								),
								Expanded(flex: 5, child: Text(node.name, style: titleStyle)),
								Expanded(
									flex: 3,
									child: Text(_localizedAccountType(t, node.accountType), style: typeStyle),
								),
								SizedBox(
									width: 40,
									child: PopupMenuButton<String>(
										padding: EdgeInsets.zero,
										onSelected: (v) {
											if (v == 'add_child') _openCreateDialog(parent: node);
											if (v == 'edit') _openEditDialog(node);
											if (v == 'delete') _confirmDelete(node);
										},
										itemBuilder: (context) {
											final bool isOwned = node.businessId != null && node.businessId == widget.businessId;
											final bool canEdit = isOwned;
											final bool canDelete = isOwned && !node.hasChildren;
											final bool canAddChild = widget.authStore.canWriteSection('accounting') && ((node.businessId == null && node.hasChildren) || isOwned);
											final List<PopupMenuEntry<String>> items = <PopupMenuEntry<String>>[];
											if (canAddChild) {
												items.add(PopupMenuItem<String>(value: 'add_child', child: Text(AppLocalizations.of(context).acctPgAddSubAccount)));
											}
											if (canEdit) {
												items.add(PopupMenuItem<String>(value: 'edit', child: Text(AppLocalizations.of(context).reportTemplateEdit)));
											}
											if (canDelete) {
												items.add(PopupMenuItem<String>(value: 'delete', child: Text(AppLocalizations.of(context).reportTemplateDelete)));
											}
											if (items.isEmpty) {
												return [PopupMenuItem<String>(value: 'noop', enabled: false, child: Text(AppLocalizations.of(context).acctPgNotEditable))];
											}
											return items;
										},
									),
								),
							],
						),
					),
				),
			),
		);
	}

	Future<void> _openEditDialog(AccountNode node) async {
		final t = AppLocalizations.of(context);
		final codeCtrl = TextEditingController(text: node.code);
		final nameCtrl = TextEditingController(text: node.name);
		String? selectedType = node.accountType;
		final parents = _flattenNodes();
		String? selectedParentId;
		final result = await showDialog<bool>(
			context: context,
			builder: (ctx) {
				return AlertDialog(
					title: Text(t.edit),
					content: SingleChildScrollView(
						child: Column(
							mainAxisSize: MainAxisSize.min,
							children: [
								TextField(controller: codeCtrl, decoration: InputDecoration(labelText: t.code)),
								TextField(controller: nameCtrl, decoration: InputDecoration(labelText: t.title)),
								DropdownButtonFormField<String>(
									initialValue: selectedType,
									items: [
										DropdownMenuItem(value: 'bank', child: Text(AppLocalizations.of(context).accountTypeBank)),
										DropdownMenuItem(value: 'cash_register', child: Text(AppLocalizations.of(context).cashBox)),
										DropdownMenuItem(value: 'petty_cash', child: Text(AppLocalizations.of(context).fixedAssetsCounterpartyPetty)),
										DropdownMenuItem(value: 'check', child: Text(AppLocalizations.of(context).checks)),
										DropdownMenuItem(value: 'person', child: Text(AppLocalizations.of(context).person)),
										DropdownMenuItem(value: 'product', child: Text(AppLocalizations.of(context).product)),
										DropdownMenuItem(value: 'service', child: Text(AppLocalizations.of(context).serviceType)),
										DropdownMenuItem(value: 'accounting_document', child: Text(AppLocalizations.of(context).accountTypeAccountingDocument)),
									],
									onChanged: (v) { selectedType = v; },
									decoration: InputDecoration(labelText: t.type),
								),
								DropdownButtonFormField<String>(
									initialValue: selectedParentId,
									items: [
										DropdownMenuItem<String>(value: null, child: Text(AppLocalizations.of(context).acctPgNoParent)),
										...parents.where((p) {
											final bid = p['business_id'];
											return (bid == null || bid.isEmpty) || bid == widget.businessId.toString();
										}).map((p) => DropdownMenuItem<String>(value: p["id"], child: Text(p["title"]!))).toList(),
									],
									onChanged: (v) { selectedParentId = v; },
									decoration: InputDecoration(labelText: AppLocalizations.of(context).acctPgParentAccount),
								),
							],
						),
					),
					actions: [
						TextButton(onPressed: () => Navigator.of(ctx).pop(false), child: Text(t.cancel)),
						FilledButton(
							onPressed: () async {
								final name = nameCtrl.text.trim();
								final code = codeCtrl.text.trim();
								final atype = (selectedType ?? '').trim();
								if (name.isEmpty || code.isEmpty || atype.isEmpty) return;
								final Map<String, dynamic> payload = {"name": name, "code": code, "account_type": atype};
								if (selectedParentId != null && selectedParentId!.isNotEmpty) {
									final pid = int.tryParse(selectedParentId!);
									if (pid != null) payload["parent_id"] = pid;
								}
								try {
									final id = int.tryParse(node.id);
									if (id == null) return;
									final api = ApiClient();
									await api.put('/api/v1/accounts/account/$id', data: payload);
									if (!ctx.mounted) return;
									Navigator.of(ctx).pop(true);
								} catch (e) {
									if (!ctx.mounted) return;
         SnackBarHelper.show(
         ctx,
         message: AppLocalizations.of(context).acctPgErrorEditingAccountP0('${ErrorExtractor.forContext(e, ctx)}'),
       );
								}
							},
							child: Text(t.save),
						),
					],
				);
			},
		);
		if (result == true) {
			if (_isSearchMode && _searchQuery != null) {
				await _performSearch(_searchQuery!);
			} else {
				await _fetch();
			}
		}
	}

	Future<void> _confirmDelete(AccountNode node) async {
		final t = AppLocalizations.of(context);
		final id = int.tryParse(node.id);
		if (id == null) return;
		final ok = await showDialog<bool>(
			context: context,
			builder: (ctx) => AlertDialog(
				title: Text(t.delete),
				content: Text(AppLocalizations.of(context).acctPgAreYouSure),
				actions: [
					TextButton(onPressed: () => Navigator.of(ctx).pop(false), child: Text(t.cancel)),
					FilledButton(onPressed: () => Navigator.of(ctx).pop(true), child: Text(t.delete)),
				],
			),
		);
		if (ok == true) {
			if (!context.mounted) return;
			final ctx = context;
			try {
				final api = ApiClient();
				await api.delete('/api/v1/accounts/account/$id');
				if (_isSearchMode && _searchQuery != null) {
					await _performSearch(_searchQuery!);
				} else {
					await _fetch();
				}
			} catch (e) {
				if (!ctx.mounted) return;
    SnackBarHelper.show(
    ctx,
    message: AppLocalizations.of(context).acctPgErrorDeletingAccountP0('${ErrorExtractor.forContext(e, ctx)}'),
  );
			}
		}
	}

	String _localizedAccountType(AppLocalizations t, String? value) {
		if (value == null || value.isEmpty) return '-';
		String humanize(String v) {
			return v
				.split('_')
				.map((p) => p.isEmpty ? p : (p[0].toUpperCase() + p.substring(1)))
				.join(' ');
		}
		switch (value) {
			case 'bank':
				return t.accountTypeBank;
			case 'cash_register':
				return t.accountTypeCashRegister;
			case 'petty_cash':
				return t.accountTypePettyCash;
			case 'check':
				return t.accountTypeCheck;
			case 'person':
				return t.accountTypePerson;
			case 'product':
				return t.accountTypeProduct;
			case 'service':
				return t.accountTypeService;
			case 'accounting_document':
				return t.accountTypeAccountingDocument;
			default:
				return humanize(value);
		}
	}

	@override
	Widget build(BuildContext context) {
		final t = AppLocalizations.of(context);
		if (_loading && !_isSearchMode) return const Center(child: CircularProgressIndicator());
		if (_error != null && !_isSearchMode) return Center(child: Text(_error!));
		
		return Scaffold(
			appBar: AppBar(
				title: Text(t.chartOfAccounts),
				bottom: PreferredSize(
					preferredSize: const Size.fromHeight(60),
					child: Padding(
						padding: const EdgeInsets.all(8.0),
						child: Row(
							crossAxisAlignment: CrossAxisAlignment.center,
							children: [
								Expanded(
									child: TextField(
										controller: _searchController,
										decoration: InputDecoration(
											hintText: AppLocalizations.of(context).acctPgSearchAccountCodeAndName,
											prefixIcon: const Icon(Icons.search),
											border: OutlineInputBorder(
												borderRadius: BorderRadius.circular(8),
											),
											filled: true,
											fillColor: Theme.of(context).colorScheme.surface,
										),
										onChanged: _debounceSearch,
									),
								),
								SizedBox(
									width: 48,
									child: ListenableBuilder(
										listenable: _searchController,
										builder: (context, _) {
											if (_searchController.text.isEmpty) {
												return const SizedBox.shrink();
											}
											return IconButton(
												icon: const Icon(Icons.clear),
												onPressed: _clearSearch,
											);
										},
									),
								),
							],
						),
					),
				),
			),
			body: _isSearchMode ? _buildSearchResults(t) : _buildTreeView(t),
			floatingActionButton: widget.authStore.canWriteSection('accounting')
				? FloatingActionButton(
					onPressed: _openCreateDialog,
					child: const Icon(Icons.add),
				)
				: null,
		);
	}
	
	Widget _buildTreeView(AppLocalizations t) {
		if (_loading) return const Center(child: CircularProgressIndicator());
		if (_error != null) return Center(child: Text(_error!));
		
		final visible = _buildVisibleNodes();
		return Column(
			children: [
				Container(
					padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
					color: Theme.of(context).colorScheme.surfaceContainerHighest,
					child: Row(
						children: [
							const SizedBox(width: 28), // expander space
							Expanded(flex: 2, child: Text(t.code, style: const TextStyle(fontWeight: FontWeight.w600))),
							Expanded(flex: 5, child: Text(t.title, style: const TextStyle(fontWeight: FontWeight.w600))),
							Expanded(flex: 3, child: Text(t.type, style: const TextStyle(fontWeight: FontWeight.w600))),
						],
					),
				),
				Expanded(
					child: RefreshIndicator(
						onRefresh: _fetch,
						child: ListView.builder(
							itemCount: visible.length,
							itemBuilder: (context, index) {
								final item = visible[index];
								final node = item.node;
								final level = item.level;
								final isExpanded = _expandedIds.contains(node.id);
								final canExpand = node.hasChildren;
								return _buildTreeRow(
									t: t,
									node: node,
									level: level,
									isExpanded: isExpanded,
									canExpand: canExpand,
								);
							},
						),
					),
				),
			],
		);
	}
	
	Widget _buildSearchResults(AppLocalizations t) {
		if (_searchLoading) {
			return const Center(child: CircularProgressIndicator());
		}
		
		if (_error != null) {
			return Center(child: Text(_error!));
		}
		
		if (_searchResults.isEmpty) {
			return Center(
				child: Column(
					mainAxisAlignment: MainAxisAlignment.center,
					children: [
						Icon(Icons.search_off, size: 64, color: Colors.grey[400]),
						const SizedBox(height: 16),
						Text(
							AppLocalizations.of(context).businessesHubNoSearchResults,
							style: TextStyle(fontSize: 16, color: Colors.grey[600]),
						),
					],
				),
			);
		}
		
		return Column(
			children: [
				Container(
					padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
					color: Theme.of(context).colorScheme.surfaceContainerHighest,
					child: Row(
						children: [
							Expanded(flex: 2, child: Text(t.code, style: const TextStyle(fontWeight: FontWeight.w600))),
							Expanded(flex: 5, child: Text(t.title, style: const TextStyle(fontWeight: FontWeight.w600))),
							Expanded(flex: 3, child: Text(t.type, style: const TextStyle(fontWeight: FontWeight.w600))),
						],
					),
				),
				Expanded(
					child: ListView.builder(
						itemCount: _searchResults.length,
						itemBuilder: (context, index) {
							final node = _searchResults[index];
							return InkWell(
								child: Container(
									padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
									child: Row(
										children: [
											if (node.businessId == null) const SizedBox(width: 20, child: Icon(Icons.lock_outline, size: 16)),
											Expanded(flex: 2, child: Text(node.code, style: const TextStyle(fontFeatures: []))),
											Expanded(flex: 5, child: Text(node.name)),
											Expanded(flex: 3, child: Text(_localizedAccountType(t, node.accountType))),
											SizedBox(
												width: 40,
												child: PopupMenuButton<String>(
													padding: EdgeInsets.zero,
													onSelected: (v) {
														if (v == 'edit') _openEditDialog(node);
														if (v == 'delete') _confirmDelete(node);
													},
													itemBuilder: (context) {
														final bool isOwned = node.businessId != null && node.businessId == widget.businessId;
														final bool canEdit = isOwned;
														final bool canDelete = isOwned && !node.hasChildren;
														final List<PopupMenuEntry<String>> items = <PopupMenuEntry<String>>[];
														if (canEdit) {
															items.add(PopupMenuItem<String>(value: 'edit', child: Text(AppLocalizations.of(context).reportTemplateEdit)));
														}
														if (canDelete) {
															items.add(PopupMenuItem<String>(value: 'delete', child: Text(AppLocalizations.of(context).reportTemplateDelete)));
														}
														if (items.isEmpty) {
															return [PopupMenuItem<String>(value: 'noop', enabled: false, child: Text(AppLocalizations.of(context).acctPgNotEditable))];
														}
														return items;
													},
												),
											),
										],
									),
								),
							);
						},
					),
				),
			],
		);
	}
}


