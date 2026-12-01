import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/core/calendar_controller.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/core/fiscal_year_controller.dart';
import 'package:hesabix_ui/widgets/date_input_field.dart';
import 'package:hesabix_ui/widgets/data_table/data_table_widget.dart';
import 'package:hesabix_ui/widgets/data_table/data_table_config.dart';
import 'package:hesabix_ui/services/list_filter_preferences_service.dart';
import 'package:hesabix_ui/services/business_dashboard_service.dart';
import 'package:hesabix_ui/services/warehouse_service.dart';
import 'package:hesabix_ui/services/category_service.dart';
import 'package:hesabix_ui/widgets/data_table/helpers/data_table_utils.dart';
import 'package:hesabix_ui/widgets/invoice/product_combobox_widget.dart';
import 'package:hesabix_ui/widgets/category/category_picker_field.dart';
import 'package:hesabix_ui/models/warehouse_model.dart';
import 'package:hesabix_ui/core/date_utils.dart';
import 'package:hesabix_ui/core/hesabix_back.dart';

class InventoryKardexReportPage extends StatefulWidget {
  final int businessId;
  final CalendarController calendarController;
  
  const InventoryKardexReportPage({
    super.key,
    required this.businessId,
    required this.calendarController,
  });

  @override
  State<InventoryKardexReportPage> createState() => _InventoryKardexReportPageState();
}

class _InventoryKardexReportPageState extends State<InventoryKardexReportPage> {
  // Filters
  DateTime? _fromDate;
  DateTime? _toDate;
  int? _selectedFiscalYearId;
  int? _selectedWarehouseId;
  int? _selectedCategoryId;
  Map<String, dynamic>? _selectedProduct;
  
  // Data
  List<Map<String, dynamic>> _fiscalYears = [];
  List<Warehouse> _warehouses = [];
  List<Map<String, dynamic>> _categories = [];

  @override
  void initState() {
    super.initState();
    _loadFiscalYears();
    _loadWarehouses();
    _loadCategories();
  }

  Future<void> _loadFiscalYears() async {
    try {
      final svc = BusinessDashboardService(ApiClient());
      final items = await svc.listFiscalYears(widget.businessId);
      final defaultFyId = await FiscalYearController.resolveDefaultId(widget.businessId, items);
      if (!mounted) return;
      setState(() {
        _fiscalYears = items;
        _selectedFiscalYearId = defaultFyId;
      });
    } catch (_) {
      // ignore errors
    }
  }

  Future<void> _loadWarehouses() async {
    try {
      final svc = WarehouseService();
      final items = await svc.listWarehouses(businessId: widget.businessId);
      if (!mounted) return;
      setState(() {
        _warehouses = items;
      });
    } catch (_) {
      // ignore errors
    }
  }

  Future<void> _loadCategories() async {
    try {
      final svc = CategoryService(ApiClient());
      final items = await svc.getTree(businessId: widget.businessId);
      if (!mounted) return;
      setState(() {
        _categories = items;
      });
    } catch (_) {
      // ignore errors
    }
  }

  void _refreshData() {
    if (mounted) {
      setState(() {});
    }
  }

  // تابع برای جمع‌آوری تمام ID های زیرشاخه‌های یک دسته‌بندی
  List<int> _getAllCategoryIds(int categoryId, List<Map<String, dynamic>> categories) {
    final result = <int>[categoryId];
    
    // تابع بازگشتی برای پیدا کردن زیرشاخه‌ها
    void findChildren(int parentId, List<Map<String, dynamic>> tree) {
      for (final cat in tree) {
        final id = cat['id'] as int?;
        
        if (id != null) {
          // بررسی اینکه آیا این دسته‌بندی فرزند parentId است
          final parentIdFromTree = cat['parent_id'] as int?;
          if (parentIdFromTree == parentId) {
            result.add(id);
            // ادامه جستجو در زیرشاخه‌های این دسته‌بندی
            final children = cat['children'] as List<dynamic>?;
            if (children != null && children.isNotEmpty) {
              findChildren(id, children.cast<Map<String, dynamic>>());
            }
          }
          
          // بررسی زیرشاخه‌های این دسته‌بندی
          final children = cat['children'] as List<dynamic>?;
          if (children != null && children.isNotEmpty) {
            findChildren(parentId, children.cast<Map<String, dynamic>>());
          }
        }
      }
    }
    
    findChildren(categoryId, categories);
    return result;
  }

  Map<String, dynamic> _additionalParams() {
    // اگر دسته‌بندی انتخاب شده، تمام زیرشاخه‌هایش را هم اضافه کن
    List<int>? categoryIds;
    if (_selectedCategoryId != null) {
      categoryIds = _getAllCategoryIds(_selectedCategoryId!, _categories);
    }
    
    return {
      if (_fromDate != null) 'date_from': _fromDate!.toIso8601String().split('T').first,
      if (_toDate != null) 'date_to': _toDate!.toIso8601String().split('T').first,
      if (_selectedFiscalYearId != null) 'fiscal_year_id': _selectedFiscalYearId,
      if (_selectedWarehouseId != null) 'warehouse_ids': [_selectedWarehouseId],
      if (categoryIds != null) 'category_ids': categoryIds,
      if (_selectedProduct != null) 'product_ids': [_selectedProduct!['id']],
    };
  }

  String _formatNumber(dynamic value) {
    if (value == null) return '0';
    final n = value is num ? value.toDouble() : double.tryParse(value.toString()) ?? 0.0;
    return DataTableUtils.formatNumber(n);
  }

  String _formatDate(dynamic value) {
    if (value == null) return '';
    return HesabixDateUtils.formatForDisplay(
      value is DateTime ? value : (value is String ? DateTime.tryParse(value) : null),
      widget.calendarController.isJalali,
    );
  }

  DataTableConfig<Map<String, dynamic>> _buildTableConfig(AppLocalizations t) {
    return DataTableConfig<Map<String, dynamic>>(
      endpoint: '/api/v1/products/businesses/${widget.businessId}/reports/inventory-kardex',
      businessId: widget.businessId,
      persistTableFiltersPageId: ListFilterPageIds.inventoryKardexReportTable,
      reportModuleKey: 'inventory_kardex',
      reportSubtype: 'list',
      title: t.reportsInventoryKardexTitle,
      showRowNumbers: false,
      columns: [
        DateColumn(
          'document_date',
          AppLocalizations.of(context).dateLabel,
          formatter: (item) {
            final m = item as Map<String, dynamic>;
            return _formatDate(m['document_date']);
          },
        ),
        TextColumn(
          'document_type_name',
          AppLocalizations.of(context).documentType,
          formatter: (item) => (item as Map<String, dynamic>)['document_type_name']?.toString() ?? '',
        ),
        TextColumn(
          'document_code',
          AppLocalizations.of(context).docDetailsDocumentNumber,
          formatter: (item) => (item as Map<String, dynamic>)['document_code']?.toString() ?? '',
        ),
        TextColumn(
          'product_code',
          AppLocalizations.of(context).barcodeBindingProductCode,
          formatter: (item) => (item as Map<String, dynamic>)['product_code']?.toString() ?? '',
        ),
        TextColumn(
          'product_name',
          AppLocalizations.of(context).productName,
          formatter: (item) => (item as Map<String, dynamic>)['product_name']?.toString() ?? '',
        ),
        NumberColumn(
          'quantity_in',
          AppLocalizations.of(context).login,
          formatter: (item) => _formatNumber((item as Map<String, dynamic>)['quantity_in']),
        ),
        NumberColumn(
          'quantity_out',
          AppLocalizations.of(context).logout,
          formatter: (item) => _formatNumber((item as Map<String, dynamic>)['quantity_out']),
        ),
        NumberColumn(
          'balance',
          AppLocalizations.of(context).installmentsTableRemaining,
          formatter: (item) => _formatNumber((item as Map<String, dynamic>)['balance']),
        ),
        NumberColumn(
          'unit_price',
          AppLocalizations.of(context).unitPrice,
          formatter: (item) => _formatNumber((item as Map<String, dynamic>)['unit_price']),
        ),
        NumberColumn(
          'total_amount',
          AppLocalizations.of(context).totalAmount,
          formatter: (item) => _formatNumber((item as Map<String, dynamic>)['total_amount']),
        ),
        TextColumn(
          'warehouse_name',
          AppLocalizations.of(context).advancedProductionColWarehouse,
          formatter: (item) => (item as Map<String, dynamic>)['warehouse_name']?.toString() ?? '',
        ),
        TextColumn(
          'description',
          AppLocalizations.of(context).reportTemplateFieldDescription,
          formatter: (item) => (item as Map<String, dynamic>)['description']?.toString() ?? '',
        ),
      ],
      searchFields: const ['product_code', 'product_name', 'document_code'],
      defaultPageSize: 50,
      additionalParams: _additionalParams(),
      showExportButtons: true,
      excelEndpoint: '/api/v1/products/businesses/${widget.businessId}/reports/inventory-kardex/export/excel',
      pdfEndpoint: '/api/v1/products/businesses/${widget.businessId}/reports/inventory-kardex/export/pdf',
      getExportParams: () => _additionalParams(),
      expandBodyHeightToFitRows: true,
    );
  }

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    final cs = Theme.of(context).colorScheme;
    
    return Scaffold(
      backgroundColor: cs.surface,
      appBar: AppBar(
        leading: hesabixBackAppBarLeading(context, businessId: widget.businessId),
        title: Text(t.reportsInventoryKardexTitle),
        actions: [
          IconButton(
            icon: const Icon(Icons.refresh),
            tooltip: t.refresh,
            onPressed: _refreshData,
          ),
        ],
      ),
      body: Column(
        children: [
          // Filters
          Card(
            margin: const EdgeInsets.all(16),
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Wrap(
                spacing: 16,
                runSpacing: 16,
                children: [
                  // Fiscal Year
                  SizedBox(
                    width: 280,
                    child: DropdownButtonFormField<int>(
                      value: _selectedFiscalYearId,
                      decoration: InputDecoration(
                        labelText: AppLocalizations.of(context).installmentsFiltersFiscalYear,
                        border: const OutlineInputBorder(),
                        contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 16),
                      ),
                      items: _fiscalYears.map((fy) {
                        return DropdownMenuItem<int>(
                          value: fy['id'] as int?,
                          child: Text(
                            fy['title']?.toString() ?? '',
                            overflow: TextOverflow.ellipsis,
                            maxLines: 1,
                          ),
                        );
                      }).toList(),
                      onChanged: (value) {
                        setState(() {
                          _selectedFiscalYearId = value;
                        });
                        _refreshData();
                      },
                    ),
                  ),
                  
                  // Date From
                  SizedBox(
                    width: 180,
                    child: DateInputField(
                      value: _fromDate,
                      calendarController: widget.calendarController,
                      onChanged: (date) {
                        setState(() {
                          _fromDate = date;
                        });
                        _refreshData();
                      },
                    ),
                  ),
                  
                  // Date To
                  SizedBox(
                    width: 180,
                    child: DateInputField(
                      value: _toDate,
                      calendarController: widget.calendarController,
                      onChanged: (date) {
                        setState(() {
                          _toDate = date;
                        });
                        _refreshData();
                      },
                    ),
                  ),
                  
                  // Warehouse
                  SizedBox(
                    width: 220,
                    child: DropdownButtonFormField<int>(
                      value: _selectedWarehouseId,
                      decoration: InputDecoration(
                        labelText: AppLocalizations.of(context).advancedProductionColWarehouse,
                        border: const OutlineInputBorder(),
                        isDense: true,
                        contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 16),
                      ),
                      items: [
                        const DropdownMenuItem<int>(
                          value: null,
                          child: Text(AppLocalizations.of(context).invStockAllWarehouses),
                        ),
                        ..._warehouses.map((wh) {
                          return DropdownMenuItem<int>(
                            value: wh.id,
                            child: Text(
                              '${wh.code} - ${wh.name}',
                              overflow: TextOverflow.ellipsis,
                              maxLines: 1,
                            ),
                          );
                        }),
                      ],
                      onChanged: (value) {
                        setState(() {
                          _selectedWarehouseId = value;
                        });
                        _refreshData();
                      },
                    ),
                  ),
                  
                  // Category - استفاده از CategoryPickerField
                  SizedBox(
                    width: 280,
                    child: CategoryPickerField(
                      businessId: widget.businessId,
                      categoriesTree: _categories,
                      initialValue: _selectedCategoryId,
                      label: AppLocalizations.of(context).category,
                      onChanged: (value) {
                        setState(() {
                          _selectedCategoryId = value;
                        });
                        _refreshData();
                      },
                    ),
                  ),
                  
                  // Product
                  SizedBox(
                    width: 280,
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          AppLocalizations.of(context).product,
                          style: Theme.of(context).textTheme.labelMedium,
                        ),
                        const SizedBox(height: 8),
                        ProductComboboxWidget(
                          businessId: widget.businessId,
                          selectedProduct: _selectedProduct,
                          onChanged: (product) {
                            setState(() {
                              _selectedProduct = product;
                            });
                            _refreshData();
                          },
                          hintText: AppLocalizations.of(context).warrAllItems,
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
          
          // Data Table
          Expanded(
            child: DataTableWidget<Map<String, dynamic>>(
              key: ValueKey(
                '${_selectedFiscalYearId}_${_fromDate?.toIso8601String()}_${_toDate?.toIso8601String()}_${_selectedWarehouseId}_${_selectedCategoryId}_${_selectedProduct?['id']}',
              ),
              config: _buildTableConfig(t),
              fromJson: (json) => Map<String, dynamic>.from(json),
              calendarController: widget.calendarController,
            ),
          ),
        ],
      ),
    );
  }
}

