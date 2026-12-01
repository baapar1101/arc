import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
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
            AppLocalizations.of(context).priceListErrorLoadingListsP0('${ErrorExtractor.forContext(e, context)}'),
      );
      }
    }
  }

  void _onSearchChanged(String _) {
    _loadPriceLists();
  }


  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);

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
                    labelText: AppLocalizations.of(context).priceListSearchPriceLists,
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
                    tooltip: AppLocalizations.of(context).whLocRefresh,
                  ),
                  ElevatedButton.icon(
                    onPressed: () async {
                      final ok = await _openCreateDialog(context);
                      if (ok == true) {
                        _loadPriceLists();
                      }
                    },
                    icon: const Icon(Icons.add),
                    label: Text(AppLocalizations.of(context).priceListCreatePriceList),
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
                                ? AppLocalizations.of(context).priceListNoPriceListsFound
                                : AppLocalizations.of(context).priceListThereAreNoPriceLists,
                            style: Theme.of(context).textTheme.titleMedium?.copyWith(
                                  color: Colors.grey[600],
                                ),
                          ),
                          if (_searchController.text.trim().isEmpty) ...[
                            const SizedBox(height: 8),
                            Text(
                              AppLocalizations.of(context).priceListCreateANewPriceListTo,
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
                                    priceList['name']?.toString() ?? AppLocalizations.of(context).apiKeyWithoutName,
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
                                      AppLocalizations.of(context).authChannelUnavailable,
                                      style: TextStyle(
                                        fontSize: 12,
                                        color: Colors.grey[600],
                                      ),
                                    ),
                                  ),
                              ],
                            ),
                            subtitle: Text(
                              AppLocalizations.of(context).priceListCreatedP0('${DateFormatters.formatServerDate(priceList['created_at_formatted'])}'),
                            ),
                            trailing: Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                IconButton(
                                  icon: Icon(Icons.edit),
                                  onPressed: () => _openEditDialog(context, priceList),
                                  tooltip: AppLocalizations.of(context).reportTemplateEdit,
                                ),
                                IconButton(
                                  icon: Icon(Icons.delete, color: SemanticColorResolver.negative(context)),
                                  onPressed: () => _deletePriceList(context, priceList),
                                  tooltip: AppLocalizations.of(context).reportTemplateDelete,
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

    return showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(AppLocalizations.of(context).priceListCreatePriceList),
        content: SizedBox(
          width: 400,
          child: Form(
            key: formKey,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextFormField(
                  decoration: InputDecoration(
                    labelText: AppLocalizations.of(context).priceListPriceListName,
                    border: OutlineInputBorder(),
                  ),
                  validator: (v) => (v == null || v.trim().isEmpty) ? AppLocalizations.of(context).priceListPriceListNameIsRequired : null,
                  onChanged: (v) => name = v,
                ),
              ],
            ),
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: Text(AppLocalizations.of(context).cancel),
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
                SnackBarHelper.show(ctx, message: AppLocalizations.of(context).priceListPriceListCreated);
              } catch (e) {
                if (!ctx.mounted) return;
                SnackBarHelper.show(
                ctx,
                message:
                    AppLocalizations.of(context).priceListErrorCreatingPriceListP0('${ErrorExtractor.forContext(e, ctx)}'),
              );
              }
            },
            child: Text(AppLocalizations.of(context).create),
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

    final result = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(AppLocalizations.of(context).priceListEditPriceList),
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
                    labelText: AppLocalizations.of(context).priceListPriceListName,
                    border: OutlineInputBorder(),
                  ),
                  validator: (v) => (v == null || v.trim().isEmpty) ? AppLocalizations.of(context).priceListPriceListNameIsRequired : null,
                  onChanged: (v) => name = v,
                ),
                const SizedBox(height: 16),
                CheckboxListTile(
                  title: Text(AppLocalizations.of(context).isActive),
                  subtitle: Text(AppLocalizations.of(context).priceListPriceListIsAvailable),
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
            child: Text(AppLocalizations.of(context).cancel),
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
                SnackBarHelper.show(ctx, message: AppLocalizations.of(context).priceListPriceListUpdated);
              } catch (e) {
                if (!ctx.mounted) return;
                SnackBarHelper.show(
                ctx,
                message:
                    AppLocalizations.of(context).priceListErrorEditingPriceListP0('${ErrorExtractor.forContext(e, ctx)}'),
              );
              }
            },
            child: Text(AppLocalizations.of(context).save),
          ),
        ],
      ),
    );

    if (result == true) {
      _loadPriceLists();
    }
  }

  Future<void> _deletePriceList(BuildContext context, Map<String, dynamic> priceList) async {
    final priceListName = priceList['name']?.toString() ?? AppLocalizations.of(context).apiKeyWithoutName;
    final priceListId = priceList['id'] as int;

    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(AppLocalizations.of(context).priceListDeletePriceList),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(AppLocalizations.of(context).priceListDeletePriceListP0('${priceListName}')),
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
                      AppLocalizations.of(context).priceListAllPricesInThisListWill,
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
            child: Text(AppLocalizations.of(context).cancel),
          ),
          FilledButton(
            onPressed: () => Navigator.of(ctx).pop(true),
            style: FilledButton.styleFrom(backgroundColor: SemanticColorResolver.negative(context)),
            child: Text(AppLocalizations.of(context).reportTemplateDelete),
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
          SnackBarHelper.show(ctx, message: AppLocalizations.of(context).priceListPriceListP0WasDeleted('${priceListName}'));
          _loadPriceLists(); // Refresh the list
        } else {
          SnackBarHelper.show(ctx, message: AppLocalizations.of(context).priceListErrorDeletingPriceList);
        }
      } catch (e) {
        if (!ctx.mounted) return;
        SnackBarHelper.show(
        ctx,
        message:
            AppLocalizations.of(context).priceListErrorDeletingPriceListP0('${ErrorExtractor.forContext(e, ctx)}'),
      );
      }
    }
  }
}


