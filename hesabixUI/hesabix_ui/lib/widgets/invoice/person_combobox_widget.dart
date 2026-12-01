import 'dart:async';
import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:flutter/services.dart';
import '../../services/person_service.dart';
import '../../models/person_model.dart';
import '../../widgets/person/person_form_dialog.dart';
import '../../widgets/person/person_financial_balance_banner.dart';
import '../../utils/error_extractor.dart';
import '../../utils/responsive_helper.dart';
import '../../utils/snackbar_helper.dart';
import 'invoice_form_layout.dart';

class _PersonPickerState {
  final List<Person> persons;
  final bool isLoading;
  final bool isSearching;
  final bool hasSearched;
  final bool isLoadingMore;
  final bool hasMore;

  _PersonPickerState({
    required this.persons,
    required this.isLoading,
    required this.isSearching,
    required this.hasSearched,
    required this.isLoadingMore,
    required this.hasMore,
  });

  _PersonPickerState copyWith({
    List<Person>? persons,
    bool? isLoading,
    bool? isSearching,
    bool? hasSearched,
    bool? isLoadingMore,
    bool? hasMore,
  }) {
    return _PersonPickerState(
      persons: persons ?? this.persons,
      isLoading: isLoading ?? this.isLoading,
      isSearching: isSearching ?? this.isSearching,
      hasSearched: hasSearched ?? this.hasSearched,
      isLoadingMore: isLoadingMore ?? this.isLoadingMore,
      hasMore: hasMore ?? this.hasMore,
    );
  }
}

class PersonComboboxWidget extends StatefulWidget {
  final int businessId;
  final Person? selectedPerson;
  final ValueChanged<Person?> onChanged;
  final String? label;
  final String? hintText;
  final bool isRequired;
  final List<String>? personTypes; // فیلتر بر اساس نوع شخص (مثل ['فروشنده', 'بازاریاب'])
  final String? searchHint;
  /// نمایش مانده حساب و بدهکار/بستانکار زیر فیلد (برای فرم‌های مالی)
  final bool showFinancialBalance;
  final bool dense;

  PersonComboboxWidget({
    super.key,
    required this.businessId,
    required this.onChanged,
    this.selectedPerson,
    this.label,
    this.hintText,
    this.isRequired = false,
    this.personTypes,
    this.searchHint,
    this.showFinancialBalance = false,
    this.dense = false,
  });

  @override
  State<PersonComboboxWidget> createState() => _PersonComboboxWidgetState();
}

class _PersonComboboxWidgetState extends State<PersonComboboxWidget> {
  final PersonService _personService = PersonService();
  final TextEditingController _searchController = TextEditingController();
  Timer? _debounceTimer;
  int _searchSeq = 0; // برای جلوگیری از نمایش نتایج قدیمی
  String _latestQuery = '';
  
  List<Person> _persons = [];
  bool _isLoading = false;
  bool _isSearching = false;
  bool _hasSearched = false;
  bool _isLoadingMore = false;
  bool _hasMore = false;
  int _currentPage = 1;
  static const int _pageSize = 20;
  final ValueNotifier<_PersonPickerState> _pickerStateNotifier = ValueNotifier<_PersonPickerState>(
    _PersonPickerState(
      persons: [],
      isLoading: false,
      isSearching: false,
      hasSearched: false,
      isLoadingMore: false,
      hasMore: false,
    ),
  );
  final FocusNode _fieldFocus = FocusNode();
  final LayerLink _layerLink = LayerLink();
  final ScrollController _overlayScrollController = ScrollController();
  OverlayEntry? _desktopOverlayEntry;
  int _highlightedIndex = -1;
  double _desktopFieldWidth = 0;
  bool _suppressFieldNotifications = false;

  double _desktopOverlayHeight(_PersonPickerState state) {
    if (state.isLoading && state.persons.isEmpty) return 120;
    if (!state.isLoading && state.persons.isEmpty) return 95;
    final extraRow = (state.isLoadingMore || (state.isSearching && state.persons.isNotEmpty)) ? 1 : 0;
    final rows = state.persons.length + extraRow;
    const rowHeight = 62.0;
    final raw = (rows * rowHeight) + (state.isSearching ? 4 : 0);
    return raw.clamp(95.0, 360.0);
  }

  @override
  void initState() {
    super.initState();
    _searchController.text = widget.selectedPerson?.displayName ?? '';
    _fieldFocus.addListener(_onDesktopFocusChanged);
    _overlayScrollController.addListener(_onDesktopOverlayScroll);
    _loadRecentPersons();
  }

  @override
  void didUpdateWidget(covariant PersonComboboxWidget oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.selectedPerson?.id != widget.selectedPerson?.id) {
      _setFieldQuiet(widget.selectedPerson?.displayName ?? '');
    }
  }

  void _setFieldQuiet(String text) {
    _suppressFieldNotifications = true;
    _searchController.value = TextEditingValue(
      text: text,
      selection: TextSelection.collapsed(offset: text.length),
    );
    _suppressFieldNotifications = false;
  }

  @override
  void dispose() {
    _debounceTimer?.cancel();
    _removeDesktopOverlay();
    _fieldFocus.removeListener(_onDesktopFocusChanged);
    _fieldFocus.dispose();
    _overlayScrollController.removeListener(_onDesktopOverlayScroll);
    _overlayScrollController.dispose();
    _searchController.dispose();
    _pickerStateNotifier.dispose();
    super.dispose();
  }

  bool get _isMobile => ResponsiveHelper.isShellCompactWidth(context);

  void _onDesktopFocusChanged() {
    if (!mounted || _isMobile) return;
    if (_fieldFocus.hasFocus) {
      _showDesktopOverlay();
      if (_searchController.text.trim().isEmpty) {
        _loadRecentPersons();
      }
    } else {
      Future.delayed(const Duration(milliseconds: 180), () {
        if (!mounted || _fieldFocus.hasFocus) return;
        _removeDesktopOverlay();
      });
    }
  }

  void _showDesktopOverlay() {
    if (!mounted || _isMobile) return;
    if (_desktopOverlayEntry != null) {
      _desktopOverlayEntry!.markNeedsBuild();
      return;
    }
    final overlay = Overlay.of(context);
    _desktopOverlayEntry = OverlayEntry(
      builder: (context) => _buildDesktopOverlay(context),
    );
    overlay.insert(_desktopOverlayEntry!);
  }

  void _removeDesktopOverlay() {
    _desktopOverlayEntry?.remove();
    _desktopOverlayEntry = null;
    _highlightedIndex = -1;
  }

  void _onDesktopOverlayScroll() {
    if (!_overlayScrollController.hasClients) return;
    final pos = _overlayScrollController.position;
    if (pos.pixels >= pos.maxScrollExtent - 140) {
      _loadMorePersons();
    }
  }

  Widget _buildDesktopOverlay(BuildContext context) {
    final width = _desktopFieldWidth > 280 ? _desktopFieldWidth : 280.0;
    return Stack(
      children: [
        Positioned.fill(
          child: GestureDetector(
            behavior: HitTestBehavior.translucent,
            onTapDown: (_) {
              _fieldFocus.unfocus();
              _removeDesktopOverlay();
            },
          ),
        ),
        CompositedTransformFollower(
          link: _layerLink,
          showWhenUnlinked: false,
          targetAnchor: Alignment.bottomCenter,
          followerAnchor: Alignment.topCenter,
          offset: const Offset(0, 6),
          child: Material(
            elevation: 12,
            borderRadius: BorderRadius.circular(10),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxHeight: 360),
              child: SizedBox(
                width: width,
                child: ValueListenableBuilder<_PersonPickerState>(
                  valueListenable: _pickerStateNotifier,
                  builder: (context, state, _) => SizedBox(
                    height: _desktopOverlayHeight(state),
                    child: _buildDesktopPersonsList(context, state),
                  ),
                ),
              ),
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildDesktopPersonsList(BuildContext context, _PersonPickerState state) {
    final cs = Theme.of(context).colorScheme;
    if (state.isLoading && state.persons.isEmpty) {
      return const SizedBox(height: 120, child: Center(child: CircularProgressIndicator(strokeWidth: 2)));
    }
    if (!state.isLoading && state.persons.isEmpty) {
      return SizedBox(height: 90, child: Center(child: Text(AppLocalizations.of(context).perCmbNoPersonFound)));
    }
    return Column(
      children: [
        if (state.isSearching) const LinearProgressIndicator(minHeight: 2),
        Flexible(
          child: ListView.builder(
            controller: _overlayScrollController,
            itemCount: state.persons.length +
                ((state.isLoadingMore || (state.isSearching && state.persons.isNotEmpty)) ? 1 : 0),
            itemBuilder: (context, index) {
              if (index == state.persons.length &&
                  (state.isLoadingMore || (state.isSearching && state.persons.isNotEmpty))) {
                return const Padding(
                  padding: EdgeInsets.symmetric(vertical: 12),
                  child: Center(
                    child: SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2)),
                  ),
                );
              }
              final person = state.persons[index];
              final selected = index == _highlightedIndex;
              return Material(
                color: selected ? cs.primary.withValues(alpha: 0.10) : Colors.transparent,
                child: InkWell(
                  onTapDown: (_) => _selectPersonFromOverlay(person),
                  child: ListTile(
                    dense: true,
                    title: Text(person.displayName, maxLines: 1, overflow: TextOverflow.ellipsis),
                    subtitle: person.personTypes.isNotEmpty
                        ? Text(person.personTypes.first.localizedName(AppLocalizations.of(context)))
                        : null,
                  ),
                ),
              );
            },
          ),
        ),
      ],
    );
  }

  void _selectPersonFromOverlay(Person person) {
    _selectPerson(person);
    _removeDesktopOverlay();
    _fieldFocus.unfocus();
  }

  void _moveHighlight(int delta) {
    final items = _pickerStateNotifier.value.persons;
    if (items.isEmpty) return;
    var idx = _highlightedIndex;
    if (idx < 0 || idx >= items.length) {
      idx = delta > 0 ? 0 : items.length - 1;
    } else {
      idx = (idx + delta).clamp(0, items.length - 1);
    }
    if (idx == _highlightedIndex) return;
    setState(() => _highlightedIndex = idx);
    _desktopOverlayEntry?.markNeedsBuild();
  }

  void _selectHighlighted() {
    final items = _pickerStateNotifier.value.persons;
    if (items.isEmpty) return;
    final idx = (_highlightedIndex >= 0 && _highlightedIndex < items.length) ? _highlightedIndex : 0;
    _selectPersonFromOverlay(items[idx]);
  }

  KeyEventResult _onFieldKeyEvent(FocusNode node, KeyEvent event) {
    if (event is! KeyDownEvent) return KeyEventResult.ignored;
    if (_desktopOverlayEntry == null) return KeyEventResult.ignored;
    if (event.logicalKey == LogicalKeyboardKey.arrowDown) {
      _moveHighlight(1);
      return KeyEventResult.handled;
    }
    if (event.logicalKey == LogicalKeyboardKey.arrowUp) {
      _moveHighlight(-1);
      return KeyEventResult.handled;
    }
    if (event.logicalKey == LogicalKeyboardKey.enter || event.logicalKey == LogicalKeyboardKey.numpadEnter) {
      _selectHighlighted();
      return KeyEventResult.handled;
    }
    if (event.logicalKey == LogicalKeyboardKey.escape) {
      _removeDesktopOverlay();
      return KeyEventResult.handled;
    }
    return KeyEventResult.ignored;
  }

  Future<void> _loadRecentPersons() async {
    // استفاده از مسیر واحد جست‌وجو با کوئری خالی
    await _performSearch('');
    // مقداردهی اولیه ValueNotifier
    _pickerStateNotifier.value = _PersonPickerState(
      persons: _persons,
      isLoading: _isLoading,
      isSearching: _isSearching,
      hasSearched: _hasSearched,
      isLoadingMore: _isLoadingMore,
      hasMore: _hasMore,
    );
    _highlightedIndex = _persons.isEmpty ? -1 : 0;
    _desktopOverlayEntry?.markNeedsBuild();
  }

  void _onSearchChanged(String query) {
    print('[PersonCombobox] _onSearchChanged called with query: "$query"');
    _debounceTimer?.cancel();
    _debounceTimer = Timer(const Duration(milliseconds: 500), () {
      print('[PersonCombobox] Debounce timer fired, calling _performSearch with: "${query.trim()}"');
      _performSearch(query.trim());
    });
  }

  Future<void> _performSearch(String query) async {
    final int seq = ++_searchSeq;
    _latestQuery = query;
    print('[PersonCombobox] _performSearch called - seq: $seq, query: "$query", current persons count: ${_persons.length}');

    // حالت لودینگ بسته به خالی بودن کوئری
    if (mounted) {
      setState(() {
        if (query.isEmpty) {
          _isLoading = true;
          _hasSearched = false;
        } else {
          _isSearching = true;
          _hasSearched = true;
        }
      });
      // به‌روزرسانی ValueNotifier
      _pickerStateNotifier.value = _pickerStateNotifier.value.copyWith(
        isLoading: _isLoading,
        isSearching: _isSearching,
        hasSearched: _hasSearched,
        isLoadingMore: _isLoadingMore,
        hasMore: _hasMore,
      );
      print('[PersonCombobox] setState called - isLoading: $_isLoading, isSearching: $_isSearching');
    }

    try {
      print('[PersonCombobox] Calling _personService.getPersons - businessId: ${widget.businessId}, search: ${query.isEmpty ? "null" : query}');
      final response = await _personService.getPersons(
        businessId: widget.businessId,
        page: 1,
        search: query.isEmpty ? null : query,
        limit: _pageSize,
        filters: widget.personTypes != null && widget.personTypes!.isNotEmpty
            ? {'person_types': widget.personTypes}
            : null,
      );
      print('[PersonCombobox] Response received from server - type: ${response.runtimeType}');

      // پاسخ کهنه را نادیده بگیر
      print('[PersonCombobox] Checking sequence - seq: $seq, _searchSeq: $_searchSeq, query: "$query", _latestQuery: "$_latestQuery"');
      if (seq != _searchSeq || query != _latestQuery) {
        print('[PersonCombobox] WARNING: Response is stale, ignoring! seq match: ${seq == _searchSeq}, query match: ${query == _latestQuery}');
        return;
      }

      print('[PersonCombobox] Parsing response...');
      final persons = _personService.parsePersonsList(response);
      print('[PersonCombobox] Search completed - seq: $seq, received ${persons.length} persons');
      if (persons.isNotEmpty) {
        print('[PersonCombobox] First person: ${persons.first.displayName}');
      }

      print('[PersonCombobox] Checking mounted state - mounted: $mounted');
      if (mounted) {
        print('[PersonCombobox] Calling setState to update _persons...');
        setState(() {
          _persons = persons;
          _currentPage = 1;
          _isLoadingMore = false;
          _hasMore = persons.length >= _pageSize;
          if (query.isEmpty) {
            _isLoading = false;
            _hasSearched = false;
          } else {
            _isSearching = false;
          }
        });
        print('[PersonCombobox] setState completed - _persons count: ${_persons.length}, _isLoading: $_isLoading, _isSearching: $_isSearching');
        
        // به‌روزرسانی ValueNotifier
        print('[PersonCombobox] Updating ValueNotifier...');
        _pickerStateNotifier.value = _PersonPickerState(
          persons: persons,
          isLoading: _isLoading,
          isSearching: _isSearching,
          hasSearched: _hasSearched,
          isLoadingMore: _isLoadingMore,
          hasMore: _hasMore,
        );
        _highlightedIndex = persons.isEmpty ? -1 : 0;
        _desktopOverlayEntry?.markNeedsBuild();
        print('[PersonCombobox] ValueNotifier updated - pickerStateNotifier.value.persons.length: ${_pickerStateNotifier.value.persons.length}');
      } else {
        print('[PersonCombobox] ERROR: Widget is not mounted!');
      }
    } catch (e, stackTrace) {
      print('[PersonCombobox] ERROR in _performSearch: $e');
      print('[PersonCombobox] Stack trace: $stackTrace');
      // پاسخ کهنه را نادیده بگیر
      if (seq != _searchSeq || query != _latestQuery) {
        print('[PersonCombobox] Error response is stale, ignoring');
        return;
      }
      if (mounted) {
        print('[PersonCombobox] Handling error - setting empty list');
        setState(() {
          _persons = [];
          if (query.isEmpty) {
            _isLoading = false;
            _hasSearched = false;
          } else {
            _isSearching = false;
          }
        });
        // به‌روزرسانی ValueNotifier
        _pickerStateNotifier.value = _PersonPickerState(
          persons: [],
          isLoading: _isLoading,
          isSearching: _isSearching,
          hasSearched: _hasSearched,
          isLoadingMore: false,
          hasMore: false,
        );
        _highlightedIndex = -1;
        _desktopOverlayEntry?.markNeedsBuild();
        _showErrorSnackBar(
          AppLocalizations.of(context).perCmbSearchErrorP0('${ErrorExtractor.forContext(e, context)}'),
        );
      } else {
        print('[PersonCombobox] ERROR: Widget is not mounted when handling error!');
      }
    }
  }

  Future<void> _loadMorePersons() async {
    if (_isLoading || _isSearching || _isLoadingMore || !_hasMore) return;
    final query = _latestQuery.trim();
    if (query.isEmpty) return;
    final nextPage = _currentPage + 1;
    setState(() => _isLoadingMore = true);
    _pickerStateNotifier.value = _pickerStateNotifier.value.copyWith(isLoadingMore: true);
    try {
      final response = await _personService.getPersons(
        businessId: widget.businessId,
        page: nextPage,
        limit: _pageSize,
        search: query,
        filters: widget.personTypes != null && widget.personTypes!.isNotEmpty
            ? {'person_types': widget.personTypes}
            : null,
      );
      final persons = _personService.parsePersonsList(response);
      final existingIds = _persons.map((e) => e.id).toSet();
      final uniqueNew = persons.where((p) => !existingIds.contains(p.id)).toList();
      setState(() {
        _persons = [..._persons, ...uniqueNew];
        _currentPage = nextPage;
        _isLoadingMore = false;
        _hasMore = persons.length >= _pageSize;
      });
      _pickerStateNotifier.value = _PersonPickerState(
        persons: _persons,
        isLoading: _isLoading,
        isSearching: _isSearching,
        hasSearched: _hasSearched,
        isLoadingMore: _isLoadingMore,
        hasMore: _hasMore,
      );
      _desktopOverlayEntry?.markNeedsBuild();
    } catch (_) {
      setState(() => _isLoadingMore = false);
      _pickerStateNotifier.value = _pickerStateNotifier.value.copyWith(isLoadingMore: false);
    }
  }

  void _showErrorSnackBar(String message) {
    if (!mounted) return;
    // استفاده از SnackBarHelper تا پیام خطا روی تمام لایه‌ها (دیالوگ/باتم‌شیت) نمایش داده شود
    SnackBarHelper.showError(context, message: message);
  }

  void _selectPerson(Person? person) {
    if (person == null) {
      _setFieldQuiet('');
      widget.onChanged(null);
      return;
    }

    _setFieldQuiet(person.displayName);
    widget.onChanged(person);
  }

  Future<void> _applyNewPersonDialogResult(Person? result) async {
    if (result == null || !mounted) return;
    _selectPerson(result);
  }

  /// انواع شخص برای پیش‌انتخاب در دیالوگ افزودن، بر اساس فیلتر combobox.
  List<PersonType>? _initialPersonTypesForNewDialog() {
    final raw = widget.personTypes;
    if (raw == null || raw.isEmpty) return null;
    final types = <PersonType>[];
    for (final name in raw) {
      for (final pt in PersonType.values) {
        if (pt.persianName == name) {
          types.add(pt);
          break;
        }
      }
    }
    return types.isEmpty ? null : types;
  }

  Future<void> _addNewPerson(BuildContext bottomSheetContext) async {
    final searchQuery = _searchController.text.trim();
    Navigator.pop(bottomSheetContext);

    final result = await showDialog<Person?>(
      context: context,
      builder: (context) => PersonFormDialog(
        businessId: widget.businessId,
        onSuccess: () {},
        initialAliasName: searchQuery.isNotEmpty ? searchQuery : null,
        initialPersonTypes: _initialPersonTypesForNewDialog(),
      ),
    );

    await _applyNewPersonDialogResult(result);
  }

  /// افزودن شخص از دکمه + داخل فیلد
  Future<void> _addNewPersonFromField() async {
    _removeDesktopOverlay();
    FocusManager.instance.primaryFocus?.unfocus();
    final searchQuery = _searchController.text.trim();

    final result = await showDialog<Person?>(
      context: context,
      builder: (context) => PersonFormDialog(
        businessId: widget.businessId,
        onSuccess: () {},
        initialAliasName: searchQuery.isNotEmpty ? searchQuery : null,
        initialPersonTypes: _initialPersonTypesForNewDialog(),
      ),
    );

    await _applyNewPersonDialogResult(result);
  }

  void _showPersonPicker() {
    print('[PersonCombobox] _showPersonPicker called - _persons count: ${_persons.length}');
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      builder: (context) {
        print('[PersonCombobox] BottomSheet builder called - _persons count: ${_persons.length}, _isLoading: $_isLoading, _isSearching: $_isSearching');
        return _PersonPickerBottomSheet(
              pickerStateNotifier: _pickerStateNotifier,
              selectedPerson: widget.selectedPerson,
              onPersonSelected: _selectPerson,
              searchController: _searchController,
              onSearchChanged: (query) {
                print('[PersonCombobox] onSearchChanged callback called with: "$query"');
                _onSearchChanged(query);
              },
              label: (widget.label ?? AppLocalizations.of(context).person),
              searchHint: widget.searchHint ?? AppLocalizations.of(context).documentSearchPersons,
              personTypes: widget.personTypes,
              onLoadMore: _loadMorePersons,
              onAddNew: () => _addNewPerson(context),
            );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final colorScheme = theme.colorScheme;
    final isMobile = _isMobile;
    
    final displayText = widget.selectedPerson?.displayName ?? (widget.hintText ?? AppLocalizations.of(context).repairShopPersonHint);
    final isSelected = widget.selectedPerson != null;
    final bool inlineBalance =
        widget.showFinancialBalance && widget.selectedPerson?.id != null;

    if (isMobile) {
      return InkWell(
        onTap: _showPersonPicker,
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
          decoration: BoxDecoration(
            border: Border.all(color: colorScheme.outline.withValues(alpha: 0.5)),
            borderRadius: BorderRadius.circular(8),
            color: colorScheme.surface,
          ),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.center,
            children: [
              Icon(Icons.person_search, color: colorScheme.primary, size: 20),
              const SizedBox(width: 12),
              Expanded(
                child: inlineBalance
                    ? Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Text(
                            displayText,
                            style: theme.textTheme.bodyMedium?.copyWith(
                              fontWeight: isSelected ? FontWeight.w500 : FontWeight.normal,
                              color: isSelected
                                  ? colorScheme.onSurface
                                  : colorScheme.onSurface.withValues(alpha: 0.6),
                            ),
                            overflow: TextOverflow.ellipsis,
                            maxLines: 1,
                          ),
                          Padding(
                            padding: const EdgeInsets.only(top: 2),
                            child: PersonFinancialBalanceBanner(selectedPerson: widget.selectedPerson),
                          ),
                        ],
                      )
                    : Text(
                        displayText,
                        style: theme.textTheme.bodyMedium?.copyWith(
                          fontWeight: isSelected ? FontWeight.w500 : FontWeight.normal,
                          color: isSelected
                              ? colorScheme.onSurface
                              : colorScheme.onSurface.withValues(alpha: 0.6),
                        ),
                        overflow: TextOverflow.ellipsis,
                        maxLines: 1,
                      ),
              ),
              if (widget.selectedPerson != null)
                GestureDetector(
                  onTap: () => _selectPerson(null),
                  child: Container(
                    padding: const EdgeInsets.all(4),
                    child: Icon(Icons.clear, color: colorScheme.error, size: 18),
                  ),
                )
              else ...[
                Tooltip(
                  message: AppLocalizations.of(context).perCmbAddPerson,
                  child: IconButton(
                    visualDensity: VisualDensity.compact,
                    icon: Icon(Icons.add, color: colorScheme.primary, size: 22),
                    onPressed: _addNewPersonFromField,
                    padding: EdgeInsets.zero,
                    constraints: const BoxConstraints(minWidth: 36, minHeight: 36),
                  ),
                ),
                Icon(Icons.arrow_drop_down, color: colorScheme.onSurface.withValues(alpha: 0.6)),
              ],
            ],
          ),
        ),
      );
    }

    return CompositedTransformTarget(
      link: _layerLink,
      child: LayoutBuilder(
        builder: (context, constraints) {
          final w = constraints.maxWidth;
          if ((_desktopFieldWidth - w).abs() > 0.5) {
            WidgetsBinding.instance.addPostFrameCallback((_) {
              if (!mounted) return;
              if ((_desktopFieldWidth - w).abs() > 0.5) {
                setState(() => _desktopFieldWidth = w);
                _desktopOverlayEntry?.markNeedsBuild();
              }
            });
          }
          return Focus(
            onKeyEvent: _onFieldKeyEvent,
            child: TextField(
              controller: _searchController,
              focusNode: _fieldFocus,
              decoration: widget.dense
                  ? InvoiceFormFieldMetrics.mergeDecoration(
                      context,
                      InputDecoration(
                        labelText: (widget.label ?? AppLocalizations.of(context).person),
                        hintText: (widget.hintText ?? AppLocalizations.of(context).repairShopPersonHint),
                        suffixIconConstraints: const BoxConstraints(
                          minHeight: 36,
                          maxHeight: 36,
                          minWidth: 72,
                          maxWidth: 104,
                        ),
                        suffixIcon: Align(
                          alignment: AlignmentDirectional.centerEnd,
                          child: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              IconButton(
                                tooltip: AppLocalizations.of(context).perCmbAddPerson,
                                icon: Icon(Icons.add, color: colorScheme.primary, size: 20),
                                onPressed: _addNewPersonFromField,
                                visualDensity: VisualDensity.compact,
                                padding: EdgeInsets.zero,
                                constraints: InvoiceFormFieldMetrics.compactSuffixIconConstraints,
                              ),
                              if (_isSearching)
                                const Padding(
                                  padding: EdgeInsetsDirectional.only(end: 4),
                                  child: SizedBox(
                                    width: 16,
                                    height: 16,
                                    child: CircularProgressIndicator(strokeWidth: 2),
                                  ),
                                ),
                              IconButton(
                                tooltip: AppLocalizations.of(context).perCmbAdvancedSelection,
                                icon: Icon(Icons.manage_search_rounded, color: colorScheme.primary, size: 20),
                                onPressed: _showPersonPicker,
                                visualDensity: VisualDensity.compact,
                                padding: EdgeInsets.zero,
                                constraints: InvoiceFormFieldMetrics.compactSuffixIconConstraints,
                              ),
                            ],
                          ),
                        ),
                      ),
                    )
                  : InputDecoration(
                      labelText: (widget.label ?? AppLocalizations.of(context).person),
                      hintText: (widget.hintText ?? AppLocalizations.of(context).repairShopPersonHint),
                      border: const OutlineInputBorder(),
                      prefixIcon: const Icon(Icons.person_search),
                      suffixIconConstraints: const BoxConstraints(
                        minHeight: 40,
                        maxHeight: 40,
                        minWidth: 72,
                        maxWidth: 104,
                      ),
                      suffixIcon: Align(
                        alignment: AlignmentDirectional.centerEnd,
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            IconButton(
                              tooltip: AppLocalizations.of(context).perCmbAddPerson,
                              icon: Icon(Icons.add, color: colorScheme.primary),
                              onPressed: _addNewPersonFromField,
                              visualDensity: VisualDensity.compact,
                              padding: EdgeInsets.zero,
                              constraints: const BoxConstraints(minWidth: 40, minHeight: 40),
                            ),
                            if (_isSearching)
                              const Padding(
                                padding: EdgeInsetsDirectional.only(end: 4),
                                child: SizedBox(
                                  width: 18,
                                  height: 18,
                                  child: CircularProgressIndicator(strokeWidth: 2),
                                ),
                              ),
                            IconButton(
                              tooltip: AppLocalizations.of(context).perCmbAdvancedSelection,
                              icon: Icon(Icons.manage_search_rounded, color: colorScheme.primary),
                              onPressed: _showPersonPicker,
                              visualDensity: VisualDensity.compact,
                              padding: EdgeInsets.zero,
                              constraints: const BoxConstraints(minWidth: 40, minHeight: 40),
                            ),
                          ],
                        ),
                      ),
                    ),
              onTap: () {
                _showDesktopOverlay();
                if (_searchController.text.trim().isEmpty) {
                  _loadRecentPersons();
                }
              },
              onChanged: (query) {
                if (_suppressFieldNotifications) return;
                final trimmed = query.trim();
                if (trimmed.isEmpty && widget.selectedPerson != null) {
                  widget.onChanged(null);
                } else if (widget.selectedPerson != null &&
                    trimmed != (widget.selectedPerson?.displayName ?? '').trim()) {
                  widget.onChanged(null);
                }
                _onSearchChanged(query);
                _showDesktopOverlay();
              },
              onSubmitted: (_) => _selectHighlighted(),
            ),
          );
        },
      ),
    );
  }
}

class _PersonPickerBottomSheet extends StatefulWidget {
  final ValueNotifier<_PersonPickerState> pickerStateNotifier;
  final Person? selectedPerson;
  final Function(Person?) onPersonSelected;
  final TextEditingController searchController;
  final Function(String) onSearchChanged;
  final String? label;
  final String searchHint;
  final List<String>? personTypes;
  final VoidCallback onLoadMore;
  final VoidCallback? onAddNew;

  const _PersonPickerBottomSheet({
    required this.pickerStateNotifier,
    required this.selectedPerson,
    required this.onPersonSelected,
    required this.searchController,
    required this.onSearchChanged,
    required this.label,
    required this.searchHint,
    this.personTypes,
    required this.onLoadMore,
    this.onAddNew,
  });

  @override
  State<_PersonPickerBottomSheet> createState() => _PersonPickerBottomSheetState();
}

class _PersonPickerBottomSheetState extends State<_PersonPickerBottomSheet> {
  late final ScrollController _scrollController;
  final FocusNode _searchFocus = FocusNode();

  @override
  void initState() {
    super.initState();
    _scrollController = ScrollController()..addListener(_onScroll);
  }

  @override
  void dispose() {
    _searchFocus.dispose();
    _scrollController.removeListener(_onScroll);
    _scrollController.dispose();
    super.dispose();
  }

  void _onScroll() {
    if (!_scrollController.hasClients) return;
    final position = _scrollController.position;
    if (position.pixels >= position.maxScrollExtent - 200) {
      widget.onLoadMore();
    }
  }

  @override
  Widget build(BuildContext context) {
    print('[PersonPickerBottomSheet] build called');
    final theme = Theme.of(context);

    return Container(
      height: MediaQuery.of(context).size.height * 0.7,
      padding: const EdgeInsets.all(16),
      child: Column(
        children: [
          Row(
            children: [
              Text(
                (widget.label ?? AppLocalizations.of(context).person),
                style: theme.textTheme.titleMedium?.copyWith(
                  fontWeight: FontWeight.w600,
                ),
              ),
              const Spacer(),
              if (widget.onAddNew != null)
                IconButton(
                  onPressed: widget.onAddNew,
                  icon: const Icon(Icons.add),
                  tooltip: AppLocalizations.of(context).perCmbAddPerson,
                  color: theme.colorScheme.primary,
                ),
              IconButton(
                onPressed: () => Navigator.pop(context),
                icon: const Icon(Icons.close),
              ),
            ],
          ),
          const SizedBox(height: 16),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: TextField(
                  controller: widget.searchController,
                  focusNode: _searchFocus,
                  decoration: InputDecoration(
                    hintText: widget.searchHint,
                    prefixIcon: const Icon(Icons.search),
                    border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(8),
                    ),
                  ),
                  onChanged: widget.onSearchChanged,
                ),
              ),
              SizedBox(
                width: 40,
                height: kMinInteractiveDimension,
                child: ValueListenableBuilder<_PersonPickerState>(
                  valueListenable: widget.pickerStateNotifier,
                  builder: (context, pickerState, _) {
                    if (!pickerState.isSearching) {
                      return const SizedBox.shrink();
                    }
                    return const Padding(
                      padding: EdgeInsetsDirectional.only(start: 8, top: 12),
                      child: SizedBox(
                        width: 20,
                        height: 20,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      ),
                    );
                  },
                ),
              ),
            ],
          ),
          const SizedBox(height: 16),
          Expanded(
            child: ValueListenableBuilder<_PersonPickerState>(
              valueListenable: widget.pickerStateNotifier,
              builder: (context, pickerState, _) {
                print(
                  '[PersonPickerBottomSheet] list rebuild persons=${pickerState.persons.length} loading=${pickerState.isLoading}',
                );
                return _buildPersonsList(context, pickerState);
              },
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildPersonsList(BuildContext context, _PersonPickerState pickerState) {
    print('[PersonPickerBottomSheet] _buildPersonsList called - persons count: ${pickerState.persons.length}, isLoading: ${pickerState.isLoading}, hasSearched: ${pickerState.hasSearched}');
    final theme = Theme.of(context);
    final colorScheme = theme.colorScheme;

    if (pickerState.isLoading) {
      print('[PersonPickerBottomSheet] Showing loading indicator');
      return const Center(child: CircularProgressIndicator());
    }

    if (pickerState.persons.isEmpty) {
      print('[PersonPickerBottomSheet] Showing empty state - hasSearched: ${pickerState.hasSearched}');
      return Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(
              Icons.person_off,
              size: 48,
              color: colorScheme.onSurface.withValues(alpha: 0.5),
            ),
            const SizedBox(height: 16),
            Text(
              pickerState.hasSearched 
                  ? AppLocalizations.of(context).perCmbNoPersonMatchedTheseDetails
                  : AppLocalizations.of(context).perCmbNoPeopleAreRecorded,
              style: theme.textTheme.bodyLarge?.copyWith(
                color: colorScheme.onSurface.withValues(alpha: 0.7),
              ),
            ),
            if (widget.personTypes != null && widget.personTypes!.isNotEmpty) ...[
              const SizedBox(height: 8),
              Text(
                AppLocalizations.of(context).perCmbFilterP0('${widget.personTypes!.join(', ')}'),
                style: theme.textTheme.bodySmall?.copyWith(
                  color: colorScheme.onSurface.withValues(alpha: 0.5),
                ),
              ),
            ],
          ],
        ),
      );
    }

    print('[PersonPickerBottomSheet] Building ListView with ${pickerState.persons.length} items');
    return ListView.builder(
      controller: _scrollController,
      itemCount: pickerState.persons.length +
          ((pickerState.isLoadingMore || (pickerState.isSearching && pickerState.persons.isNotEmpty)) ? 1 : 0),
      itemBuilder: (context, index) {
        if (index == pickerState.persons.length &&
            (pickerState.isLoadingMore || (pickerState.isSearching && pickerState.persons.isNotEmpty))) {
          return const Padding(
            padding: EdgeInsets.symmetric(vertical: 16),
            child: Center(
              child: SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2)),
            ),
          );
        }
        final person = pickerState.persons[index];
        final isSelected = widget.selectedPerson?.id == person.id;
        
        return ListTile(
          leading: CircleAvatar(
            backgroundColor: colorScheme.primaryContainer,
            child: Icon(
              Icons.person,
              color: colorScheme.onPrimaryContainer,
            ),
          ),
          title: Text(person.displayName),
          subtitle: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (person.personTypes.isNotEmpty)
                Text(
                  person.personTypes.first.localizedName(AppLocalizations.of(context)),
                  style: theme.textTheme.bodySmall?.copyWith(
                    color: colorScheme.primary,
                  ),
                ),
              if (person.phone != null)
                Text(
                  AppLocalizations.of(context).perCmbPhoneP0('${person.phone}'),
                  style: theme.textTheme.bodySmall,
                ),
              if (person.email != null)
                Text(
                  AppLocalizations.of(context).perCmbEmailP0('${person.email}'),
                  style: theme.textTheme.bodySmall,
                ),
            ],
          ),
          trailing: isSelected
              ? Icon(
                  Icons.check_circle,
                  color: colorScheme.primary,
                )
              : null,
          onTap: () {
            widget.onPersonSelected(person);
            Navigator.pop(context);
          },
        );
      },
    );
  }
}
