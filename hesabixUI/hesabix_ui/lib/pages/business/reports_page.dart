import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';
import '../../core/business_nav.dart';
import '../../core/auth_store.dart';
import '../../services/marketplace_service.dart';
import '../../widgets/marketplace/plugin_marketplace_utils.dart';
import '../../widgets/permission/access_denied_page.dart';
import '../../theme/tokens/extensions.dart';

/// شناسهٔ سکشن «گزارش‌های ووکامرس» در فهرست گزارش‌ها؛ با `?section=` در مسیر `reports` هماهنگ است.
const String kReportsSectionWooCommerce = 'woocommerce_reports';

class ReportsPage extends StatefulWidget {
  const ReportsPage({
    super.key,
    required this.businessId,
    required this.authStore,
    this.initialSectionId,
  });

  final int businessId;
  final AuthStore authStore;

  /// اگر ست شود، پس از بارگذاری افزونه‌ها سکشن متناظر در فهرست گزارش‌ها انتخاب می‌شود (مثلاً [kReportsSectionWooCommerce]).
  final String? initialSectionId;

  @override
  State<ReportsPage> createState() => _ReportsPageState();
}

class _ReportsPageState extends State<ReportsPage> {
  static const _kFavKeyPrefix = 'reports_favorites';
  static const _kRecentKeyPrefix = 'reports_recent';

  final TextEditingController _searchController = TextEditingController();
  Timer? _searchDebounce;
  String _query = '';
  String _selectedSectionId = 'all';
  _DesktopSort _desktopSort = _DesktopSort.recommended;

  bool _marketplacePluginsResolved = false;
  final Set<String> _activeMarketplacePluginCodes = <String>{};

  bool _prefsLoaded = false;
  Set<String> _favorites = <String>{};
  List<String> _recent = <String>[];

  List<String> _reportKeywordsFromPipe(String raw) {
    return raw
        .split('|')
        .map((s) => s.trim())
        .where((s) => s.isNotEmpty)
        .toList();
  }

  void _tryApplyInitialSectionFromWidget() {
    final id = widget.initialSectionId?.trim();
    if (id == null || id.isEmpty) return;
    if (!_marketplacePluginsResolved) return;
    if (!mounted) return;
    final t = AppLocalizations.of(context);
    final sections = _buildData(context, t: t);
    if (!sections.any((s) => s.id == id)) return;
    if (_selectedSectionId == id) return;
    setState(() => _selectedSectionId = id);
  }

  @override
  void didUpdateWidget(covariant ReportsPage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.initialSectionId != widget.initialSectionId) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (!mounted) return;
        _tryApplyInitialSectionFromWidget();
      });
    }
  }

  @override
  void initState() {
    super.initState();
    _searchController.addListener(() {
      final raw = _searchController.text;
      _searchDebounce?.cancel();
      _searchDebounce = Timer(const Duration(milliseconds: 180), () {
        final q = _normalizeQuery(raw);
        if (!mounted || q == _query) return;
        setState(() => _query = q);
      });
    });
    _loadPrefs();
    _loadMarketplacePlugins();
  }

  Future<void> _loadMarketplacePlugins() async {
    try {
      final svc = MarketplaceService();
      final list = await svc.listBusinessPlugins(businessId: widget.businessId);
      final codes = activeMarketplacePluginCodes(list);
      if (!mounted) return;
      setState(() {
        _activeMarketplacePluginCodes
          ..clear()
          ..addAll(codes);
        _marketplacePluginsResolved = true;
      });
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (!mounted) return;
        _tryApplyInitialSectionFromWidget();
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _activeMarketplacePluginCodes.clear();
        _marketplacePluginsResolved = true;
      });
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (!mounted) return;
        _tryApplyInitialSectionFromWidget();
      });
    }
  }

  @override
  void dispose() {
    _searchDebounce?.cancel();
    _searchController.dispose();
    super.dispose();
  }

  String _normalizeQuery(String input) {
    var s = input.trim().toLowerCase();

    // Normalize Arabic/Persian variants
    s = s
        .replaceAll('ي', 'ی')
        .replaceAll('ك', 'ک')
        .replaceAll('ة', 'ه')
        .replaceAll('أ', 'ا')
        .replaceAll('إ', 'ا')
        .replaceAll('ؤ', 'و')
        .replaceAll('ئ', 'ی')
        .replaceAll('ٔ', '');

    // Remove Arabic diacritics
    s = s.replaceAll(RegExp(r'[\u064B-\u0652\u0670]'), '');

    // Normalize digits (Persian/Arabic → English)
    const fa = '۰۱۲۳۴۵۶۷۸۹';
    const ar = '٠١٢٣٤٥٦٧٨٩';
    for (var i = 0; i < 10; i++) {
      s = s.replaceAll(fa[i], '$i').replaceAll(ar[i], '$i');
    }

    // Normalize whitespace & ZWNJ
    s = s.replaceAll('\u200c', ' ');
    s = s.replaceAll(RegExp(r'\s+'), ' ');

    return s;
  }

  String _prefsScopeSuffix() {
    final userId = widget.authStore.currentUserId;
    final userPart = (userId == null) ? 'anon' : 'u$userId';
    return '${userPart}_b${widget.businessId}';
  }

  String _favoritesPrefsKey() => '${_kFavKeyPrefix}_${_prefsScopeSuffix()}';
  String _recentPrefsKey() => '${_kRecentKeyPrefix}_${_prefsScopeSuffix()}';

  Future<void> _loadPrefs() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final favRaw = prefs.getString(_favoritesPrefsKey());
      final recRaw = prefs.getString(_recentPrefsKey());

      final favList = (favRaw == null || favRaw.isEmpty)
          ? <dynamic>[]
          : (jsonDecode(favRaw) as List<dynamic>);
      final recList = (recRaw == null || recRaw.isEmpty)
          ? <dynamic>[]
          : (jsonDecode(recRaw) as List<dynamic>);

      final fav = favList.map((e) => '$e').where((e) => e.isNotEmpty).toSet();
      final rec = recList.map((e) => '$e').where((e) => e.isNotEmpty).toList();

      if (!mounted) return;
      setState(() {
        _favorites = fav;
        _recent = rec;
        _prefsLoaded = true;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _favorites = <String>{};
        _recent = <String>[];
        _prefsLoaded = true;
      });
    }
  }

  Future<void> _saveFavorites() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(
        _favoritesPrefsKey(),
        jsonEncode(_favorites.toList()..sort()),
      );
    } catch (_) {}
  }

  Future<void> _saveRecent() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(_recentPrefsKey(), jsonEncode(_recent));
    } catch (_) {}
  }

  void _toggleFavorite(String reportKey) {
    setState(() {
      if (_favorites.contains(reportKey)) {
        _favorites.remove(reportKey);
      } else {
        _favorites.add(reportKey);
      }
    });
    _saveFavorites();
  }

  void _recordRecent(String reportKey) {
    setState(() {
      _recent.remove(reportKey);
      _recent.insert(0, reportKey);
      if (_recent.length > 8) {
        _recent = _recent.take(8).toList();
      }
    });
    _saveRecent();
  }

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);

    if (!widget.authStore.canReadSection('reports')) {
      return AccessDeniedPage(message: t.accessDenied);
    }

    final width = MediaQuery.of(context).size.width;
    final isDesktop = width >= 900;

    final data = _buildData(context, t: t);
    final allItems = data.expand((s) => s.items).toList(growable: false);
    final itemsByKey = <String, _ReportLink>{
      for (final it in allItems) it.key: it,
    };

    final isSearching = _query.isNotEmpty;
    final filteredItems = isSearching
        ? _filterItems(allItems, query: _query)
        : allItems;

    final sectionTitleByItemKey = <String, String>{
      for (final s in data)
        for (final it in s.items) it.key: s.title,
    };

    final catalog = context.reportsCatalog;
    final content = Padding(
      padding: catalog.pagePadding,
      child: Column(
        children: [
          Expanded(
            child: CustomScrollView(
              slivers: [
                if (isDesktop)
                  SliverPersistentHeader(
                    pinned: true,
                    delegate: _PinnedHeaderDelegate(
                      height: isSearching
                          ? catalog.pinnedHeaderSearchOnly
                          : catalog.pinnedHeaderWithChips,
                      child: _buildDesktopPinnedHeader(
                        context,
                        data,
                        isSearching: isSearching,
                      ),
                    ),
                  )
                else ...[
                  SliverToBoxAdapter(child: _buildSearchBar(context)),
                  SliverToBoxAdapter(child: SizedBox(height: catalog.headerGap)),
                ],

                if (_prefsLoaded && !isSearching) ...[
                  SliverToBoxAdapter(
                    child: _buildQuickAccessSection(
                      context,
                      title: t.reportsFavoritesTitle,
                      icon: Icons.star_outline,
                      emptyMessage: t.reportsFavoritesEmptyMessage,
                      items: _favorites
                          .map((k) => itemsByKey[k])
                          .whereType<_ReportLink>()
                          .toList(),
                    ),
                  ),
                  SliverToBoxAdapter(child: SizedBox(height: catalog.sectionGap)),
                  SliverToBoxAdapter(
                    child: _buildQuickAccessSection(
                      context,
                      title: t.reportsRecentTitle,
                      icon: Icons.history,
                      emptyMessage: t.reportsRecentEmptyMessage,
                      items: _recent
                          .map((k) => itemsByKey[k])
                          .whereType<_ReportLink>()
                          .toList(),
                    ),
                  ),
                  SliverToBoxAdapter(child: SizedBox(height: catalog.blockGap)),
                ],

                if (isSearching) ...[
                  SliverToBoxAdapter(
                    child: _buildSearchResultsHeader(
                      context,
                      count: filteredItems.length,
                    ),
                  ),
                  SliverToBoxAdapter(child: SizedBox(height: catalog.headerGap)),
                  if (filteredItems.isEmpty)
                    SliverToBoxAdapter(
                      child: _buildEmptyState(
                        context,
                        message: t.reportsSearchNoResults,
                      ),
                    )
                  else
                    SliverList(
                      delegate: SliverChildBuilderDelegate(
                        (ctx, i) => _buildReportTile(ctx, filteredItems[i]),
                        childCount: filteredItems.length,
                      ),
                    ),
                ] else ...[
                  if (!isDesktop)
                    SliverList(
                      delegate: SliverChildBuilderDelegate(
                        (ctx, i) => _buildSectionTile(ctx, data[i]),
                        childCount: data.length,
                      ),
                    )
                  else
                    SliverList(
                      delegate: SliverChildListDelegate(
                        _buildDesktopSections(
                          context,
                          data,
                          sectionTitleByItemKey: sectionTitleByItemKey,
                        ),
                      ),
                    ),
                ],
              ],
            ),
          ),
        ],
      ),
    );

    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: BoxConstraints(maxWidth: catalog.pageMaxWidth),
            child: content,
          ),
        ),
      ),
    );
  }

  Widget _buildSearchBar(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final t = AppLocalizations.of(context);
    final catalog = context.reportsCatalog;
    final hasText = _searchController.text.trim().isNotEmpty;
    return SizedBox(
      height: catalog.searchHeight,
      child: TextField(
        controller: _searchController,
        textInputAction: TextInputAction.search,
        style: catalog.titleStyle(Theme.of(context).textTheme, color: cs.onSurface),
        decoration: InputDecoration(
          isDense: true,
          hintText: t.reportsSearchHint,
          hintStyle: catalog.subtitleStyle(Theme.of(context).textTheme, color: cs.onSurfaceVariant),
          prefixIcon: Icon(Icons.search, size: catalog.itemIconSize),
          prefixIconConstraints: BoxConstraints.tightFor(
            width: catalog.sortButtonSize,
            height: catalog.searchHeight,
          ),
          suffixIcon: !hasText
              ? null
              : IconButton(
                  tooltip: t.clear,
                  visualDensity: VisualDensity.compact,
                  style: catalog.iconButtonStyle(),
                  onPressed: () => _searchController.clear(),
                  icon: Icon(Icons.clear, size: catalog.itemIconSize),
                ),
          contentPadding: catalog.searchContentPadding,
          filled: true,
          fillColor: cs.surfaceContainerHighest.withValues(alpha: 0.35),
          border: OutlineInputBorder(
            borderRadius: BorderRadius.circular(catalog.searchRadius),
            borderSide: BorderSide.none,
          ),
        ),
      ),
    );
  }

  Widget _buildSearchResultsHeader(BuildContext context, {required int count}) {
    final cs = Theme.of(context).colorScheme;
    final t = AppLocalizations.of(context);
    final catalog = context.reportsCatalog;
    final textTheme = Theme.of(context).textTheme;
    return Row(
      children: [
        Icon(Icons.manage_search, color: cs.primary, size: catalog.itemIconSize),
        SizedBox(width: catalog.headerGap),
        Text(
          t.reportsSearchResults(count),
          style: catalog.sectionTitleStyle(textTheme, color: cs.onSurface),
        ),
      ],
    );
  }

  Widget _buildEmptyState(BuildContext context, {required String message}) {
    final cs = Theme.of(context).colorScheme;
    final catalog = context.reportsCatalog;
    return Padding(
      padding: EdgeInsets.symmetric(vertical: catalog.emptyStateVertical),
      child: Center(
        child: Text(
          message,
          style: catalog.subtitleStyle(Theme.of(context).textTheme, color: cs.onSurfaceVariant),
        ),
      ),
    );
  }

  Widget _buildQuickAccessSection(
    BuildContext context, {
    required String title,
    required IconData icon,
    required String emptyMessage,
    required List<_ReportLink> items,
  }) {
    final cs = Theme.of(context).colorScheme;
    final catalog = context.reportsCatalog;
    final textTheme = Theme.of(context).textTheme;
    return Card(
      child: Padding(
        padding: catalog.cardPadding,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(icon, color: cs.primary, size: catalog.itemIconSize),
                SizedBox(width: catalog.headerGap),
                Text(
                  title,
                  style: catalog.sectionTitleStyle(textTheme, color: cs.onSurface),
                ),
              ],
            ),
            SizedBox(height: catalog.headerGap),
            if (items.isEmpty)
              Padding(
                padding: EdgeInsets.symmetric(vertical: catalog.headerGap),
                child: Text(
                  emptyMessage,
                  style: catalog.subtitleStyle(textTheme, color: cs.onSurfaceVariant),
                ),
              )
            else
              Column(
                children: [
                  for (int i = 0; i < items.length; i++) ...[
                    _buildReportTile(context, items[i], wrapInCard: false),
                    if (i != items.length - 1)
                      Divider(
                        color: cs.outlineVariant.withValues(alpha: 0.5),
                        height: 1,
                      ),
                  ],
                ],
              ),
          ],
        ),
      ),
    );
  }

  Widget _buildSectionTile(BuildContext context, _ReportSection section) {
    final cs = Theme.of(context).colorScheme;
    final t = AppLocalizations.of(context);
    final catalog = context.reportsCatalog;
    final textTheme = Theme.of(context).textTheme;
    final width = MediaQuery.of(context).size.width;
    final columns = catalog.gridColumns(width);

    return Card(
      child: Theme(
        data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
        child: ExpansionTile(
          dense: true,
          visualDensity: VisualDensity.compact,
          tilePadding: catalog.expansionTilePadding,
          childrenPadding: catalog.expansionChildrenPadding,
          initiallyExpanded: section.initiallyExpanded,
          leading: Icon(section.icon, color: cs.primary, size: catalog.itemIconSize),
          title: Text(
            section.title,
            style: catalog.sectionTitleStyle(textTheme, color: cs.onSurface),
          ),
          subtitle: Text(
            t.reportsSectionCount(section.items.length),
            style: catalog.subtitleStyle(textTheme, color: cs.onSurfaceVariant),
          ),
          children: [
            columns == 1
                ? Column(
                    children: section.items
                        .map((e) => _buildReportTile(context, e))
                        .toList(),
                  )
                : GridView.builder(
                    shrinkWrap: true,
                    physics: const NeverScrollableScrollPhysics(),
                    itemCount: section.items.length,
                    gridDelegate: catalog.gridDelegate(width),
                    itemBuilder: (ctx, i) =>
                        _buildReportCardCompact(ctx, section.items[i]),
                  ),
          ],
        ),
      ),
    );
  }

  Widget _buildReportCardCompact(
    BuildContext context,
    _ReportLink item, {
    String? subtitleOverride,
  }) {
    final cs = Theme.of(context).colorScheme;
    final t = AppLocalizations.of(context);
    final catalog = context.reportsCatalog;
    final textTheme = Theme.of(context).textTheme;
    final canOpen = _canOpen(item);
    final disabledFg = cs.onSurfaceVariant.withValues(alpha: 0.75);
    final fg = canOpen ? cs.onSurface : disabledFg;
    final iconColor = canOpen ? cs.primary : disabledFg;
    return InkWell(
      borderRadius: BorderRadius.circular(catalog.itemRadius),
      onTap: canOpen
          ? () => _openReport(context, item)
          : () => _showAccessDenied(context, t),
      child: Container(
        decoration: BoxDecoration(
          color: cs.surface,
          borderRadius: BorderRadius.circular(catalog.itemRadius),
          border: Border.all(color: cs.outlineVariant.withValues(alpha: 0.5)),
        ),
        padding: catalog.itemPadding,
        child: Row(
          children: [
            Icon(item.icon, color: iconColor, size: catalog.itemIconSize),
            SizedBox(width: catalog.headerGap),
            Expanded(
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    item.title,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: catalog.titleStyle(textTheme, color: fg),
                  ),
                  Text(
                    subtitleOverride ?? item.subtitle,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: catalog.subtitleStyle(textTheme, color: disabledFg),
                  ),
                ],
              ),
            ),
            if (!canOpen) ...[
              Tooltip(
                message: t.accessDenied,
                child: Icon(Icons.lock_outline, color: disabledFg, size: catalog.lockIconSize),
              ),
              SizedBox(width: catalog.headerGap),
            ],
            IconButton(
              tooltip: _favorites.contains(item.key)
                  ? t.reportsRemoveFromFavorites
                  : t.reportsAddToFavorites,
              visualDensity: VisualDensity.compact,
              style: catalog.iconButtonStyle(),
              onPressed: canOpen ? () => _toggleFavorite(item.key) : null,
              icon: Icon(
                _favorites.contains(item.key) ? Icons.star : Icons.star_border,
                color: cs.primary,
                size: catalog.starIconSize,
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildReportTile(
    BuildContext context,
    _ReportLink item, {
    bool wrapInCard = true,
  }) {
    final cs = Theme.of(context).colorScheme;
    final t = AppLocalizations.of(context);
    final catalog = context.reportsCatalog;
    final textTheme = Theme.of(context).textTheme;
    final canOpen = _canOpen(item);
    final isRtl = Directionality.of(context) == TextDirection.rtl;
    final chevron = isRtl ? Icons.chevron_left : Icons.chevron_right;
    final titleColor = canOpen
        ? cs.onSurface
        : cs.onSurfaceVariant.withValues(alpha: 0.9);
    final tile = ListTile(
      enabled: canOpen,
      dense: true,
      visualDensity: VisualDensity.compact,
      minLeadingWidth: catalog.itemIconSize + 4,
      contentPadding: wrapInCard ? catalog.tileContentPadding : EdgeInsets.zero,
      leading: Icon(
        item.icon,
        size: catalog.itemIconSize,
        color: canOpen
            ? cs.primary
            : cs.onSurfaceVariant.withValues(alpha: 0.8),
      ),
      title: Text(
        item.title,
        style: catalog.titleStyle(textTheme, color: titleColor),
      ),
      subtitle: Text(
        item.subtitle,
        style: catalog.subtitleStyle(textTheme, color: cs.onSurfaceVariant),
      ),
      trailing: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (!canOpen) ...[
            Tooltip(
              message: t.accessDenied,
              child: Icon(
                Icons.lock_outline,
                size: catalog.lockIconSize,
                color: cs.onSurfaceVariant,
              ),
            ),
            SizedBox(width: catalog.headerGap),
          ],
          IconButton(
            tooltip: _favorites.contains(item.key)
                ? t.reportsRemoveFromFavorites
                : t.reportsAddToFavorites,
            visualDensity: VisualDensity.compact,
            style: catalog.iconButtonStyle(),
            onPressed: canOpen ? () => _toggleFavorite(item.key) : null,
            icon: Icon(
              _favorites.contains(item.key) ? Icons.star : Icons.star_border,
              color: cs.primary,
              size: catalog.starIconSize,
            ),
          ),
          Icon(chevron, size: catalog.chevronSize, color: cs.onSurfaceVariant),
        ],
      ),
      onTap: canOpen
          ? () => _openReport(context, item)
          : () => _showAccessDenied(context, t),
    );

    if (!wrapInCard) return tile;
    return Card(
      margin: EdgeInsets.only(bottom: catalog.sectionGap),
      child: tile,
    );
  }

  void _openReport(BuildContext context, _ReportLink item) {
    final t = AppLocalizations.of(context);
    if (!_canOpen(item)) return _showAccessDenied(context, t);
    _recordRecent(item.key);
    final prefix = '/business/${widget.businessId}/';
    var target = item.route;
    if (target.startsWith(prefix) && !target.contains('/tab')) {
      final tail = target.substring(prefix.length);
      target = context.businessPanelUrl(widget.businessId, tail);
    }
    context.go(target);
  }

  Widget _buildSectionChips(
    BuildContext context,
    List<_ReportSection> sections,
  ) {
    final t = AppLocalizations.of(context);
    final cs = Theme.of(context).colorScheme;
    final catalog = context.reportsCatalog;
    final textTheme = Theme.of(context).textTheme;

    Widget chip(String id, String label) {
      final selected = _selectedSectionId == id;
      return FilterChip(
        visualDensity: VisualDensity.compact,
        materialTapTargetSize: MaterialTapTargetSize.shrinkWrap,
        padding: catalog.chipPadding,
        labelPadding: catalog.chipLabelPadding,
        label: Text(
          label,
          style: catalog.chipLabelStyle(
            textTheme,
            color: selected ? cs.onPrimaryContainer : cs.onSurface,
          ),
        ),
        selected: selected,
        onSelected: (_) => setState(() => _selectedSectionId = id),
        selectedColor: cs.primaryContainer,
        checkmarkColor: cs.onPrimaryContainer,
      );
    }

    final chips = <Widget>[
      chip('all', t.all),
      ...sections.map((s) => chip(s.id, s.title)),
    ];

    return SizedBox(
      height: catalog.chipRowHeight,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        itemCount: chips.length,
        separatorBuilder: (_, __) => SizedBox(width: catalog.chipSpacing),
        itemBuilder: (_, i) => chips[i],
      ),
    );
  }

  Widget _buildDesktopPinnedHeader(
    BuildContext context,
    List<_ReportSection> sections, {
    required bool isSearching,
  }) {
    final t = AppLocalizations.of(context);
    final cs = Theme.of(context).colorScheme;
    final catalog = context.reportsCatalog;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Expanded(child: _buildSearchBar(context)),
            SizedBox(width: catalog.headerGap),
            PopupMenuButton<_DesktopSort>(
              tooltip: t.reportsSortTooltip,
              onSelected: (v) => setState(() => _desktopSort = v),
              itemBuilder: (ctx) => [
                PopupMenuItem(
                  value: _DesktopSort.recommended,
                  child: Text(t.reportsSortDefault),
                ),
                PopupMenuItem(
                  value: _DesktopSort.alphabetical,
                  child: Text(t.reportsSortAlphabetical),
                ),
              ],
              child: Container(
                height: catalog.sortButtonSize,
                width: catalog.sortButtonSize,
                decoration: BoxDecoration(
                  color: cs.surfaceContainerHighest.withValues(alpha: 0.35),
                  borderRadius: BorderRadius.circular(catalog.searchRadius),
                ),
                child: Icon(Icons.sort, color: cs.onSurfaceVariant, size: catalog.itemIconSize),
              ),
            ),
          ],
        ),
        SizedBox(height: catalog.headerGap),
        if (!isSearching) _buildSectionChips(context, sections),
      ],
    );
  }

  List<Widget> _buildDesktopSections(
    BuildContext context,
    List<_ReportSection> sections, {
    required Map<String, String> sectionTitleByItemKey,
  }) {
    final selected = _selectedSectionId;
    if (selected == 'all') {
      final all = sections.expand((s) => s.items).toList(growable: false);
      final sorted = _sortForDesktop(all);
      return <Widget>[
        _buildDesktopSectionHeader(
          context,
          title: AppLocalizations.of(context).reports,
          icon: Icons.assessment,
          count: sorted.length,
        ),
        SizedBox(height: context.reportsCatalog.headerGap),
        _buildDesktopAllGrid(
          context,
          sorted,
          sectionTitleByItemKey: sectionTitleByItemKey,
        ),
      ];
    }

    final s = sections
        .where((e) => e.id == selected)
        .cast<_ReportSection?>()
        .firstWhere((e) => e != null, orElse: () => null);
    if (s == null) {
      return <Widget>[
        _buildEmptyState(
          context,
          message: AppLocalizations.of(context).reportsSearchNoResults,
        ),
      ];
    }
    final sorted = _sortForDesktop(s.items);
    return <Widget>[
      _buildDesktopSectionHeader(
        context,
        title: s.title,
        icon: s.icon,
        count: sorted.length,
      ),
      SizedBox(height: context.reportsCatalog.headerGap),
      _buildDesktopSectionGrid(context, sorted),
    ];
  }

  List<_ReportLink> _sortForDesktop(List<_ReportLink> items) {
    if (_desktopSort == _DesktopSort.recommended) return items;
    final copy = items.toList(growable: false);
    copy.sort(
      (a, b) => _normalizeQuery(a.title).compareTo(_normalizeQuery(b.title)),
    );
    return copy;
  }

  Widget _buildDesktopSectionHeader(
    BuildContext context, {
    required String title,
    required IconData icon,
    required int count,
  }) {
    final t = AppLocalizations.of(context);
    final cs = Theme.of(context).colorScheme;
    final catalog = context.reportsCatalog;
    final textTheme = Theme.of(context).textTheme;
    return Padding(
      padding: EdgeInsets.symmetric(vertical: catalog.headerGap / 2),
      child: Row(
        children: [
          Icon(icon, color: cs.primary, size: catalog.itemIconSize),
          SizedBox(width: catalog.headerGap),
          Expanded(
            child: Text(
              title,
              style: catalog.sectionTitleStyle(textTheme, color: cs.onSurface),
            ),
          ),
          Text(
            t.reportsSectionCount(count),
            style: catalog.subtitleStyle(textTheme, color: cs.onSurfaceVariant),
          ),
        ],
      ),
    );
  }

  Widget _buildDesktopSectionGrid(
    BuildContext context,
    List<_ReportLink> items,
  ) {
    final catalog = context.reportsCatalog;
    final width = MediaQuery.of(context).size.width;
    return GridView.builder(
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      itemCount: items.length,
      gridDelegate: catalog.gridDelegate(width),
      itemBuilder: (ctx, i) => _buildReportCardCompact(ctx, items[i]),
    );
  }

  Widget _buildDesktopAllGrid(
    BuildContext context,
    List<_ReportLink> items, {
    required Map<String, String> sectionTitleByItemKey,
  }) {
    final catalog = context.reportsCatalog;
    final width = MediaQuery.of(context).size.width;
    return GridView.builder(
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      itemCount: items.length,
      gridDelegate: catalog.gridDelegate(width),
      itemBuilder: (ctx, i) {
        final it = items[i];
        final sec = sectionTitleByItemKey[it.key];
        final subtitle = (sec == null || sec.isEmpty)
            ? it.subtitle
            : '$sec • ${it.subtitle}';
        return _buildReportCardCompact(ctx, it, subtitleOverride: subtitle);
      },
    );
  }

  List<_ReportLink> _filterItems(
    List<_ReportLink> items, {
    required String query,
  }) {
    final q = _normalizeQuery(query);
    final t = AppLocalizations.of(context);
    return items.where((e) {
      final hay = <String>[
        e.title,
        e.subtitle,
        ..._keywordsForSearch(e, t),
      ].join(' ');
      return _normalizeQuery(hay).contains(q);
    }).toList();
  }

  List<String> _keywordsForSearch(_ReportLink item, AppLocalizations t) {
    // در فارسی، جستجو را گسترده نگه می‌داریم (کاربر ممکن است اصطلاحات انگلیسی هم وارد کند)
    if (t.localeName.startsWith('fa')) {
      return item.keywords;
    }
    // در سایر زبان‌ها، کلیدواژه‌های فارسی را حذف می‌کنیم تا جستجو طبیعی‌تر باشد
    final faChars = RegExp(r'[\u0600-\u06FF]');
    return item.keywords
        .where((k) => !faChars.hasMatch(k))
        .toList(growable: false);
  }

  bool _canOpen(_ReportLink item) {
    if (item.marketplacePluginCode != null) {
      if (!_marketplacePluginsResolved) return false;
      if (!_activeMarketplacePluginCodes.contains(
        item.marketplacePluginCode!,
      )) {
        return false;
      }
    }

    // هماهنگ با سایر بخش‌ها: مالک همه دسترسی‌ها را دارد
    if (widget.authStore.currentBusiness?.isOwner == true) {
      return true;
    }

    bool allow(String? section, String action) {
      if (section == null || section.isEmpty) return true;
      return widget.authStore.hasBusinessPermission(section, action);
    }

    if (!allow(item.permissionSection, item.permissionAction)) return false;
    if (!allow(item.permissionSection2, item.permissionAction2)) return false;
    return true;
  }

  bool _marketplacePluginActive(String code) {
    return _marketplacePluginsResolved &&
        _activeMarketplacePluginCodes.contains(code);
  }

  bool _sectionVisibleForPlugins(_ReportSection section) {
    final pluginItems = section.items
        .where((i) => i.marketplacePluginCode != null)
        .toList();
    if (pluginItems.isEmpty) return true;
    if (pluginItems.length != section.items.length) return true;
    return pluginItems.any(
      (i) => _marketplacePluginActive(i.marketplacePluginCode!),
    );
  }

  void _showAccessDenied(BuildContext context, AppLocalizations t) {
    ScaffoldMessenger.of(
      context,
    ).showSnackBar(SnackBar(content: Text(t.accessDenied)));
  }

  List<_ReportSection> _buildData(
    BuildContext context, {
    required AppLocalizations t,
  }) {
    final b = widget.businessId;
    final sections = <_ReportSection>[
      _ReportSection(
        id: 'general',
        title: t.reportsGeneralSection,
        icon: Icons.assessment,
        initiallyExpanded: true,
        items: [
          _ReportLink(
            key: 'kardex',
            title: t.kardexDocuments,
            subtitle: t.reportsKardexSubtitle,
            icon: Icons.view_kanban,
            route: '/business/$b/reports/kardex',
            keywords: [AppLocalizations.of(context).rptLeftKardex, 'kardex', AppLocalizations.of(context).rptLeftDetail, AppLocalizations.of(context).rptLeftTransaction],
            permissionSection: 'reports',
          ),
          _ReportLink(
            key: 'hscript_builder',
            title: t.reportsHscriptTitle,
            subtitle: t.reportsHscriptSubtitle,
            icon: Icons.code,
            route: '/business/$b/hscript',
            keywords: _reportKeywordsFromPipe(t.reportsHscriptKeywords),
            permissionSection: 'reports',
          ),
        ],
      ),
      _ReportSection(
        id: 'people',
        title: t.reportsPeopleSection,
        icon: Icons.people_outline,
        items: [
          _ReportLink(
            key: 'installments',
            title: t.installmentsReportTitle,
            subtitle: t.reportsInstallmentsSubtitle,
            icon: Icons.payments_outlined,
            route: '/business/$b/installments-report',
            keywords: [AppLocalizations.of(context).loanFacilityScheduleSection, AppLocalizations.of(context).distributionChequeDueDate],
            permissionSection: 'invoices',
          ),
          _ReportLink(
            key: 'debtors',
            title: t.reportsDebtorsTitle,
            subtitle: t.reportsDebtorsSubtitle,
            icon: Icons.trending_down,
            route: '/business/$b/reports/debtors',
            keywords: [AppLocalizations.of(context).debit, 'debtors'],
            permissionSection: 'people',
          ),
          _ReportLink(
            key: 'creditors',
            title: t.reportsCreditorsTitle,
            subtitle: t.reportsCreditorsSubtitle,
            icon: Icons.trending_up,
            route: '/business/$b/reports/creditors',
            keywords: [AppLocalizations.of(context).credit, 'creditors'],
            permissionSection: 'people',
          ),
          _ReportLink(
            key: 'ar_aging',
            title: t.reportsArAgingTitle,
            subtitle: t.reportsArAgingSubtitle,
            icon: Icons.timelapse_outlined,
            route: '/business/$b/reports/ar-aging',
            keywords: _reportKeywordsFromPipe(t.reportsArAgingKeywords),
            permissionSection: 'people',
            marketplacePluginCode: kAdvancedAccountingPluginCode,
          ),
          _ReportLink(
            key: 'ap_aging',
            title: t.reportsApAgingTitle,
            subtitle: t.reportsApAgingSubtitle,
            icon: Icons.history_toggle_off_outlined,
            route: '/business/$b/reports/ap-aging',
            keywords: _reportKeywordsFromPipe(t.reportsApAgingKeywords),
            permissionSection: 'people',
            marketplacePluginCode: kAdvancedAccountingPluginCode,
          ),
          _ReportLink(
            key: 'person_balances_by_currency',
            title: t.reportsPersonBalancesByCurrencyTitle,
            subtitle: t.reportsPersonBalancesByCurrencySubtitle,
            icon: Icons.currency_exchange_outlined,
            route: '/business/$b/reports/person-balances-by-currency',
            keywords: _reportKeywordsFromPipe(t.reportsPersonBalancesByCurrencyKeywords),
            permissionSection: 'people',
            marketplacePluginCode: kAdvancedAccountingPluginCode,
          ),
          _ReportLink(
            key: 'people_transactions',
            title: t.reportsPeopleTransactionsTitle,
            subtitle: t.reportsPeopleTransactionsSubtitle,
            icon: Icons.receipt_long,
            route: '/business/$b/reports/people-transactions',
            keywords: [
              AppLocalizations.of(context).rptLeftTransaction,
              AppLocalizations.of(context).repairShopReceived,
              AppLocalizations.of(context).installmentsTablePaid,
              AppLocalizations.of(context).rptLeftSubsidiary,
              AppLocalizations.of(context).rptLeftFullSubsidiary,
              AppLocalizations.of(context).fixedAssetsCounterparty,
              AppLocalizations.of(context).docDlgAccountCard,
              AppLocalizations.of(context).rptLeftPurchaseDetail,
              AppLocalizations.of(context).rptLeftSalesDetail,
              AppLocalizations.of(context).rptLeftSupplier,
              AppLocalizations.of(context).personTypeCustomer,
            ],
            permissionSection: 'people_transactions',
          ),
        ],
      ),
      _ReportSection(
        id: 'distribution',
        title: t.reportsDistributionSection,
        icon: Icons.local_shipping_outlined,
        items: [
          _ReportLink(
            key: 'distribution_dashboard',
            title: t.reportsDistributionDashboardTitle,
            subtitle: t.reportsDistributionDashboardSubtitle,
            icon: Icons.analytics_outlined,
            route: '/business/$b/reports/distribution-dashboard',
            keywords: [AppLocalizations.of(context).rptLeftVisit, AppLocalizations.of(context).aNotificationEventTypesAdminDistribution, AppLocalizations.of(context).distributionTabReturns, 'distribution'],
            permissionSection: 'distribution',
            marketplacePluginCode: 'distribution',
          ),
        ],
      ),
      _ReportSection(
        id: 'products',
        title: t.reportsProductsSection,
        icon: Icons.inventory_2_outlined,
        items: [
          _ReportLink(
            key: 'item_movements',
            title: t.reportsItemMovementsTitle,
            subtitle: t.reportsItemMovementsSubtitle,
            icon: Icons.sync_alt,
            route: '/business/$b/reports/item-movements',
            keywords: [AppLocalizations.of(context).reportsItemMovementsTitle, 'movements'],
            permissionSection: 'products',
          ),
          _ReportLink(
            key: 'inventory_kardex',
            title: t.reportsInventoryKardexTitle,
            subtitle: t.reportsInventoryKardexSubtitle,
            icon: Icons.storage,
            route: '/business/$b/reports/inventory-kardex',
            keywords: [AppLocalizations.of(context).rptLeftKardex2, AppLocalizations.of(context).advancedProductionColWarehouse, 'fifo', 'lifo'],
            permissionSection: 'warehouses',
          ),
          _ReportLink(
            key: 'inventory_stock',
            title: t.reportsInventoryStockTitle,
            subtitle: t.reportsInventoryStockSubtitle,
            icon: Icons.inventory_2_outlined,
            route: '/business/$b/reports/inventory-stock',
            keywords: [AppLocalizations.of(context).inventory, AppLocalizations.of(context).advancedProductionColWarehouse],
            permissionSection: 'warehouses',
          ),
          _ReportLink(
            key: 'stock_count',
            title: t.reportsStockCountTitle,
            subtitle: t.reportsStockCountSubtitle,
            icon: Icons.inventory,
            route: '/business/$b/reports/stock-count',
            keywords: [AppLocalizations.of(context).rptLeftStockCount, AppLocalizations.of(context).docTypeAdjustment],
            permissionSection: 'warehouse_transfers',
          ),
          _ReportLink(
            key: 'sales_by_product',
            title: t.reportsSalesByProductTitle,
            subtitle: t.reportsSalesByProductSubtitle,
            icon: Icons.shopping_cart_checkout,
            route: '/business/$b/reports/sales-by-product',
            keywords: [AppLocalizations.of(context).sales, AppLocalizations.of(context).product],
            permissionSection: 'invoices',
          ),
        ],
      ),
      _ReportSection(
        id: 'warehouse',
        title: t.reportsWarehouseSection,
        icon: Icons.warehouse_outlined,
        items: [
          _ReportLink(
            key: 'warehouse_documents_summary',
            title: t.reportsWarehouseDocumentsSummaryTitle,
            subtitle: t.reportsWarehouseDocumentsSummarySubtitle,
            icon: Icons.summarize,
            route: '/business/$b/reports/warehouse-documents-summary',
            keywords: [AppLocalizations.of(context).rptLeftTransfer, AppLocalizations.of(context).aZohalStatisticsPageSummary],
            permissionSection: 'warehouse_transfers',
          ),
          _ReportLink(
            key: 'slow_moving_items',
            title: t.reportsSlowMovingItemsTitle,
            subtitle: t.reportsSlowMovingItemsSubtitle,
            icon: Icons.trending_down,
            route: '/business/$b/reports/slow-moving-items',
            keywords: [AppLocalizations.of(context).rptLeftSlowMoving, AppLocalizations.of(context).rptLeftNonMoving],
            permissionSection: 'products',
          ),
          _ReportLink(
            key: 'critical_stock',
            title: t.reportsCriticalStockTitle,
            subtitle: t.reportsCriticalStockSubtitle,
            icon: Icons.warning_amber,
            route: '/business/$b/reports/critical-stock',
            keywords: [AppLocalizations.of(context).notificationCenterLevelCritical, AppLocalizations.of(context).rptLeftShortage],
            permissionSection: 'products',
          ),
          _ReportLink(
            key: 'expiry_stock',
            title: t.reportsExpiryStockTitle,
            subtitle: t.reportsExpiryStockSubtitle,
            icon: Icons.event_busy,
            route: '/business/$b/reports/expiry-stock',
            keywords: [AppLocalizations.of(context).personShareExpiry, AppLocalizations.of(context).rptLeftLot, AppLocalizations.of(context).expiryColManufacturing, AppLocalizations.of(context).rptLeftPerishable, 'expiry', 'lot'],
            permissionSection: 'products',
          ),
          _ReportLink(
            key: 'inter_warehouse_transfers',
            title: t.reportsInterWarehouseTransfersTitle,
            subtitle: t.reportsInterWarehouseTransfersSubtitle,
            icon: Icons.swap_horiz,
            route: '/business/$b/reports/inter-warehouse-transfers',
            keywords: [AppLocalizations.of(context).transfers, AppLocalizations.of(context).rptLeftInterWarehouse],
            permissionSection: 'warehouse_transfers',
          ),
          _ReportLink(
            key: 'adjustment_documents',
            title: t.reportsAdjustmentDocumentsTitle,
            subtitle: t.reportsAdjustmentDocumentsSubtitle,
            icon: Icons.tune,
            route: '/business/$b/reports/adjustment-documents',
            keywords: [AppLocalizations.of(context).docTypeAdjustment, AppLocalizations.of(context).rpDifference],
            permissionSection: 'warehouse_transfers',
          ),
          _ReportLink(
            key: 'warehouse_performance',
            title: t.reportsWarehousePerformanceTitle,
            subtitle: t.reportsWarehousePerformanceSubtitle,
            icon: Icons.analytics,
            route: '/business/$b/reports/warehouse-performance',
            keywords: [AppLocalizations.of(context).workflowPerformance, AppLocalizations.of(context).advancedProductionColWarehouse],
            permissionSection: 'warehouses',
          ),
          _ReportLink(
            key: 'product_movement_history',
            title: t.reportsProductMovementHistoryTitle,
            subtitle: t.reportsProductMovementHistorySubtitle,
            icon: Icons.history,
            route: '/business/$b/reports/product-movement-history',
            keywords: [AppLocalizations.of(context).history, AppLocalizations.of(context).rptLeftItemMovement],
            permissionSection: 'products',
          ),
          _ReportLink(
            key: 'inventory_valuation',
            title: t.reportsInventoryValuationTitle,
            subtitle: t.reportsInventoryValuationSubtitle,
            icon: Icons.attach_money,
            route: '/business/$b/reports/inventory-valuation',
            keywords: [AppLocalizations.of(context).rptLeftValue, AppLocalizations.of(context).rptLeftIrr],
            permissionSection: 'warehouses',
          ),
          _ReportLink(
            key: 'pending_documents',
            title: t.reportsPendingDocumentsTitle,
            subtitle: t.reportsPendingDocumentsSubtitle,
            icon: Icons.pending_actions,
            route: '/business/$b/reports/pending-documents',
            keywords: ['draft', AppLocalizations.of(context).pending],
            permissionSection: 'warehouse_transfers',
          ),
          _ReportLink(
            key: 'inventory_turnover',
            title: t.reportsInventoryTurnoverTitle,
            subtitle: t.reportsInventoryTurnoverSubtitle,
            icon: Icons.autorenew,
            route: '/business/$b/reports/inventory-turnover',
            keywords: [AppLocalizations.of(context).rptLeftInventoryTurnover, 'turnover'],
            permissionSection: 'warehouses',
          ),
        ],
      ),
      _ReportSection(
        id: 'banking',
        title: t.reportsBankingSection,
        icon: Icons.account_balance_wallet_outlined,
        items: [
          _ReportLink(
            key: 'bank_accounts_turnover',
            title: t.reportsBankAccountsTurnoverTitle,
            subtitle: t.reportsBankAccountsTurnoverSubtitle,
            icon: Icons.account_balance,
            route: '/business/$b/reports/bank-accounts-turnover',
            keywords: [AppLocalizations.of(context).accountTypeBank, AppLocalizations.of(context).rptLeftTurnover],
            permissionSection: 'bank_accounts',
          ),
          _ReportLink(
            key: 'cash_petty_turnover',
            title: t.reportsCashPettyTurnoverTitle,
            subtitle: t.reportsCashPettyTurnoverSubtitle,
            icon: Icons.savings,
            route: '/business/$b/reports/cash-petty-turnover',
            keywords: [AppLocalizations.of(context).cashBox, AppLocalizations.of(context).fixedAssetsCounterpartyPetty],
            permissionSection: 'cash',
          ),
          _ReportLink(
            key: 'checks',
            title: t.reportsChecksTitle,
            subtitle: t.reportsChecksSubtitle,
            icon: Icons.payments_outlined,
            route: '/business/$b/checks',
            keywords: [AppLocalizations.of(context).checks, 'checks'],
            permissionSection: 'checks',
          ),
        ],
      ),
      _ReportSection(
        id: 'sales',
        title: t.reportsSalesSection,
        icon: Icons.point_of_sale,
        items: [
          _ReportLink(
            key: 'daily_sales',
            title: t.reportsDailySalesTitle,
            subtitle: t.reportsDailySalesSubtitle,
            icon: Icons.today,
            route: '/business/$b/reports/daily-sales',
            keywords: [AppLocalizations.of(context).sales, AppLocalizations.of(context).systemReportGranularityDay],
            permissionSection: 'invoices',
          ),
          _ReportLink(
            key: 'monthly_sales',
            title: t.reportsMonthlySalesTitle,
            subtitle: t.reportsMonthlySalesSubtitle,
            icon: Icons.calendar_month,
            route: '/business/$b/reports/monthly-sales',
            keywords: [AppLocalizations.of(context).sales, AppLocalizations.of(context).systemReportGranularityMonth],
            permissionSection: 'invoices',
          ),
          _ReportLink(
            key: 'top_customers',
            title: t.reportsTopCustomersTitle,
            subtitle: t.reportsTopCustomersSubtitle,
            icon: Icons.emoji_events_outlined,
            route: '/business/$b/reports/top-customers',
            keywords: [AppLocalizations.of(context).reportsTopCustomersTitle, AppLocalizations.of(context).rptLeftRank],
            permissionSection: 'invoices',
          ),
        ],
      ),
      _ReportSection(
        id: 'purchases',
        title: t.reportsPurchasesSection,
        icon: Icons.shopping_bag_outlined,
        items: [
          _ReportLink(
            key: 'daily_purchases',
            title: t.reportsDailyPurchasesTitle,
            subtitle: t.reportsDailyPurchasesSubtitle,
            icon: Icons.today,
            route: '/business/$b/reports/daily-purchases',
            keywords: [AppLocalizations.of(context).buy, AppLocalizations.of(context).systemReportGranularityDay],
            permissionSection: 'accounting_documents',
          ),
          _ReportLink(
            key: 'top_suppliers',
            title: t.reportsTopSuppliersTitle,
            subtitle: t.reportsTopSuppliersSubtitle,
            icon: Icons.handshake,
            route: '/business/$b/reports/top-suppliers',
            keywords: [AppLocalizations.of(context).rptLeftSupplier, AppLocalizations.of(context).rptLeftTop],
            permissionSection: 'accounting_documents',
          ),
        ],
      ),
      _ReportSection(
        id: 'production',
        title: t.reportsProductionSection,
        icon: Icons.factory_outlined,
        items: [
          _ReportLink(
            key: 'materials_consumption',
            title: t.reportsMaterialsConsumptionTitle,
            subtitle: t.reportsMaterialsConsumptionSubtitle,
            icon: Icons.dataset_outlined,
            route: '/business/$b/reports/materials-consumption',
            keywords: [AppLocalizations.of(context).advancedProductionReportConsumption, AppLocalizations.of(context).bomMaterials],
            permissionSection: 'products',
          ),
          _ReportLink(
            key: 'production_report',
            title: t.reportsProductionTitle,
            subtitle: t.reportsProductionSubtitle,
            icon: Icons.precision_manufacturing_outlined,
            route: '/business/$b/reports/production',
            keywords: [AppLocalizations.of(context).invoiceTypeProduction, AppLocalizations.of(context).invoiceTypeWaste],
            permissionSection: 'products',
          ),
          _ReportLink(
            key: 'advprod_orders',
            title: t.advancedProductionReportOrders,
            subtitle: t.advancedProductionMenu,
            icon: Icons.list_alt_outlined,
            route: '/business/$b/advanced-production?report=orders',
            keywords: [AppLocalizations.of(context).rptLeftProductionOrder, 'advanced production'],
            permissionSection: 'advanced_production',
            marketplacePluginCode: 'advanced_production',
          ),
          _ReportLink(
            key: 'advprod_overdue',
            title: t.advancedProductionReportOverdue,
            subtitle: t.advancedProductionMenu,
            icon: Icons.running_with_errors_outlined,
            route: '/business/$b/advanced-production?report=overdue',
            keywords: [AppLocalizations.of(context).rptLeftOverdue, 'overdue'],
            permissionSection: 'advanced_production',
            marketplacePluginCode: 'advanced_production',
          ),
          _ReportLink(
            key: 'advprod_order_costing',
            title: t.advancedProductionReportCost,
            subtitle: t.advancedProductionValuationNote,
            icon: Icons.price_change_outlined,
            route: '/business/$b/advanced-production?report=order_costing',
            keywords: [AppLocalizations.of(context).rptLeftCost, 'cost'],
            permissionSection: 'advanced_production',
            marketplacePluginCode: 'advanced_production',
          ),
          _ReportLink(
            key: 'advprod_material_shortage',
            title: t.advancedProductionReportShortage,
            subtitle: t.advancedProductionMenu,
            icon: Icons.inventory_outlined,
            route: '/business/$b/advanced-production?report=material_shortage',
            keywords: [AppLocalizations.of(context).advancedProductionReportShortage, 'shortage'],
            permissionSection: 'advanced_production',
            marketplacePluginCode: 'advanced_production',
          ),
          _ReportLink(
            key: 'advprod_material_variance',
            title: t.advancedProductionReportVariance,
            subtitle: t.advancedProductionMenu,
            icon: Icons.compare_arrows,
            route: '/business/$b/advanced-production?report=material_variance',
            keywords: [AppLocalizations.of(context).rptLeftVariance, 'variance'],
            permissionSection: 'advanced_production',
            marketplacePluginCode: 'advanced_production',
          ),
        ],
      ),
      _ReportSection(
        id: 'basic_accounting',
        title: t.reportsBasicAccountingSection,
        icon: Icons.calculate_outlined,
        items: [
          _ReportLink(
            key: 'trial_balance',
            title: t.reportsTrialBalanceTitle,
            subtitle: t.reportsTrialBalanceSubtitle,
            icon: Icons.grid_on,
            route: '/business/$b/reports/trial-balance',
            keywords: [AppLocalizations.of(context).alignment, AppLocalizations.of(context).aSystemScriptsPageDryRun],
            permissionSection: 'accounting_documents',
            marketplacePluginCode: kAdvancedAccountingPluginCode,
          ),
          _ReportLink(
            key: 'balance_sheet',
            title: t.reportsBalanceSheetTitle,
            subtitle: t.reportsBalanceSheetSubtitle,
            icon: Icons.account_balance,
            route: '/business/$b/reports/balance-sheet',
            keywords: [AppLocalizations.of(context).reportsBalanceSheetTitle, AppLocalizations.of(context).rptLeftFinancialPosition, AppLocalizations.of(context).rptLeftAsset, AppLocalizations.of(context).rptLeftLiability],
            permissionSection: 'accounting_documents',
            marketplacePluginCode: kAdvancedAccountingPluginCode,
          ),
          _ReportLink(
            key: 'financial_package',
            title: t.reportsFinancialPackageTitle,
            subtitle: t.reportsFinancialPackageSubtitle,
            icon: Icons.folder_special_outlined,
            route: '/business/$b/reports/financial-package',
            keywords: [AppLocalizations.of(context).closed, AppLocalizations.of(context).rptLeftFinancialReport, AppLocalizations.of(context).alignment, AppLocalizations.of(context).reportsProfitLossSection],
            permissionSection: 'accounting_documents',
            marketplacePluginCode: kAdvancedAccountingPluginCode,
          ),
          _ReportLink(
            key: 'general_ledger',
            title: t.reportsGeneralLedgerTitle,
            subtitle: t.reportsGeneralLedgerSubtitle,
            icon: Icons.menu_book_outlined,
            route: '/business/$b/reports/general-ledger',
            keywords: [AppLocalizations.of(context).reportsGeneralLedgerTitle, 'ledger'],
            permissionSection: 'accounting_documents',
            marketplacePluginCode: kAdvancedAccountingPluginCode,
          ),
          _ReportLink(
            key: 'journal_ledger',
            title: t.reportsJournalLedgerTitle,
            subtitle: t.reportsJournalLedgerSubtitle,
            icon: Icons.book_outlined,
            route: '/business/$b/reports/journal-ledger',
            keywords: [AppLocalizations.of(context).reportsJournalLedgerTitle, 'journal'],
            permissionSection: 'accounting_documents',
            marketplacePluginCode: kAdvancedAccountingPluginCode,
          ),
          _ReportLink(
            key: 'accounts_review',
            title: t.reportsAccountsReviewTitle,
            subtitle: t.reportsAccountsReviewSubtitle,
            icon: Icons.account_tree,
            route: '/business/$b/reports/accounts-review',
            keywords: [AppLocalizations.of(context).rptLeftAccountReview, AppLocalizations.of(context).rptLeftTree],
            marketplacePluginCode: kAdvancedAccountingPluginCode,
          ),
          _ReportLink(
            key: 'cash_flow',
            title: t.reportsCashFlowTitle,
            subtitle: t.reportsCashFlowSubtitle,
            icon: Icons.account_balance_wallet_outlined,
            route: '/business/$b/reports/cash-flow',
            keywords: _reportKeywordsFromPipe(t.reportsCashFlowKeywords),
            permissionSection: 'accounting_documents',
            marketplacePluginCode: kAdvancedAccountingPluginCode,
          ),
          _ReportLink(
            key: 'fx_revaluation',
            title: t.reportsFxRevaluationTitle,
            subtitle: t.reportsFxRevaluationSubtitle,
            icon: Icons.currency_exchange_outlined,
            route: '/business/$b/reports/fx-revaluation',
            keywords: _reportKeywordsFromPipe(t.reportsFxRevaluationKeywords),
            permissionSection: 'accounting_documents',
            marketplacePluginCode: kAdvancedAccountingPluginCode,
          ),
        ],
      ),
      _ReportSection(
        id: 'profit_loss',
        title: t.reportsProfitLossSection,
        icon: Icons.assessment_outlined,
        items: [
          _ReportLink(
            key: 'pnl_period',
            title: t.reportsPnlPeriodTitle,
            subtitle: t.reportsPnlPeriodSubtitle,
            icon: Icons.show_chart,
            route: '/business/$b/reports/pnl-period',
            keywords: [AppLocalizations.of(context).reportsProfitLossSection, AppLocalizations.of(context).systemReportPeriodColumn],
            permissionSection: 'accounting_documents',
            marketplacePluginCode: kAdvancedAccountingPluginCode,
          ),
          _ReportLink(
            key: 'pnl_cumulative',
            title: t.reportsPnlCumulativeTitle,
            subtitle: t.reportsPnlCumulativeSubtitle,
            icon: Icons.query_stats,
            route: '/business/$b/reports/pnl-cumulative',
            keywords: [AppLocalizations.of(context).reportsProfitLossSection, AppLocalizations.of(context).rptLeftCumulative],
            permissionSection: 'accounting_documents',
            marketplacePluginCode: kAdvancedAccountingPluginCode,
          ),
        ],
      ),
      _ReportSection(
        id: 'system',
        title: t.reportsSystemSection,
        icon: Icons.assignment_outlined,
        items: [
          _ReportLink(
            key: 'activity_logs',
            title: t.reportsActivityLogsTitle,
            subtitle: t.reportsActivityLogsSubtitle,
            icon: Icons.history,
            route: '/business/$b/reports/activity-logs',
            keywords: [AppLocalizations.of(context).workflowLogs, AppLocalizations.of(context).rptLeftActivity, AppLocalizations.of(context).system],
            permissionSection: 'settings',
            permissionAction: 'read',
          ),
        ],
      ),
    ];
    if (_marketplacePluginsResolved &&
        _activeMarketplacePluginCodes.contains('basalam_connector')) {
      sections.add(
        _ReportSection(
          id: 'basalam_reports',
          title: t.reportsBasalamSection,
          icon: Icons.store_mall_directory_outlined,
          items: [
            _ReportLink(
              key: 'basalam_reports_overview',
              title: t.reportsBasalamOverviewTitle,
              subtitle: t.reportsBasalamOverviewSubtitle,
              icon: Icons.insights_outlined,
              route: '/business/$b/reports/basalam/overview',
              keywords: [AppLocalizations.of(context).basalamIntegrationMenuTitle, 'basalam', AppLocalizations.of(context).rptLeftWebhook, 'webhook', 'dlq'],
              permissionSection: 'reports',
              permissionSection2: 'basalam',
              marketplacePluginCode: 'basalam_connector',
            ),
            _ReportLink(
              key: 'basalam_reports_invoices',
              title: t.reportsBasalamSyncedInvoicesTitle,
              subtitle: t.reportsBasalamSyncedInvoicesSubtitle,
              icon: Icons.receipt_long_outlined,
              route: '/business/$b/reports/basalam/synced-invoices',
              keywords: [AppLocalizations.of(context).basalamIntegrationMenuTitle, AppLocalizations.of(context).invoice, AppLocalizations.of(context).rptLeftOrder, 'sync'],
              permissionSection: 'reports',
              permissionSection2: 'basalam',
              marketplacePluginCode: 'basalam_connector',
            ),
            _ReportLink(
              key: 'basalam_reports_dlq',
              title: t.reportsBasalamDeadLetterTitle,
              subtitle: t.reportsBasalamDeadLetterSubtitle,
              icon: Icons.error_outline,
              route: '/business/$b/reports/basalam/dead-letter',
              keywords: [AppLocalizations.of(context).basalamIntegrationMenuTitle, 'dlq', AppLocalizations.of(context).rptLeftQueue, AppLocalizations.of(context).error],
              permissionSection: 'reports',
              permissionSection2: 'basalam',
              marketplacePluginCode: 'basalam_connector',
            ),
            _ReportLink(
              key: 'basalam_reports_conflicts',
              title: t.reportsBasalamProductConflictsTitle,
              subtitle: t.reportsBasalamProductConflictsSubtitle,
              icon: Icons.warning_amber_outlined,
              route: '/business/$b/reports/basalam/product-conflicts',
              keywords: [AppLocalizations.of(context).basalamIntegrationMenuTitle, AppLocalizations.of(context).rptLeftConflict, AppLocalizations.of(context).workflowConfigProduct, 'conflict'],
              permissionSection: 'reports',
              permissionSection2: 'basalam',
              marketplacePluginCode: 'basalam_connector',
            ),
          ],
        ),
      );
    }
    if (_marketplacePluginsResolved &&
        _activeMarketplacePluginCodes.contains('fixed_assets')) {
      sections.add(
        _ReportSection(
          id: 'fixed_assets_reports',
          title: t.fixedAssetsReportSection,
          icon: Icons.precision_manufacturing_outlined,
          items: [
            _ReportLink(
              key: 'fa_register',
              title: t.fixedAssetsReportRegister,
              subtitle: t.fixedAssetsReportRegisterSubtitle,
              icon: Icons.inventory_2_outlined,
              route: '/business/$b/reports/fixed-assets?kind=register',
              keywords: [AppLocalizations.of(context).rptLeftAssets, AppLocalizations.of(context).rptLeftLedger, AppLocalizations.of(context).rptLeftFixedAsset, 'nbv', 'register'],
              permissionSection: 'fixed_assets',
              marketplacePluginCode: 'fixed_assets',
            ),
            _ReportLink(
              key: 'fa_class_summary',
              title: t.fixedAssetsReportClassSummary,
              subtitle: t.fixedAssetsReportClassSummarySubtitle,
              icon: Icons.account_tree_outlined,
              route: '/business/$b/reports/fixed-assets?kind=class_summary',
              keywords: [AppLocalizations.of(context).rptLeftTurnover, AppLocalizations.of(context).fixedAssetsClass, AppLocalizations.of(context).rptLeftDisclosure, AppLocalizations.of(context).rptLeftStandard11, 'rollforward'],
              permissionSection: 'fixed_assets',
              marketplacePluginCode: 'fixed_assets',
            ),
            _ReportLink(
              key: 'fa_depreciation',
              title: t.fixedAssetsReportDepreciation,
              subtitle: t.fixedAssetsReportDepreciationSubtitle,
              icon: Icons.calculate_outlined,
              route: '/business/$b/reports/fixed-assets?kind=depreciation',
              keywords: [AppLocalizations.of(context).fixedAssetsDepreciationTab, AppLocalizations.of(context).systemReportGranularityMonth, AppLocalizations.of(context).rptLeftArticle149],
              permissionSection: 'fixed_assets',
              marketplacePluginCode: 'fixed_assets',
            ),
            _ReportLink(
              key: 'fa_acquisitions',
              title: t.fixedAssetsReportAcquisitions,
              subtitle: t.fixedAssetsReportAcquisitionsSubtitle,
              icon: Icons.add_box_outlined,
              route: '/business/$b/reports/fixed-assets?kind=acquisitions',
              keywords: [AppLocalizations.of(context).fixedAssetsSectionAcquisition, AppLocalizations.of(context).rptLeftCapitalPurchase, AppLocalizations.of(context).fixedAssetsKindOpening],
              permissionSection: 'fixed_assets',
              marketplacePluginCode: 'fixed_assets',
            ),
            _ReportLink(
              key: 'fa_disposals',
              title: t.fixedAssetsReportDisposals,
              subtitle: t.fixedAssetsReportDisposalsSubtitle,
              icon: Icons.output_outlined,
              route: '/business/$b/reports/fixed-assets?kind=disposals',
              keywords: [AppLocalizations.of(context).logout, AppLocalizations.of(context).rptLeftWriteOff, AppLocalizations.of(context).rptLeftAssetSale, AppLocalizations.of(context).rptLeftDisposalGain],
              permissionSection: 'fixed_assets',
              marketplacePluginCode: 'fixed_assets',
            ),
            _ReportLink(
              key: 'fa_idle',
              title: t.fixedAssetsReportIdle,
              subtitle: t.fixedAssetsReportIdleSubtitle,
              icon: Icons.pause_circle_outline,
              route: '/business/$b/reports/fixed-assets?kind=idle',
              keywords: [AppLocalizations.of(context).fixedAssetsStatusIdle, 'idle', AppLocalizations.of(context).rptLeftArticle149],
              permissionSection: 'fixed_assets',
              marketplacePluginCode: 'fixed_assets',
            ),
            _ReportLink(
              key: 'fa_locations',
              title: t.fixedAssetsReportLocations,
              subtitle: t.fixedAssetsReportLocationsSubtitle,
              icon: Icons.place_outlined,
              route: '/business/$b/reports/fixed-assets?kind=locations',
              keywords: [AppLocalizations.of(context).rptLeftLocation, AppLocalizations.of(context).fixedAssetsCustodian, AppLocalizations.of(context).rptLeftAssetTracking],
              permissionSection: 'fixed_assets',
              marketplacePluginCode: 'fixed_assets',
            ),
            _ReportLink(
              key: 'fa_expenditures',
              title: t.fixedAssetsReportExpenditures,
              subtitle: t.fixedAssetsReportExpendituresSubtitle,
              icon: Icons.build_outlined,
              route: '/business/$b/reports/fixed-assets?kind=expenditures',
              keywords: [AppLocalizations.of(context).rptLeftRepair, AppLocalizations.of(context).fixedAssetsReportExpenditures, AppLocalizations.of(context).rptLeftOverhaul],
              permissionSection: 'fixed_assets',
              marketplacePluginCode: 'fixed_assets',
            ),
          ],
        ),
      );
    }
    if (_marketplacePluginsResolved &&
        _activeMarketplacePluginCodes.contains('woocommerce_hesabix')) {
      sections.add(
        _ReportSection(
          id: kReportsSectionWooCommerce,
          title: t.reportsWooSection,
          icon: Icons.shopping_cart_outlined,
          items: [
            _ReportLink(
              key: 'woo_reports_overview',
              title: t.reportsWooOverviewTitle,
              subtitle: t.reportsWooOverviewSubtitle,
              icon: Icons.pie_chart_outline,
              route: '/business/$b/reports/woocommerce/overview',
              keywords: _reportKeywordsFromPipe(t.reportsWooKeywordsOverview),
              permissionSection: 'reports',
              permissionSection2: 'woocommerce',
              marketplacePluginCode: 'woocommerce_hesabix',
            ),
            _ReportLink(
              key: 'woo_reports_orders',
              title: t.reportsWooRecentOrdersTitle,
              subtitle: t.reportsWooRecentOrdersSubtitle,
              icon: Icons.receipt_long,
              route: '/business/$b/reports/woocommerce/recent-orders',
              keywords: _reportKeywordsFromPipe(t.reportsWooKeywordsOrders),
              permissionSection: 'reports',
              permissionSection2: 'woocommerce',
              marketplacePluginCode: 'woocommerce_hesabix',
            ),
            _ReportLink(
              key: 'woo_reports_catalog',
              title: t.reportsWooCatalogTitle,
              subtitle: t.reportsWooCatalogSubtitle,
              icon: Icons.inventory_2_outlined,
              route: '/business/$b/reports/woocommerce/catalog',
              keywords: _reportKeywordsFromPipe(t.reportsWooKeywordsCatalog),
              permissionSection: 'reports',
              permissionSection2: 'woocommerce',
              marketplacePluginCode: 'woocommerce_hesabix',
            ),
            _ReportLink(
              key: 'woo_reports_bridge',
              title: t.reportsWooBridgeTitle,
              subtitle: t.reportsWooBridgeSubtitle,
              icon: Icons.link,
              route: '/business/$b/reports/woocommerce/bridge-health',
              keywords: _reportKeywordsFromPipe(t.reportsWooKeywordsBridge),
              permissionSection: 'reports',
              permissionSection2: 'woocommerce',
              marketplacePluginCode: 'woocommerce_hesabix',
            ),
          ],
        ),
      );
    }
    final visible = <_ReportSection>[];
    for (final section in sections.where(_sectionVisibleForPlugins)) {
      final items = section.items.where(_pluginItemVisible).toList();
      if (items.isEmpty) continue;
      if (identical(items, section.items) || items.length == section.items.length) {
        visible.add(section);
        continue;
      }
      visible.add(
        _ReportSection(
          id: section.id,
          title: section.title,
          icon: section.icon,
          initiallyExpanded: section.initiallyExpanded,
          items: items,
        ),
      );
    }
    return visible;
  }

  bool _pluginItemVisible(_ReportLink item) {
    if (item.marketplacePluginCode == null) return true;
    if (!_marketplacePluginsResolved) return false;
    return _marketplacePluginActive(item.marketplacePluginCode!);
  }
}

class _ReportSection {
  final String id;
  final String title;
  final IconData icon;
  final bool initiallyExpanded;
  final List<_ReportLink> items;

  const _ReportSection({
    required this.id,
    required this.title,
    required this.icon,
    this.initiallyExpanded = false,
    required this.items,
  });
}

class _ReportLink {
  final String key;
  final String title;
  final String subtitle;
  final IconData icon;
  final String route;
  final List<String> keywords;
  final String? permissionSection;
  final String permissionAction;
  final String? permissionSection2;
  final String permissionAction2;
  final String? marketplacePluginCode;

  const _ReportLink({
    required this.key,
    required this.title,
    required this.subtitle,
    required this.icon,
    required this.route,
    this.keywords = const <String>[],
    this.permissionSection,
    this.permissionAction = 'view',
    this.permissionSection2,
    this.permissionAction2 = 'view',
    this.marketplacePluginCode,
  });
}

class _PinnedHeaderDelegate extends SliverPersistentHeaderDelegate {
  _PinnedHeaderDelegate({required this.height, required this.child});

  final double height;
  final Widget child;

  @override
  double get minExtent => height;

  @override
  double get maxExtent => height;

  @override
  Widget build(
    BuildContext context,
    double shrinkOffset,
    bool overlapsContent,
  ) {
    final cs = Theme.of(context).colorScheme;
    return Container(
      alignment: Alignment.centerLeft,
      color: cs.surface,
      padding: EdgeInsets.symmetric(vertical: context.reportsCatalog.headerGap / 2),
      foregroundDecoration: BoxDecoration(
        border: Border(
          bottom: BorderSide(
            color: cs.outlineVariant.withValues(
              alpha: overlapsContent ? 0.7 : 0.0,
            ),
          ),
        ),
      ),
      child: child,
    );
  }

  @override
  bool shouldRebuild(covariant _PinnedHeaderDelegate oldDelegate) {
    return oldDelegate.height != height || oldDelegate.child != child;
  }
}

enum _DesktopSort { recommended, alphabetical }
