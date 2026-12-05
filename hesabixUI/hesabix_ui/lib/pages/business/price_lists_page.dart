import 'package:hesabix_ui/theme/glass.dart';
import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import '../../services/price_list_service.dart';
import '../../core/api_client.dart';
import '../../core/auth_store.dart';
import '../../utils/date_formatters.dart';
import '../../utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

class PriceListsPage extends StatefulWidget {
  final int businessId;
  final AuthStore authStore;

  const PriceListsPage({super.key, required this.businessId, required this.authStore});

  @override
  State<PriceListsPage> createState() => _PriceListsPageState();
}

class _PriceListsPageState extends State<PriceListsPage> {
  final _svc = PriceListService(apiClient: ApiClient());
  final _searchController = TextEditingController();
  List<Map<String, dynamic>> _priceLists = [];
  bool _loading = false;

  @override
  void initState() {
    super.initState();
    _loadPriceLists();
  }

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  Future<void> _loadPriceLists() async {
    setState(() => _loading = true);
    try {
      final result = await _svc.listPriceLists(
        businessId: widget.businessId,
        search: _searchController.text.trim().isNotEmpty
            ? _searchController.text.trim()
            : null,
      );
      final items = result['items'] as List<dynamic>? ?? [];
      setState(() {
        _priceLists = items.map<Map<String, dynamic>>((e) => Map<String, dynamic>.from(e)).toList();
        _loading = false;
      });
    } catch (e) {
      setState(() => _loading = false);
      if (mounted) {
        SnackBarHelper.show(
        context,
        message:
            appL10n().priceListErrorLoadingListsP0('${ErrorExtractor.forContext(e, context)}'),
      );
      }
    }
  }

  void _onSearchChanged(String _) {
    _loadPriceLists();
  }


  @override
  Widget build(BuildContext context) {
    final t = appL10n();

    return Column(
      children: [
        // Search bar
        Padding(
          padding: const EdgeInsets.all(16.0),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.center,
            children: [
              Expanded(
                child: TextField(
                  controller: _searchController,
                  decoration: InputDecoration(
                    labelText: appL10n().priceListSearchPriceLists,
                    prefixIcon: Icon(Icons.search),
                    border: OutlineInputBorder(),
                  ),
                  onChanged: _onSearchChanged,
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
                      onPressed: () {
                        _searchController.clear();
                        _onSearchChanged('');
                      },
                    );
                  },
                ),
              ),
            ],
          ),
        ),
        // Header with create button
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16.0),
          child: Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(
                t.priceLists,
                style: Theme.of(context).textTheme.titleLarge,
              ),
              Row(
                children: [
                  IconButton(
                    onPressed: _loadPriceLists,
                    icon: const Icon(Icons.refresh),
                    tooltip: appL10n().whLocRefresh,
                  ),
                  ElevatedButton.icon(
                    onPressed: () async {
                      final ok = await _openCreateDialog(context);
                      if (ok == true) {
                        _loadPriceLists();
                      }
                    },
                    icon: const Icon(Icons.add),
                    label: Text(appL10n().priceListCreatePriceList),
                  ),
                ],
              ),
            ],
          ),
        ),
        const Divider(),
        // Price lists list
        Expanded(
          child: _loading
              ? const Center(child: CircularProgressIndicator())
              : _priceLists.isEmpty
                  ? Center(
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          Icon(
                            Icons.price_change_outlined,
                            size: 64,
                            color: Colors.grey[400],
                          ),
                          const SizedBox(height: 16),
                          Text(
                            _searchController.text.trim().isNotEmpty
                                ? appL10n().priceListNoPriceListsFound
                                : appL10n().priceListThereAreNoPriceLists,
                            style: Theme.of(context).textTheme.titleMedium?.copyWith(
                                  color: Colors.grey[600],
                                ),
                          ),
                          if (_searchController.text.trim().isEmpty) ...[
                            const SizedBox(height: 8),
                            Text(
                              appL10n().priceListCreateANewPriceListTo,
                              style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                                    color: Colors.grey[500],
                                  ),
                            ),
                          ],
                        ],
                      ),
                    )
                  : ListView.separated(
                      padding: const EdgeInsets.all(16.0),
                      itemCount: _priceLists.length,
                      separatorBuilder: (context, index) => const SizedBox(height: 8),
                      itemBuilder: (context, index) {
                        final priceList = _priceLists[index];
                        final isActive = priceList['is_active'] == true;
                        return Card(
                          child: ListTile(
                            leading: CircleAvatar(
                              backgroundColor: isActive 
                                  ? Theme.of(context).primaryColor.withValues(alpha: 0.1)
                                  : Colors.grey.withValues(alpha: 0.1),
                              child: Icon(
                                Icons.price_change,
                                color: isActive 
                                    ? Theme.of(context).primaryColor
                                    : Colors.grey,
                              ),
                            ),
                            title: Row(
                              children: [
                                Expanded(
                                  child: Text(
                                    priceList['name']?.toString() ?? appL10n().apiKeyWithoutName,
                                    style: TextStyle(
                                      fontWeight: FontWeight.w500,
                                      color: isActive ? null : Colors.grey,
                                    ),
                                  ),
                                ),
                                if (!isActive)
                                  Container(
                                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                                    decoration: BoxDecoration(
                                      color: Colors.grey.withValues(alpha: 0.2),
                                      borderRadius: BorderRadius.circular(12),
                                    ),
                                    child: Text(
                                      appL10n().authChannelUnavailable,
                                      style: TextStyle(
                                        fontSize: 12,
                                        color: Colors.grey[600],
                                      ),
                                    ),
                                  ),
                              ],
                            ),
                            subtitle: Text(
                              appL10n().priceListCreatedP0('${DateFormatters.formatServerDate(priceList['created_at_formatted'])}'),
                            ),
                            trailing: Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                IconButton(
                                  icon: Icon(Icons.edit),
                                  onPressed: () => _openEditDialog(context, priceList),
                                  tooltip: appL10n().reportTemplateEdit,
                                ),
                                IconButton(
                                  icon: Icon(Icons.delete, color: SemanticColorResolver.negative(context)),
                                  onPressed: () => _deletePriceList(context, priceList),
                                  tooltip: appL10n().reportTemplateDelete,
                                ),
                              ],
                            ),
                            onTap: () => _openEditDialog(context, priceList),
                          ),
                        );
                      },
                    ),
        ),
      ],
    );
  }

  Future<bool?> _openCreateDialog(BuildContext context) async {
    final formKey = GlobalKey<FormState>();
    String name = '';

    return showGlassDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(appL10n().priceListCreatePriceList),
        content: SizedBox(
          width: 400,
          child: Form(
            key: formKey,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextFormField(
                  decoration: InputDecoration(
                    labelText: appL10n().priceListPriceListName,
                    border: OutlineInputBorder(),
                  ),
                  validator: (v) => (v == null || v.trim().isEmpty) ? appL10n().priceListPriceListNameIsRequired : null,
                  onChanged: (v) => name = v,
                ),
              ],
            ),
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: Text(appL10n().cancel),
          ),
          FilledButton(
            onPressed: () async {
              if (!(formKey.currentState?.validate() ?? false)) return;
              try {
                await _svc.createPriceList(
                  businessId: widget.businessId,
                  payload: {'name': name.trim()},
                );
                if (!ctx.mounted) return;
                Navigator.of(ctx).pop(true);
                SnackBarHelper.show(ctx, message: appL10n().priceListPriceListCreated);
              } catch (e) {
                if (!ctx.mounted) return;
                SnackBarHelper.show(
                ctx,
                message:
                    appL10n().priceListErrorCreatingPriceListP0('${ErrorExtractor.forContext(e, ctx)}'),
              );
              }
            },
            child: Text(appL10n().create),
          ),
        ],
      ),
    );
  }

  Future<void> _openEditDialog(BuildContext context, Map<String, dynamic> priceList) async {
    final formKey = GlobalKey<FormState>();
    String name = priceList['name']?.toString() ?? '';
    bool isActive = priceList['is_active'] == true;
    final priceListId = priceList['id'] as int;

    final result = await showGlassDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(appL10n().priceListEditPriceList),
        content: SizedBox(
          width: 400,
          child: Form(
            key: formKey,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextFormField(
                  initialValue: name,
                  decoration: InputDecoration(
                    labelText: appL10n().priceListPriceListName,
                    border: OutlineInputBorder(),
                  ),
                  validator: (v) => (v == null || v.trim().isEmpty) ? appL10n().priceListPriceListNameIsRequired : null,
                  onChanged: (v) => name = v,
                ),
                const SizedBox(height: 16),
                CheckboxListTile(
                  title: Text(appL10n().isActive),
                  subtitle: Text(appL10n().priceListPriceListIsAvailable),
                  value: isActive,
                  onChanged: (value) => setState(() => isActive = value ?? false),
                  controlAffinity: ListTileControlAffinity.leading,
                ),
              ],
            ),
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: Text(appL10n().cancel),
          ),
          FilledButton(
            onPressed: () async {
              if (!(formKey.currentState?.validate() ?? false)) return;
              try {
                await _svc.updatePriceList(
                  businessId: widget.businessId,
                  priceListId: priceListId,
                  payload: {
                    'name': name.trim(),
                    'is_active': isActive,
                  },
                );
                if (!ctx.mounted) return;
                Navigator.of(ctx).pop(true);
                SnackBarHelper.show(ctx, message: appL10n().priceListPriceListUpdated);
              } catch (e) {
                if (!ctx.mounted) return;
                SnackBarHelper.show(
                ctx,
                message:
                    appL10n().priceListErrorEditingPriceListP0('${ErrorExtractor.forContext(e, ctx)}'),
              );
              }
            },
            child: Text(appL10n().save),
          ),
        ],
      ),
    );

    if (result == true) {
      _loadPriceLists();
    }
  }

  Future<void> _deletePriceList(BuildContext context, Map<String, dynamic> priceList) async {
    final priceListName = priceList['name']?.toString() ?? appL10n().apiKeyWithoutName;
    final priceListId = priceList['id'] as int;

    final confirmed = await showGlassDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(appL10n().priceListDeletePriceList),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(appL10n().priceListDeletePriceListP0('${priceListName}')),
            SizedBox(height: 16),
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: SemanticColorResolver.negative(context).withValues(alpha: 0.1),
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: SemanticColorResolver.negative(context).withValues(alpha: 0.3)),
              ),
              child: Row(
                children: [
                  Icon(Icons.warning, color: SemanticColorResolver.negative(context), size: 20),
                  SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      appL10n().priceListAllPricesInThisListWill,
                      style: TextStyle(
                        color: SemanticColorResolver.negative(context),
                        fontSize: 14,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: Text(appL10n().cancel),
          ),
          FilledButton(
            onPressed: () => Navigator.of(ctx).pop(true),
            style: FilledButton.styleFrom(backgroundColor: SemanticColorResolver.negative(context)),
            child: Text(appL10n().reportTemplateDelete),
          ),
        ],
      ),
    );

    if (confirmed == true) {
      if (!context.mounted) return;
      final ctx = context;
      try {
        final success = await _svc.deletePriceList(
          businessId: widget.businessId,
          priceListId: priceListId,
        );
        
        if (!ctx.mounted) return;
        if (success) {
          SnackBarHelper.show(ctx, message: appL10n().priceListPriceListP0WasDeleted('${priceListName}'));
          _loadPriceLists(); // Refresh the list
        } else {
          SnackBarHelper.show(ctx, message: appL10n().priceListErrorDeletingPriceList);
        }
      } catch (e) {
        if (!ctx.mounted) return;
        SnackBarHelper.show(
        ctx,
        message:
            appL10n().priceListErrorDeletingPriceListP0('${ErrorExtractor.forContext(e, ctx)}'),
      );
      }
    }
  }
}


