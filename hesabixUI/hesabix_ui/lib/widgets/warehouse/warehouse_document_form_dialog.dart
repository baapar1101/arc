import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:flutter/foundation.dart' show debugPrint;
import '../../services/warehouse_service.dart';
import '../../services/product_service.dart';
import '../../services/product_attribute_service.dart';
import '../../services/invoice_service.dart';
import '../../widgets/invoice/product_combobox_widget.dart';
import '../../widgets/invoice/warehouse_combobox_widget.dart';
import 'warehouse_location_dropdown.dart';
import '../../widgets/date_input_field.dart';
import '../../core/calendar_controller.dart';
import '../../utils/number_normalizer.dart' show parseFormattedNumber;
import '../../utils/responsive_helper.dart';
import '../../utils/number_formatters.dart' show formatWithThousands;
import '../../utils/attribute_formatter.dart';
import 'product_instance_form_dialog.dart';
import 'unique_product_selector_dialog.dart';
import '../invoice/invoice_line_variant_picker_dialog.dart';
import '../invoice/invoice_line_lot_picker_dialog.dart';
import '../../utils/snackbar_helper.dart';
import '../../utils/error_extractor.dart';
import '../../constants/frequent_description_scope.dart';
import '../inputs/frequent_description_text_field.dart';
import '../../l10n/app_localizations.dart';
import '../../core/api_client.dart';
import '../../core/date_utils.dart';
import '../../utils/warehouse_invoice_lines.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

class WarehouseDocumentFormDialog extends StatefulWidget {
  final int businessId;
  final int? documentId; // null = ایجاد جدید, not null = ویرایش
  final VoidCallback? onSuccess;
  final String? initialDocType;
  final DateTime? initialDocumentDate;
  final List<Map<String, dynamic>>? initialLines;
  final int? sourceInvoiceId;
  final String? sourceInvoiceCode;
  final String? sourceInvoiceType;
  final bool lockDocType;
  final CalendarController? calendarController;

  const WarehouseDocumentFormDialog({
    super.key,
    required this.businessId,
    this.documentId,
    this.onSuccess,
    this.initialDocType,
    this.initialDocumentDate,
    this.initialLines,
    this.sourceInvoiceId,
    this.sourceInvoiceCode,
    this.sourceInvoiceType,
    this.lockDocType = false,
    this.calendarController,
  });

  @override
  State<WarehouseDocumentFormDialog> createState() =>
      _WarehouseDocumentFormDialogState();
}

class _WarehouseDocumentFormDialogState
    extends State<WarehouseDocumentFormDialog> {
  final _formKey = GlobalKey<FormState>();
  final _svc = WarehouseService();
  final _productService = ProductService();
  final _attributeService = ProductAttributeService();
  final _invoiceService = InvoiceService();
  CalendarController? _calendarController;

  // اطلاعات کالاها برای بررسی یونیک بودن
  final Map<int, Map<String, dynamic>> _productCache =
      {}; // product_id -> product data
  final Map<int, List<Map<String, dynamic>>> _productAttributesCache =
      {}; // product_id -> attributes

  String? _docType;
  DateTime? _documentDate;
  int? _warehouseIdFrom;
  int? _warehouseIdTo;
  final List<Map<String, dynamic>> _lines = [];
  bool _saving = false;
  // فیلدهای ارسال
  String? _description;
  final TextEditingController _descriptionCtrl = TextEditingController();
  String? _deliveryMethod;
  String? _carrierName;
  String? _recipientName;
  String? _recipientPhone;
  String? _trackingNumber;
  // اطلاعات مقادیر خطوط فاکتور (مورد نیاز، از قبل، باقی مانده)
  InvoiceLineQuantitiesIndex? _lineQuantitiesIndex;
  bool _loadingQuantities = false;
  bool _loadingDocument = false; // برای بارگذاری حواله موجود در حالت ویرایش
  String? _documentStatus; // وضعیت حواله (draft, posted, cancelled)
  bool get _isFromInvoice => widget.sourceInvoiceId != null;
  bool get _isEditMode => widget.documentId != null;
  bool get _isDocTypeLocked =>
      widget.lockDocType || _isFromInvoice || _isEditMode;
  bool get _isPosted => _documentStatus == 'posted'; // آیا حواله قطعی شده است؟

  int? _asInt(dynamic value) {
    if (value is int) return value;
    if (value is num) return value.toInt();
    return null;
  }

  int? _invoiceItemLineId(Map<String, dynamic> line) {
    return _asInt(line['invoice_item_line_id']) ??
        _asInt(_lineExtra(line)['invoice_item_line_id']);
  }

  Map<String, double>? _quantitiesForLine(Map<String, dynamic> line) {
    if (_lineQuantitiesIndex == null) return null;
    return _lineQuantitiesIndex!.lookup(
      invoiceItemLineId: _invoiceItemLineId(line),
      productId: _asInt(line['product_id']),
    );
  }

  Map<String, double>? _quantitiesForLineInFieldUnit(Map<String, dynamic> line) {
    final raw = _quantitiesForLine(line);
    if (raw == null) return null;
    return {
      'required': _invoiceQtyToFieldUnit(line, raw['required'] ?? 0.0),
      'processed': _invoiceQtyToFieldUnit(line, raw['processed'] ?? 0.0),
      'remaining': _invoiceQtyToFieldUnit(line, raw['remaining'] ?? 0.0),
    };
  }

  double _lineQuantity(Map<String, dynamic> line) {
    return (line['quantity'] as num?)?.toDouble() ?? 0.0;
  }

  Map<String, dynamic> _lineExtra(Map<String, dynamic> line) {
    final extra = line['extra_info'];
    if (extra is Map) {
      return Map<String, dynamic>.from(extra);
    }
    return <String, dynamic>{};
  }

  bool _lineQuantityStoredAsMain(Map<String, dynamic> line) {
    final flag = _lineExtra(line)['inventory_quantity_unit']?.toString().toLowerCase();
    return flag == 'main' || flag == 'main_unit';
  }

  bool _isSecondaryUnitName(Map<String, dynamic> line, String? unit) {
    final selected = (unit ?? '').trim();
    if (selected.isEmpty) return false;
    final lower = selected.toLowerCase();
    if (lower == 'secondary' ||
        lower == 'secondary_unit' ||
        lower == 'sub' ||
        lower == 'alt') {
      return true;
    }
    if (lower == 'main' || lower == 'main_unit' || lower == 'primary') {
      return false;
    }
    final main = (line['main_unit'] ?? line['product_main_unit'] ?? '')
        .toString()
        .trim();
    final secondary = (line['secondary_unit'] ?? line['product_secondary_unit'] ?? '')
        .toString()
        .trim();
    if (main.isNotEmpty && selected == main) return false;
    if (secondary.isNotEmpty && selected == secondary) return true;
    return false;
  }

  double _invoiceQtyToFieldUnit(Map<String, dynamic> line, double invoiceQty) {
    if (!_lineQuantityStoredAsMain(line)) return invoiceQty;
    final factor =
        (line['unit_conversion_factor'] as num?)?.toDouble() ?? 0.0;
    if (factor <= 0) return invoiceQty;
    final source = (_lineExtra(line)['source_line_unit'] ?? '').toString().trim();
    if (source.isEmpty) return invoiceQty;
    if (_isSecondaryUnitName(line, source)) return invoiceQty / factor;
    return invoiceQty;
  }

  String? _lineSelectedUnit(Map<String, dynamic> line) {
    final extraUnit = _lineExtra(line)['unit']?.toString().trim();
    if (extraUnit != null && extraUnit.isNotEmpty) return extraUnit;
    final selected = line['selected_unit']?.toString().trim();
    if (selected != null && selected.isNotEmpty) return selected;
    final main = line['main_unit']?.toString().trim();
    return (main != null && main.isNotEmpty) ? main : null;
  }

  List<String> _lineUnitChoices(Map<String, dynamic> line) {
    final units = <String>[];
    void add(String? value) {
      final text = value?.trim();
      if (text != null && text.isNotEmpty && !units.contains(text)) {
        units.add(text);
      }
    }

    add(line['main_unit']?.toString());
    add(line['secondary_unit']?.toString());
    add(_lineSelectedUnit(line));
    return units;
  }

  void _setLineUnit(int index, String unit) {
    final line = _lines[index];
    final extra = _lineExtra(line);
    extra['unit'] = unit;
    _updateLine(index, {'selected_unit': unit, 'extra_info': extra});
  }

  InputDecoration _quantityDecoration(Map<String, dynamic> line) {
    final unit = _lineSelectedUnit(line);
    return InputDecoration(
      labelText: _isFromInvoice ? AppLocalizations.of(context).whDocQuantity : AppLocalizations.of(context).whDocQuantity2,
      helperText: _isFromInvoice ? AppLocalizations.of(context).whDocZeroNotShipped : null,
      suffixText: unit,
      border: const OutlineInputBorder(),
      isDense: true,
    );
  }

  Widget _buildQuantityField(int index) {
    final line = _lines[index];
    final quantityField = TextFormField(
      decoration: _quantityDecoration(line),
      keyboardType: const TextInputType.numberWithOptions(decimal: true),
      initialValue: line['quantity'].toString(),
      enabled: !_isPosted,
      onChanged: _isPosted
          ? null
          : (value) {
              final qty = parseFormattedNumber(value) ?? 0.0;
              _updateLine(index, {'quantity': qty});
            },
      validator: _quantityFieldValidator,
    );
    final units = _lineUnitChoices(line);
    final selected = _lineSelectedUnit(line);
    final canSwitchUnit = !_isPosted &&
        !_isFromInvoice &&
        !_lineQuantityStoredAsMain(line) &&
        units.length > 1;
    if (!canSwitchUnit) {
      return quantityField;
    }
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Expanded(flex: 2, child: quantityField),
        const SizedBox(width: 8),
        Expanded(
          child: DropdownButtonFormField<String>(
            value: units.contains(selected) ? selected : units.first,
            decoration: InputDecoration(
              labelText: AppLocalizations.of(context).whDocUnit,
              border: OutlineInputBorder(),
              isDense: true,
            ),
            items: [
              for (final unit in units)
                DropdownMenuItem(value: unit, child: Text(unit)),
            ],
            onChanged: (value) {
              if (value != null) _setLineUnit(index, value);
            },
          ),
        ),
      ],
    );
  }

  bool _isLineActive(Map<String, dynamic> line) => _lineQuantity(line) > 0;

  String? _quantityFieldValidator(String? value) {
    final qty = parseFormattedNumber(value) ?? 0.0;
    if (_isFromInvoice) {
      if (qty < 0) return AppLocalizations.of(context).whDocFmQuantityCannotBeNegative;
      return null;
    }
    return qty <= 0 ? AppLocalizations.of(context).whDocFmQuantityMustBePositive : null;
  }

  // بررسی نیاز به نمایش فیلد نام باربری
  bool get _showCarrierName =>
      _deliveryMethod != null &&
      ['freight', 'bus', 'tipax', 'courier'].contains(_deliveryMethod);

  String _movementForDocType(String? docType) {
    if (docType == 'issue' || docType == 'production_out') {
      return 'out';
    }
    return 'in';
  }

  void _syncLineMovementsForDocType() {
    if (_docType == 'adjustment' || _docType == 'transfer') return;
    final movement = _movementForDocType(_docType);
    for (var i = 0; i < _lines.length; i++) {
      _lines[i] = {..._lines[i], 'movement': movement};
    }
  }

  /// تعیین انبار پیش‌فرض بر اساس نوع حرکت
  ///
  /// این تابع انبار پیش‌فرض را از سطح سند برمی‌گرداند:
  /// - برای حرکت 'out': انبار مبدا (_warehouseIdFrom)
  /// - برای حرکت 'in': انبار مقصد (_warehouseIdTo)
  /// - در غیر این صورت: null
  int? _defaultWarehouseForMovement(String? movement) {
    if (movement == 'out') return _warehouseIdFrom;
    if (movement == 'in') return _warehouseIdTo;
    return null;
  }

  /// تعیین انبار نهایی برای یک ردیف با استفاده از منطق fallback
  ///
  /// منطق fallback:
  /// 1. اگر انبار در سطح ردیف مشخص شده باشد، از آن استفاده می‌شود
  /// 2. در غیر این صورت، از انبار پیش‌فرض سطح سند استفاده می‌شود
  ///
  /// برای حواله انتقال (transfer):
  /// - انبار مبدا: line['warehouse_id_from'] ?? _warehouseIdFrom
  /// - انبار مقصد: line['warehouse_id_to'] ?? _warehouseIdTo
  ///
  /// برای سایر انواع حواله:
  /// - انبار: line['warehouse_id'] ?? _defaultWarehouseForMovement(movement)
  ///
  /// Returns: Map شامل warehouse_id (یا warehouse_id_from و warehouse_id_to برای transfer)
  /// و isFromDocumentLevel که نشان می‌دهد انبار از سطح سند آمده یا ردیف
  Map<String, dynamic> _resolveLineWarehouse(
    Map<String, dynamic> line,
    String? movement,
  ) {
    if (_docType == 'transfer') {
      final whFrom = line['warehouse_id_from'] as int?;
      final whTo = line['warehouse_id_to'] as int?;
      return {
        'warehouse_id_from': whFrom ?? _warehouseIdFrom,
        'warehouse_id_to': whTo ?? _warehouseIdTo,
        'is_from_document_level_from': whFrom == null,
        'is_from_document_level_to': whTo == null,
      };
    }

    final lineWarehouse = line['warehouse_id'] as int?;
    final resolvedWarehouse =
        lineWarehouse ?? _defaultWarehouseForMovement(movement);
    return {
      'warehouse_id': resolvedWarehouse,
      'is_from_document_level': lineWarehouse == null,
    };
  }

  /// بررسی اعتبارسنجی انبار برای یک ردیف
  ///
  /// Returns: null اگر معتبر باشد، در غیر این صورت پیام خطا
  String? _validateLineWarehouse(Map<String, dynamic> line, int index) {
    final movement =
        (line['movement'] as String?) ?? _movementForDocType(_docType);

    if (_docType == 'transfer') {
      final resolved = _resolveLineWarehouse(line, movement);
      final whFrom = resolved['warehouse_id_from'] as int?;
      final whTo = resolved['warehouse_id_to'] as int?;

      if (whFrom == null) {
        return AppLocalizations.of(context).whDocFmLineP0SourceWarehouseIsRequired('${index + 1}');
      }
      if (whTo == null) {
        return AppLocalizations.of(context).whDocFmLineP0DestinationWarehouseIsRequired('${index + 1}');
      }
      if (whFrom == whTo) {
        return AppLocalizations.of(context).whDocFmLineP0SourceAndDestinationWarehouses('${index + 1}');
      }
      return null;
    }

    if (_docType == 'adjustment') {
      // برای adjustment، انبار باید حتماً در سطح ردیف مشخص شود
      if (line['warehouse_id'] == null) {
        return AppLocalizations.of(context).whDocFmLineP0PleaseSelectAWarehouse('${index + 1}');
      }
      return null;
    }

    // برای سایر انواع، بررسی می‌کنیم که یا در سطح سند یا ردیف انبار مشخص شده باشد
    final resolved = _resolveLineWarehouse(line, movement);
    final warehouseId = resolved['warehouse_id'] as int?;

    if (warehouseId == null) {
      return AppLocalizations.of(context).whDocFmLineP0WarehouseIsRequiredDocument('${index + 1}');
    }

    return null;
  }

  List<Map<String, dynamic>> _buildLinePayloads() {
    final sourceLines = _isFromInvoice
        ? _lines.where(_isLineActive).toList()
        : _lines;

    return sourceLines.map((line) {
      final movement =
          (line['movement'] as String?) ?? _movementForDocType(_docType);
      final extra = Map<String, dynamic>.from(line['extra_info'] ?? const {});
      if (!extra.containsKey('movement')) {
        extra['movement'] = movement;
      }

      // برای کالاهای یونیک، instance_data یا instance_ids را اضافه می‌کنیم
      final instanceData = line['instance_data'] as List<dynamic>?;
      final instanceIds = line['instance_ids'] as List<dynamic>?;

      // برای حواله‌های posted، فقط instance_data و instance_ids را ارسال می‌کنیم
      if (_isPosted) {
        final basePayload = {
          'id': line['id'], // شناسه خط برای به‌روزرسانی
          'instance_data': instanceData,
          'instance_ids': instanceIds,
        };
        // حذف فیلدهای null
        return Map<String, dynamic>.from(basePayload)
          ..removeWhere((key, value) => value == null);
      }

      // استفاده از تابع مرکزی برای تعیین انبار
      final warehouseResolved = _resolveLineWarehouse(line, movement);

      // برای transfer، از انبار سطح حواله استفاده می‌کنیم
      if (_docType == 'transfer') {
        final splitLine = line['movement'] != null &&
            (line['movement'] as String).isNotEmpty;
        final allocations = extra['allocations'] ?? line['allocations'];
        final row = <String, dynamic>{
          'product_id': line['product_id'],
          'warehouse_id_from': warehouseResolved['warehouse_id_from'],
          'warehouse_id_to': warehouseResolved['warehouse_id_to'],
          'quantity': line['quantity'],
          'instance_data': instanceData,
          'instance_ids': instanceIds,
          if (allocations is List && allocations.isNotEmpty) 'allocations': allocations,
          'extra_info': extra,
        };
        if (!splitLine) {
          row['warehouse_location_id_from'] =
              line['warehouse_location_id_from'];
          row['warehouse_location_id_to'] = line['warehouse_location_id_to'];
        } else {
          row['warehouse_location_id'] = line['warehouse_location_id'];
        }
        return row;
      }

      final allocations = extra['allocations'] ?? line['allocations'];
      return {
        'product_id': line['product_id'],
        if (_invoiceItemLineId(line) != null)
          'invoice_item_line_id': _invoiceItemLineId(line),
        'warehouse_id': warehouseResolved['warehouse_id'],
        'movement': movement,
        'quantity': line['quantity'],
        'warehouse_location_id': line['warehouse_location_id'],
        'instance_data':
            instanceData, // برای حواله ورود (receipt/production_in)
        'instance_ids': instanceIds, // برای حواله خروج (issue/production_out)
        if (allocations is List && allocations.isNotEmpty) 'allocations': allocations,
        'extra_info': extra,
      };
    }).toList();
  }

  /// انتخاب محل فیزیکی برای هر خط؛ در انتقال ترکیبی دو فیلد مبدا/مقصد، در خط جدا شدهٔ انتقال یک فیلد.
  Widget _buildLineLocationSection(BuildContext context, int index) {
    final line = _lines[index];

    if (_isPosted) {
      final loc = line['warehouse_location_id'] as int?;
      final lf = line['warehouse_location_id_from'] as int?;
      final lt = line['warehouse_location_id_to'] as int?;
      String? text;
      if (_docType == 'transfer') {
        final mov = line['movement'] as String?;
        final split = mov != null && mov.isNotEmpty;
        if (!split && (lf != null || lt != null)) {
          text = AppLocalizations.of(context).whDocFmSourceLocationP0DestinationLocationP1('${lf ?? '—'}', '${lt ?? '—'}');
        } else if (split && loc != null) {
          text = AppLocalizations.of(context).whDocFmLocationP0P1('${mov == 'out' ? AppLocalizations.of(context).whOrigin : AppLocalizations.of(context).whDestination}', '${loc}');
        }
      } else if (loc != null) {
        text = AppLocalizations.of(context).whDocFmWarehouseLocationP0('${loc}');
      }
      if (text == null) return const SizedBox.shrink();
      return Padding(
        padding: const EdgeInsets.only(top: 8),
        child: Text(
          text,
          style: Theme.of(context).textTheme.bodySmall?.copyWith(
                color: Theme.of(context).colorScheme.onSurfaceVariant,
              ),
        ),
      );
    }

    if (_docType == 'transfer') {
      final movement = line['movement'] as String?;
      final resolved = _resolveLineWarehouse(line, movement ?? 'out');
      final wf = resolved['warehouse_id_from'] as int?;
      final wt = resolved['warehouse_id_to'] as int?;
      final splitLine = movement != null && movement.isNotEmpty;

      if (!splitLine) {
        if (wf == null && wt == null) return const SizedBox.shrink();
        return Padding(
          padding: const EdgeInsets.only(top: 8),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              if (wf != null)
                WarehouseLocationDropdown(
                  businessId: widget.businessId,
                  warehouseId: wf,
                  selectedLocationId:
                      line['warehouse_location_id_from'] as int?,
                  label: AppLocalizations.of(context).whDocSourceLocation,
                  onChanged: (v) =>
                      _updateLine(index, {'warehouse_location_id_from': v}),
                ),
              if (wf != null && wt != null) const SizedBox(height: 8),
              if (wt != null)
                WarehouseLocationDropdown(
                  businessId: widget.businessId,
                  warehouseId: wt,
                  selectedLocationId: line['warehouse_location_id_to'] as int?,
                  label: AppLocalizations.of(context).whDocDestinationLocation,
                  onChanged: (v) =>
                      _updateLine(index, {'warehouse_location_id_to': v}),
                ),
            ],
          ),
        );
      }

      final widForLoc = movement == 'out' ? wf : wt;
      if (widForLoc == null) return const SizedBox.shrink();
      return Padding(
        padding: const EdgeInsets.only(top: 8),
        child: WarehouseLocationDropdown(
          businessId: widget.businessId,
          warehouseId: widForLoc,
          selectedLocationId: line['warehouse_location_id'] as int?,
          label: movement == 'out' ? AppLocalizations.of(context).whDocSourceLocation : AppLocalizations.of(context).whDocDestinationLocation,
          onChanged: (v) => _updateLine(index, {'warehouse_location_id': v}),
        ),
      );
    }

    final movement =
        (line['movement'] as String?) ?? _movementForDocType(_docType);
    final resolved = _resolveLineWarehouse(line, movement);
    final wid = resolved['warehouse_id'] as int?;
    if (wid == null) return const SizedBox.shrink();

    return Padding(
      padding: const EdgeInsets.only(top: 8),
      child: WarehouseLocationDropdown(
        businessId: widget.businessId,
        warehouseId: wid,
        selectedLocationId: line['warehouse_location_id'] as int?,
        label: AppLocalizations.of(context).whDocWarehouseLocation,
        onChanged: (v) => _updateLine(index, {'warehouse_location_id': v}),
      ),
    );
  }

  Widget _buildQuantityRow(
    String label,
    double value,
    BuildContext context, {
    bool isRemaining = false,
    String? unit,
  }) {
    final unitText = (unit ?? '').trim();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisSize: MainAxisSize.min,
      children: [
        Text(
          label,
          style: Theme.of(
            context,
          ).textTheme.bodySmall?.copyWith(color: Colors.grey[600]),
        ),
        const SizedBox(height: 2),
        Text(
          unitText.isEmpty
              ? formatWithThousands(value, decimalPlaces: 2)
              : '${formatWithThousands(value, decimalPlaces: 2)} $unitText',
          style: Theme.of(context).textTheme.bodyMedium?.copyWith(
            fontWeight: FontWeight.bold,
            color: isRemaining && value > 0
                ? Theme.of(context).colorScheme.error
                : Theme.of(context).colorScheme.onSurface,
          ),
        ),
      ],
    );
  }

  Widget _buildSourceBanner() {
    final theme = Theme.of(context);
    final invoiceLabel =
        widget.sourceInvoiceCode ?? '#${widget.sourceInvoiceId}';
    final typeLabel = widget.sourceInvoiceType ?? '';
    return Card(
      color: theme.colorScheme.primaryContainer.withOpacity(0.4),
      elevation: 0,
      child: ListTile(
        leading: Icon(Icons.receipt_long, color: theme.colorScheme.primary),
        title: Text(AppLocalizations.of(context).whDocCreateTransferForInvoiceP0('${invoiceLabel}')),
        subtitle: Text(
          typeLabel.isNotEmpty
              ? AppLocalizations.of(context).whDocInvoiceTypeP0('${typeLabel}')
              : AppLocalizations.of(context).whDocIdP0('${widget.sourceInvoiceId}'),
        ),
      ),
    );
  }

  @override
  void initState() {
    super.initState();
    _docType = widget.initialDocType;
    _documentDate = widget.initialDocumentDate ?? DateTime.now();
    _loadCalendarController();

    // اگر در حالت ویرایش هستیم، حواله را بارگذاری می‌کنیم
    if (_isEditMode) {
      _loadDocumentForEdit();
    } else if (widget.initialLines != null && widget.initialLines!.isNotEmpty) {
      // حالت ایجاد جدید با خطوط اولیه
      for (final raw in widget.initialLines!) {
        final normalized = Map<String, dynamic>.from(raw);
        normalized['extra_info'] = Map<String, dynamic>.from(
          normalized['extra_info'] ?? const {},
        );
        normalized['movement'] ??= _movementForDocType(_docType);
        _lines.add(normalized);
      }
      // بارگذاری اطلاعات کامل کالاها برای نمایش در کامبوباکس
      _loadInitialLinesProductInfo();
      // تکمیل خودکار انبار از فاکتور (فقط برای حواله‌های از فاکتور)
      if (_isFromInvoice) {
        _autoFillWarehouseFromInvoice(); // async - در پس‌زمینه اجرا می‌شود
      }
    }
    // بارگذاری اطلاعات مقادیر خطوط فاکتور
    if (_isFromInvoice && widget.sourceInvoiceId != null) {
      _loadLineQuantities();
    }
  }

  @override
  void dispose() {
    _descriptionCtrl.dispose();
    super.dispose();
  }

  Map<String, dynamic> _productUnitFields(
    Map<String, dynamic> line,
    Map<String, dynamic> product,
  ) {
    final extra = _lineExtra(line);
    if (!_lineQuantityStoredAsMain(line)) {
      extra['unit'] ??= product['main_unit'];
    }
    return {
      'main_unit': product['main_unit'],
      'secondary_unit': product['secondary_unit'],
      'unit_conversion_factor': product['unit_conversion_factor'],
      'selected_unit': extra['unit'] ?? product['main_unit'],
      'extra_info': extra,
    };
  }

  /// بارگذاری اطلاعات کامل کالاها برای خطوط اولیه
  Future<void> _loadInitialLinesProductInfo() async {
    for (var i = 0; i < _lines.length; i++) {
      final line = _lines[i];
      final productId = line['product_id'] as int?;
      if (productId != null) {
        try {
          await _loadProductInfo(productId);
          if (_productCache.containsKey(productId)) {
            final product = _productCache[productId]!;
            _updateLine(i, {
              'product_name': line['product_name'] ?? product['name'],
              'product_code': line['product_code'] ?? product['code'],
              ..._productUnitFields(line, product),
            });
          }
        } catch (e) {
          debugPrint('Error loading product info for line $i: $e');
        }
      }
    }
    if (mounted) {
      setState(() {});
    }
  }

  Future<void> _autoFillWarehouseFromInvoice() async {
    // اگر انبار از قبل انتخاب شده، نیازی به تکمیل خودکار نیست
    if (_docType == 'transfer') {
      if (_warehouseIdFrom != null && _warehouseIdTo != null) return;
    } else if (_docType == 'issue' || _docType == 'production_out') {
      if (_warehouseIdFrom != null) return;
    } else if (_docType == 'receipt' || _docType == 'production_in') {
      if (_warehouseIdTo != null) return;
    }

    // اولویت 1: خواندن انبار از سطح سند فاکتور (extra_info.warehouse_id)
    int? invoiceDocumentWarehouseId;
    if (widget.sourceInvoiceId != null) {
      try {
        final invoiceData = await _invoiceService.getInvoice(
          businessId: widget.businessId,
          invoiceId: widget.sourceInvoiceId!,
        );
        final invoiceItem = invoiceData['item'] as Map<String, dynamic>?;
        if (invoiceItem != null) {
          final extraInfo = invoiceItem['extra_info'] as Map<String, dynamic>?;
          if (extraInfo != null) {
            final whId = extraInfo['warehouse_id'];
            if (whId != null) {
              invoiceDocumentWarehouseId = (whId is num)
                  ? whId.toInt()
                  : int.tryParse(whId.toString());
            }
          }
        }
      } catch (e) {
        debugPrint('Error loading invoice warehouse: $e');
      }
    }

    // اولویت 2: استخراج انبار از خطوط فاکتور
    int? foundWarehouseId;
    if (invoiceDocumentWarehouseId != null) {
      foundWarehouseId = invoiceDocumentWarehouseId;
    } else {
      for (final line in _lines) {
        final warehouseId = line['warehouse_id'] as int?;
        if (warehouseId != null) {
          foundWarehouseId = warehouseId;
          break; // اولین انبار غیر null را می‌گیریم
        }
      }
    }

    if (foundWarehouseId == null) return;

    // تنظیم انبار بر اساس نوع حواله
    if (mounted) {
      setState(() {
        if (_docType == 'transfer') {
          // برای انتقال، از انبار خط به عنوان مبدا استفاده می‌کنیم
          // مقصد باید توسط کاربر انتخاب شود
          if (_warehouseIdFrom == null) {
            _warehouseIdFrom = foundWarehouseId;
          }
        } else if (_docType == 'issue' || _docType == 'production_out') {
          // برای خروج: از انبار خط استفاده می‌کنیم
          _warehouseIdFrom = foundWarehouseId;
        } else if (_docType == 'receipt' || _docType == 'production_in') {
          // برای ورود: از انبار خط استفاده می‌کنیم
          _warehouseIdTo = foundWarehouseId;
        }
      });
    }
  }

  Future<void> _loadLineQuantities() async {
    if (widget.sourceInvoiceId == null) return;
    setState(() => _loadingQuantities = true);
    try {
      final data = await _svc.getInvoiceLineQuantities(
        businessId: widget.businessId,
        invoiceId: widget.sourceInvoiceId!,
      );
      if (mounted) {
        setState(() {
          _lineQuantitiesIndex = InvoiceLineQuantitiesIndex.fromApiResponse(data);
          _loadingQuantities = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() => _loadingQuantities = false);
      }
      debugPrint('Error loading line quantities: $e');
    }
  }

  Future<void> _loadCalendarController() async {
    if (widget.calendarController != null) {
      _calendarController = widget.calendarController;
    } else {
      _calendarController = await CalendarController.load();
    }
    if (mounted) {
      setState(() {});
    }
  }

  /// بارگذاری داده‌های حواله موجود برای ویرایش
  Future<void> _loadDocumentForEdit() async {
    if (widget.documentId == null) return;

    setState(() => _loadingDocument = true);

    try {
      final doc = await _svc.getDoc(
        businessId: widget.businessId,
        docId: widget.documentId!,
      );
      final item = doc['item'] ?? doc;

      // بررسی وضعیت حواله - draft و posted قابل ویرایش هستند
      final status = item['status'] as String?;
      _documentStatus = status;
      if (status != 'draft' && status != 'posted') {
        if (mounted) {
          SnackBarHelper.show(
            context,
            message: AppLocalizations.of(context).whDocOnlyDraftAndPostedTransfersCan,
          );
          Navigator.of(context).pop();
        }
        return;
      }

      // برای حواله‌های posted، فقط اطلاعات کالاهای یونیک قابل ویرایش است
      if (status == 'posted') {
        if (mounted) {
          SnackBarHelper.show(
            context,
            message:
                AppLocalizations.of(context).whDocForPostedTransfersOnlyUniqueItem,
          );
        }
      }

      // پر کردن فیلدهای فرم
      _docType = item['doc_type'] as String?;
      final docDateStr = item['document_date'] as String?;
      if (docDateStr != null) {
        _documentDate = DateTime.tryParse(docDateStr);
      }
      _warehouseIdFrom = item['warehouse_id_from'] as int?;
      _warehouseIdTo = item['warehouse_id_to'] as int?;

      // فیلدهای ارسال از extra_info
      final extraInfo = item['extra_info'] as Map<String, dynamic>? ?? {};
      _description =
          item['description'] as String? ?? extraInfo['description'] as String?;
      _deliveryMethod =
          item['delivery_method'] as String? ??
          extraInfo['delivery_method'] as String?;
      _carrierName =
          item['carrier_name'] as String? ??
          extraInfo['carrier_name'] as String?;
      _recipientName =
          item['recipient_name'] as String? ??
          extraInfo['recipient_name'] as String?;
      _recipientPhone =
          item['recipient_phone'] as String? ??
          extraInfo['recipient_phone'] as String?;
      _trackingNumber =
          item['tracking_number'] as String? ??
          extraInfo['tracking_number'] as String?;

      // بارگذاری خطوط
      final lines = (item['lines'] as List<dynamic>?) ?? [];
      _lines.clear();
      for (final line in lines) {
        final lineMap = Map<String, dynamic>.from(line as Map);
        // اطمینان از وجود فیلدهای ضروری
        lineMap['extra_info'] = Map<String, dynamic>.from(
          lineMap['extra_info'] ?? const {},
        );
        lineMap['invoice_item_line_id'] ??=
            lineMap['extra_info']['invoice_item_line_id'];
        lineMap['main_unit'] ??= lineMap['product_main_unit'];
        lineMap['secondary_unit'] ??= lineMap['product_secondary_unit'];
        if (lineMap['movement'] == null) {
          lineMap['movement'] = _movementForDocType(_docType);
        }

        // اگر instance_data از API برگردانده شده، آن را حفظ کن
        // اگر instance_ids وجود دارد اما instance_data نیست، instance_data را از instance_ids بساز
        if (lineMap['instance_data'] == null &&
            lineMap['instance_ids'] != null) {
          // instance_data از API باید برگردانده شود، اما اگر نیست،
          // می‌توانیم از instance_ids استفاده کنیم (این حالت نباید رخ دهد چون بک‌اند instance_data را برمی‌گرداند)
          // اما برای اطمینان، instance_ids را حفظ می‌کنیم
        }

        _lines.add(lineMap);
      }

      // بارگذاری اطلاعات کامل محصولات برای نمایش در کامبوباکس
      await _loadProductsForLines();

      if (mounted) {
        setState(() {
          _descriptionCtrl.text = _description ?? '';
          _loadingDocument = false;
        });
      }
    } catch (e) {
      debugPrint('Error loading document for edit: $e');
      if (mounted) {
        setState(() => _loadingDocument = false);
        SnackBarHelper.showError(
          context,
          message: AppLocalizations.of(context).whDocErrorLoadingTransferP0('${ErrorExtractor.forContext(e, context)}'),
        );
        Navigator.of(context).pop();
      }
    }
  }

  /// بارگذاری اطلاعات کامل محصولات برای خطوط
  Future<void> _loadProductsForLines() async {
    for (var i = 0; i < _lines.length; i++) {
      final line = _lines[i];
      final productId = line['product_id'] as int?;
      if (productId != null) {
        try {
          await _loadProductInfo(productId);
          if (_productCache.containsKey(productId)) {
            final product = _productCache[productId]!;
            _updateLine(i, {
              'product_name': product['name'],
              'product_code': product['code'],
              ..._productUnitFields(line, product),
            });
          }
        } catch (e) {
          debugPrint('Error loading product info for line $i: $e');
        }
      }
    }
    if (mounted) {
      setState(() {});
    }
  }

  List<Widget> _buildWarehouseFields({required bool isMobile}) {
    if (_docType == 'transfer') {
      if (isMobile) {
        return [
          WarehouseComboboxWidget(
            businessId: widget.businessId,
            selectedWarehouseId: _warehouseIdFrom,
            onChanged: _isPosted
                ? (_) {}
                : (id) => setState(() => _warehouseIdFrom = id),
            label: AppLocalizations.of(context).whDocSourceWarehouse,
            selectDefaultWhenUnset: true,
          ),
          const SizedBox(height: 12),
          WarehouseComboboxWidget(
            businessId: widget.businessId,
            selectedWarehouseId: _warehouseIdTo,
            onChanged: _isPosted
                ? (_) {}
                : (id) => setState(() => _warehouseIdTo = id),
            label: AppLocalizations.of(context).whDocDestinationWarehouse,
            selectDefaultWhenUnset: false,
          ),
        ];
      }
      return [
        Row(
          children: [
            Expanded(
              child: WarehouseComboboxWidget(
                businessId: widget.businessId,
                selectedWarehouseId: _warehouseIdFrom,
                onChanged: _isPosted
                    ? (_) {}
                    : (id) => setState(() => _warehouseIdFrom = id),
                label: AppLocalizations.of(context).whDocSourceWarehouse,
                selectDefaultWhenUnset: true,
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: WarehouseComboboxWidget(
                businessId: widget.businessId,
                selectedWarehouseId: _warehouseIdTo,
                onChanged: _isPosted
                    ? (_) {}
                    : (id) => setState(() => _warehouseIdTo = id),
                label: AppLocalizations.of(context).whDocDestinationWarehouse,
                selectDefaultWhenUnset: false,
              ),
            ),
          ],
        ),
      ];
    } else if (_docType == 'issue' || _docType == 'production_out') {
      return [
        WarehouseComboboxWidget(
          businessId: widget.businessId,
          selectedWarehouseId: _warehouseIdFrom,
          onChanged: _isPosted
              ? (_) {}
              : (id) => setState(() => _warehouseIdFrom = id),
          label: AppLocalizations.of(context).whDocWarehouse,
          selectDefaultWhenUnset: true,
        ),
      ];
    } else if (_docType == 'receipt' || _docType == 'production_in') {
      return [
        WarehouseComboboxWidget(
          businessId: widget.businessId,
          selectedWarehouseId: _warehouseIdTo,
          onChanged: _isPosted
              ? (_) {}
              : (id) => setState(() => _warehouseIdTo = id),
          label: AppLocalizations.of(context).whDocWarehouse,
          selectDefaultWhenUnset: true,
        ),
      ];
    }
    return [];
  }

  /// فیلدهای ارسال؛ در تب موبایل [forceStacked] true تا همیشه عمودی باشد.
  Widget _buildShippingFormFields({bool forceStacked = false}) {
    Widget deliveryBlock(BuildContext ctx, double maxW) {
      final narrow = forceStacked || maxW < 600;
      if (narrow) {
        return Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            DropdownButtonFormField<String>(
              value: _deliveryMethod,
              decoration: InputDecoration(
                labelText: AppLocalizations.of(context).whDocShippingMethod,
                border: OutlineInputBorder(),
                isDense: true,
                contentPadding: EdgeInsets.symmetric(
                  horizontal: 12,
                  vertical: 12,
                ),
              ),
              items: [
                DropdownMenuItem(
                  value: 'warehouse_door',
                  child: Text(AppLocalizations.of(context).whDocWarehousePickup),
                ),
                DropdownMenuItem(
                  value: 'post_regular',
                  child: Text(AppLocalizations.of(context).whDocRegularPost),
                ),
                DropdownMenuItem(
                  value: 'post_express',
                  child: Text(AppLocalizations.of(context).whDocExpressPost),
                ),
                DropdownMenuItem(value: 'freight', child: Text(AppLocalizations.of(context).whDocFreight)),
                DropdownMenuItem(value: 'bus', child: Text(AppLocalizations.of(context).whDocBus)),
                DropdownMenuItem(value: 'tipax', child: Text(AppLocalizations.of(context).whDocTipax)),
                DropdownMenuItem(value: 'courier', child: Text(AppLocalizations.of(context).whDocCourier)),
              ],
              onChanged: (value) => setState(() => _deliveryMethod = value),
            ),
            if (_showCarrierName) ...[
              const SizedBox(height: 12),
              TextFormField(
                initialValue: _carrierName,
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).whDocFreightCompanyName,
                  border: OutlineInputBorder(),
                  hintText: AppLocalizations.of(context).whDocExampleTehranFreight,
                  isDense: true,
                  contentPadding: EdgeInsets.symmetric(
                    horizontal: 12,
                    vertical: 12,
                  ),
                ),
                onChanged: (value) =>
                    setState(() => _carrierName = value.isEmpty ? null : value),
              ),
            ],
          ],
        );
      }
      return Row(
        children: [
          Expanded(
            flex: 2,
            child: DropdownButtonFormField<String>(
              value: _deliveryMethod,
              decoration: InputDecoration(
                labelText: AppLocalizations.of(context).whDocShippingMethod,
                border: OutlineInputBorder(),
                isDense: true,
                contentPadding: EdgeInsets.symmetric(
                  horizontal: 12,
                  vertical: 12,
                ),
              ),
              items: [
                DropdownMenuItem(
                  value: 'warehouse_door',
                  child: Text(AppLocalizations.of(context).whDocWarehousePickup),
                ),
                DropdownMenuItem(
                  value: 'post_regular',
                  child: Text(AppLocalizations.of(context).whDocRegularPost),
                ),
                DropdownMenuItem(
                  value: 'post_express',
                  child: Text(AppLocalizations.of(context).whDocExpressPost),
                ),
                DropdownMenuItem(value: 'freight', child: Text(AppLocalizations.of(context).whDocFreight)),
                DropdownMenuItem(value: 'bus', child: Text(AppLocalizations.of(context).whDocBus)),
                DropdownMenuItem(value: 'tipax', child: Text(AppLocalizations.of(context).whDocTipax)),
                DropdownMenuItem(value: 'courier', child: Text(AppLocalizations.of(context).whDocCourier)),
              ],
              onChanged: (value) => setState(() => _deliveryMethod = value),
            ),
          ),
          if (_showCarrierName) ...[
            const SizedBox(width: 12),
            Expanded(
              flex: 2,
              child: TextFormField(
                initialValue: _carrierName,
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).whDocFreightCompanyName,
                  border: OutlineInputBorder(),
                  hintText: AppLocalizations.of(context).whDocExampleTehranFreight,
                  isDense: true,
                  contentPadding: EdgeInsets.symmetric(
                    horizontal: 12,
                    vertical: 12,
                  ),
                ),
                onChanged: (value) =>
                    setState(() => _carrierName = value.isEmpty ? null : value),
              ),
            ),
          ],
        ],
      );
    }

    Widget recipientBlock(double maxW) {
      final narrow = forceStacked || maxW < 600;
      if (narrow) {
        return Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            TextFormField(
              initialValue: _recipientName,
              decoration: InputDecoration(
                labelText: AppLocalizations.of(context).whDocRecipient,
                border: OutlineInputBorder(),
                isDense: true,
                contentPadding: EdgeInsets.symmetric(
                  horizontal: 12,
                  vertical: 12,
                ),
              ),
              onChanged: (value) =>
                  setState(() => _recipientName = value.isEmpty ? null : value),
            ),
            const SizedBox(height: 12),
            TextFormField(
              initialValue: _recipientPhone,
              decoration: InputDecoration(
                labelText: AppLocalizations.of(context).whDocPhone,
                border: OutlineInputBorder(),
                hintText: '09123456789',
                isDense: true,
                contentPadding: EdgeInsets.symmetric(
                  horizontal: 12,
                  vertical: 12,
                ),
              ),
              keyboardType: TextInputType.phone,
              onChanged: (value) => setState(
                () => _recipientPhone = value.isEmpty ? null : value,
              ),
            ),
          ],
        );
      }
      return Row(
        children: [
          Expanded(
            child: TextFormField(
              initialValue: _recipientName,
              decoration: InputDecoration(
                labelText: AppLocalizations.of(context).whDocRecipient,
                border: OutlineInputBorder(),
                isDense: true,
                contentPadding: EdgeInsets.symmetric(
                  horizontal: 12,
                  vertical: 12,
                ),
              ),
              onChanged: (value) =>
                  setState(() => _recipientName = value.isEmpty ? null : value),
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: TextFormField(
              initialValue: _recipientPhone,
              decoration: InputDecoration(
                labelText: AppLocalizations.of(context).whDocPhone,
                border: OutlineInputBorder(),
                hintText: '09123456789',
                isDense: true,
                contentPadding: EdgeInsets.symmetric(
                  horizontal: 12,
                  vertical: 12,
                ),
              ),
              keyboardType: TextInputType.phone,
              onChanged: (value) => setState(
                () => _recipientPhone = value.isEmpty ? null : value,
              ),
            ),
          ),
        ],
      );
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        FrequentDescriptionTextField(
          businessId: widget.businessId,
          scope: FrequentDescriptionScope.warehouse,
          controller: _descriptionCtrl,
          decoration: InputDecoration(
            labelText: AppLocalizations.of(context).whDocNotes,
            border: OutlineInputBorder(),
            hintText: AppLocalizations.of(context).whDocOptionalNotes,
            isDense: true,
            contentPadding: EdgeInsets.symmetric(horizontal: 12, vertical: 12),
          ),
          maxLines: 2,
          onChanged: (value) =>
              setState(() => _description = value.isEmpty ? null : value),
        ),
        const SizedBox(height: 12),
        if (forceStacked) ...[
          deliveryBlock(context, 0),
          const SizedBox(height: 12),
          recipientBlock(0),
        ] else
          LayoutBuilder(
            builder: (context, constraints) {
              return Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  deliveryBlock(context, constraints.maxWidth),
                  const SizedBox(height: 12),
                  recipientBlock(constraints.maxWidth),
                ],
              );
            },
          ),
        const SizedBox(height: 12),
        TextFormField(
          initialValue: _trackingNumber,
          decoration: InputDecoration(
            labelText: AppLocalizations.of(context).whDocTrackingBillOfLadingNumber,
            border: OutlineInputBorder(),
            hintText: AppLocalizations.of(context).whDocShippingTrackingNumber,
            isDense: true,
            contentPadding: EdgeInsets.symmetric(horizontal: 12, vertical: 12),
          ),
          onChanged: (value) =>
              setState(() => _trackingNumber = value.isEmpty ? null : value),
        ),
      ],
    );
  }

  Widget _buildShippingInfoSection() {
    return ExpansionTile(
      initiallyExpanded: false,
      tilePadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
      childrenPadding: const EdgeInsets.fromLTRB(12, 0, 12, 12),
      leading: Icon(
        Icons.local_shipping,
        size: 20,
        color: Theme.of(context).colorScheme.primary,
      ),
      title: Text(
        AppLocalizations.of(context).whDocShippingInfoOptional,
        style: Theme.of(
          context,
        ).textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w600),
      ),
      children: [_buildShippingFormFields(forceStacked: false)],
    );
  }

  Widget _buildDocumentInfoCard() {
    return Card(
      elevation: 1,
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: LayoutBuilder(
          builder: (context, constraints) {
            final isMobile = constraints.maxWidth < 600;
            if (isMobile) {
              return Column(
                children: [
                  DropdownButtonFormField<String>(
                    value: _docType,
                    decoration: InputDecoration(
                      labelText: AppLocalizations.of(context).whDocTransferType,
                      border: OutlineInputBorder(),
                      isDense: true,
                      contentPadding: EdgeInsets.symmetric(
                        horizontal: 12,
                        vertical: 12,
                      ),
                    ),
                    items: [
                      DropdownMenuItem(
                        value: 'receipt',
                        child: Text(AppLocalizations.of(context).whDocInboundTransfer),
                      ),
                      DropdownMenuItem(
                        value: 'issue',
                        child: Text(AppLocalizations.of(context).whDocOutboundTransfer),
                      ),
                      DropdownMenuItem(
                        value: 'transfer',
                        child: Text(AppLocalizations.of(context).whDocWarehouseTransfer),
                      ),
                      DropdownMenuItem(
                        value: 'adjustment',
                        child: Text(AppLocalizations.of(context).whDocInventoryAdjustment),
                      ),
                      DropdownMenuItem(
                        value: 'production_in',
                        child: Text(AppLocalizations.of(context).whDocProductionInbound),
                      ),
                      DropdownMenuItem(
                        value: 'production_out',
                        child: Text(AppLocalizations.of(context).whDocProductionOutbound),
                      ),
                    ],
                    onChanged: (_isDocTypeLocked || _isPosted)
                        ? null
                        : (value) {
                            setState(() {
                              _docType = value;
                              _syncLineMovementsForDocType();
                            });
                          },
                    validator: (value) =>
                        value == null ? AppLocalizations.of(context).whDocPleaseSelectATransferType : null,
                  ),
                  const SizedBox(height: 12),
                  if (_calendarController != null)
                    DateInputField(
                      value: _documentDate,
                      calendarController: _calendarController!,
                      onChanged: _isPosted
                          ? null
                          : (date) => setState(() => _documentDate = date),
                      labelText: AppLocalizations.of(context).whDocDate,
                      firstDate: DateTime(2000),
                      lastDate: DateTime(2100),
                      enabled: !_isPosted,
                    )
                  else
                    const Center(child: CircularProgressIndicator()),
                  const SizedBox(height: 12),
                  ..._buildWarehouseFields(isMobile: true),
                ],
              );
            }
            return Column(
              children: [
                Row(
                  children: [
                    Expanded(
                      flex: 2,
                      child: DropdownButtonFormField<String>(
                        value: _docType,
                        decoration: InputDecoration(
                          labelText: AppLocalizations.of(context).whDocTransferType,
                          border: OutlineInputBorder(),
                          isDense: true,
                          contentPadding: EdgeInsets.symmetric(
                            horizontal: 12,
                            vertical: 12,
                          ),
                        ),
                        items: [
                          DropdownMenuItem(
                            value: 'receipt',
                            child: Text(AppLocalizations.of(context).whDocInboundTransfer),
                          ),
                          DropdownMenuItem(
                            value: 'issue',
                            child: Text(AppLocalizations.of(context).whDocOutboundTransfer),
                          ),
                          DropdownMenuItem(
                            value: 'transfer',
                            child: Text(AppLocalizations.of(context).whDocWarehouseTransfer),
                          ),
                          DropdownMenuItem(
                            value: 'adjustment',
                            child: Text(AppLocalizations.of(context).whDocInventoryAdjustment),
                          ),
                          DropdownMenuItem(
                            value: 'production_in',
                            child: Text(AppLocalizations.of(context).whDocProductionInbound),
                          ),
                          DropdownMenuItem(
                            value: 'production_out',
                            child: Text(AppLocalizations.of(context).whDocProductionOutbound),
                          ),
                        ],
                        onChanged: (_isDocTypeLocked || _isPosted)
                            ? null
                            : (value) {
                                setState(() {
                                  _docType = value;
                                  _syncLineMovementsForDocType();
                                });
                              },
                        validator: (value) => value == null
                            ? AppLocalizations.of(context).whDocPleaseSelectATransferType
                            : null,
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      flex: 2,
                      child: _calendarController != null
                          ? DateInputField(
                              value: _documentDate,
                              calendarController: _calendarController!,
                              onChanged: (date) =>
                                  setState(() => _documentDate = date),
                              labelText: AppLocalizations.of(context).whDocDate,
                              firstDate: DateTime(2000),
                              lastDate: DateTime(2100),
                            )
                          : const Center(child: CircularProgressIndicator()),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                ..._buildWarehouseFields(isMobile: false),
              ],
            );
          },
        ),
      ),
    );
  }

  Widget _buildLinesToolbar({required bool mobileLayout}) {
    if (mobileLayout) {
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(AppLocalizations.of(context).whDocTransferLines, style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              if (_isFromInvoice)
                TextButton.icon(
                  onPressed: _loadingQuantities ? null : _autoCompleteAllLines,
                  icon: _loadingQuantities
                      ? const SizedBox(
                          width: 16,
                          height: 16,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : const Icon(Icons.auto_fix_high, size: 18),
                  label: Text(AppLocalizations.of(context).whDocAutoCompleteAll),
                ),
              TextButton.icon(
                onPressed: _addLine,
                icon: const Icon(Icons.add, size: 20),
                label: Text(AppLocalizations.of(context).whDocAddLine),
              ),
            ],
          ),
        ],
      );
    }
    return Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      children: [
        Text(AppLocalizations.of(context).whDocTransferLines, style: Theme.of(context).textTheme.titleMedium),
        Row(
          children: [
            if (_isFromInvoice)
              TextButton.icon(
                onPressed: _loadingQuantities ? null : _autoCompleteAllLines,
                icon: _loadingQuantities
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.auto_fix_high, size: 18),
                label: Text(AppLocalizations.of(context).whDocAutoCompleteAll),
                style: TextButton.styleFrom(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 12,
                    vertical: 8,
                  ),
                ),
              ),
            if (_isFromInvoice) const SizedBox(width: 8),
            IconButton(
              icon: const Icon(Icons.add),
              onPressed: _addLine,
              tooltip: AppLocalizations.of(context).whDocAddLine,
            ),
          ],
        ),
      ],
    );
  }

  Widget _buildLineProductAndActions(
    int index, {
    required bool compactActions,
  }) {
    final line = _lines[index];
    final productWidget = ProductComboboxWidget(
      key: ValueKey('product_line_$index'),
      businessId: widget.businessId,
      selectedProduct: () {
        final productId = line['product_id'];
        final productName = line['product_name'];
        final productCode = line['product_code'];
        final selectedProduct = productId != null
            ? {'id': productId, 'name': productName, 'code': productCode}
            : null;
        return selectedProduct;
      }(),
      onChanged: _isPosted
          ? (_) {}
          : (product) {
              final productId = product?['id'];
              final productName = product?['name'];
              final productCode = product?['code'];
              _updateLine(index, {
                'product_id': productId,
                'product_name': productName,
                'product_code': productCode,
                'main_unit': product?['main_unit'],
                'secondary_unit': product?['secondary_unit'],
                'unit_conversion_factor': product?['unit_conversion_factor'],
                'selected_unit': product?['main_unit'],
                'instance_data': null,
                'extra_info': {
                  ..._lineExtra(line),
                  if (product?['main_unit'] != null) 'unit': product?['main_unit'],
                },
              });
              if (productId != null) {
                _loadProductInfo(productId).then((_) {
                  if (_productCache.containsKey(productId)) {
                    final cachedProduct = _productCache[productId]!;
                    final extra = _lineExtra(_lines[index]);
                    extra['unit'] ??= cachedProduct['main_unit'];
                    _updateLine(index, {
                      'product_name': cachedProduct['name'],
                      'product_code': cachedProduct['code'],
                      'main_unit': cachedProduct['main_unit'],
                      'secondary_unit': cachedProduct['secondary_unit'],
                      'unit_conversion_factor':
                          cachedProduct['unit_conversion_factor'],
                      'selected_unit': extra['unit'] ?? cachedProduct['main_unit'],
                      'extra_info': extra,
                    });
                  }
                  if (mounted) setState(() {});
                });
              }
            },
    );

    void onMenu(String? value) {
      if (value == 'unique_in') {
        _registerUniqueProductInstances(index);
      } else if (value == 'unique_out') {
        _selectUniqueProductInstances(index);
      } else if (value == 'variant_alloc') {
        _selectVariantAllocations(index);
      } else if (value == 'lot_alloc') {
        _selectLotAllocations(index);
      } else if (value == 'auto_line') {
        _autoCompleteLine(index);
      } else if (value == 'delete') {
        _removeLine(index);
      }
    }

    final iconRow = <Widget>[
      if ((_docType == 'receipt' || _docType == 'production_in') &&
          line['product_id'] != null &&
          _isProductUnique(line['product_id'] as int)) ...[
        IconButton(
          icon: Icon(Icons.qr_code_scanner, size: 20),
          onPressed: () => _registerUniqueProductInstances(index),
          tooltip: AppLocalizations.of(context).whDocRecordUniqueItemDetails,
          color: Theme.of(context).colorScheme.primary,
        ),
        IconButton(
          icon: const Icon(Icons.undo, size: 20),
          onPressed: () => _selectUniqueProductInstances(index),
          tooltip: AppLocalizations.of(context).whDocReturnSoldUnits,
          color: Theme.of(context).colorScheme.primary,
        ),
      ],
      if ((_docType == 'issue' ||
              _docType == 'production_out' ||
              _docType == 'transfer') &&
          line['product_id'] != null &&
          _isProductUnique(line['product_id'] as int))
        IconButton(
          icon: Icon(Icons.checklist, size: 20),
          onPressed: () => _selectUniqueProductInstances(index),
          tooltip: _docType == 'transfer'
              ? AppLocalizations.of(context).whDocSelectUniqueItemsFromTheSource
              : AppLocalizations.of(context).whDocSelectUniqueItems,
          color: Theme.of(context).colorScheme.primary,
        ),
      if (line['product_id'] != null && _isProductInventoryVariant(line['product_id'] as int))
        IconButton(
          icon: const Icon(Icons.tune, size: 20),
          onPressed: () => _selectVariantAllocations(index),
          tooltip: AppLocalizations.of(context).productVariantSelectCombination,
          color: Theme.of(context).colorScheme.primary,
        ),
      if (line['product_id'] != null && _isProductExpiryTracked(line['product_id'] as int))
        IconButton(
          icon: const Icon(Icons.event, size: 20),
          onPressed: () => _selectLotAllocations(index),
          tooltip: AppLocalizations.of(context).lotAndDates,
          color: Theme.of(context).colorScheme.primary,
        ),
      if (_isFromInvoice && line['product_id'] != null)
        IconButton(
          icon: const Icon(Icons.auto_fix_high, size: 20),
          onPressed: () => _autoCompleteLine(index),
          tooltip: AppLocalizations.of(context).whDocAutoCompleteThisLine,
          color: Theme.of(context).colorScheme.primary,
        ),
      if (!_isPosted)
        IconButton(
          icon: const Icon(Icons.delete_outline),
          onPressed: () => _removeLine(index),
          color: SemanticColorResolver.negative(context),
        ),
    ];

    if (!compactActions) {
      return Row(
        children: [
          Expanded(child: productWidget),
          ...iconRow,
        ],
      );
    }

    final entries = <PopupMenuEntry<String>>[];
    if ((_docType == 'receipt' || _docType == 'production_in') &&
        line['product_id'] != null &&
        _isProductUnique(line['product_id'] as int)) {
      entries.add(
        PopupMenuItem(
          value: 'unique_in',
          child: ListTile(
            contentPadding: EdgeInsets.zero,
            leading: Icon(Icons.qr_code_scanner),
            title: Text(AppLocalizations.of(context).whDocRecordUniqueItems),
          ),
        ),
      );
    }
    if ((_docType == 'issue' ||
            _docType == 'production_out' ||
            _docType == 'transfer') &&
        line['product_id'] != null &&
        _isProductUnique(line['product_id'] as int)) {
      entries.add(
        PopupMenuItem(
          value: 'unique_out',
          child: ListTile(
            contentPadding: EdgeInsets.zero,
            leading: const Icon(Icons.checklist),
            title: Text(
              _docType == 'transfer'
                  ? AppLocalizations.of(context).whDocSelectUniqueItemsFromSource
                  : AppLocalizations.of(context).whDocSelectUniqueItems,
            ),
          ),
        ),
      );
    }
    if (line['product_id'] != null && _isProductInventoryVariant(line['product_id'] as int)) {
      entries.add(
        PopupMenuItem(
          value: 'variant_alloc',
          child: ListTile(
            contentPadding: EdgeInsets.zero,
            leading: const Icon(Icons.tune),
            title: Text(AppLocalizations.of(context).productVariantSelectCombination),
          ),
        ),
      );
    }
    if (line['product_id'] != null && _isProductExpiryTracked(line['product_id'] as int)) {
      entries.add(
        PopupMenuItem(
          value: 'lot_alloc',
          child: ListTile(
            contentPadding: EdgeInsets.zero,
            leading: const Icon(Icons.event),
            title: Text(AppLocalizations.of(context).lotAndDates),
          ),
        ),
      );
    }
    if (_isFromInvoice && line['product_id'] != null) {
      entries.add(
        PopupMenuItem(
          value: 'auto_line',
          child: ListTile(
            contentPadding: EdgeInsets.zero,
            leading: Icon(Icons.auto_fix_high),
            title: Text(AppLocalizations.of(context).whDocAutoCompleteThisLine),
          ),
        ),
      );
    }
    if (!_isPosted) {
      entries.add(
        PopupMenuItem(
          value: 'delete',
          child: ListTile(
            contentPadding: EdgeInsets.zero,
            leading: Icon(Icons.delete_outline, color: SemanticColorResolver.negative(context)),
            title: Text(AppLocalizations.of(context).whDocDeleteLine),
          ),
        ),
      );
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        productWidget,
        if (entries.isNotEmpty) ...[
          const SizedBox(height: 8),
          Align(
            alignment: AlignmentDirectional.centerStart,
            child: PopupMenuButton<String>(
              onSelected: onMenu,
              itemBuilder: (context) => entries,
              child: Padding(
                padding: const EdgeInsets.symmetric(vertical: 4),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(
                      Icons.more_horiz,
                      color: Theme.of(context).colorScheme.primary,
                    ),
                    const SizedBox(width: 4),
                    Text(
                      AppLocalizations.of(context).whDocLineActions,
                      style: TextStyle(
                        color: Theme.of(context).colorScheme.primary,
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ],
      ],
    );
  }

  void _addLine() {
    setState(() {
      if (_docType == 'transfer') {
        _lines.add({
          'product_id': null,
          'movement': null,
          'warehouse_id_from': null,
          'warehouse_id_to': null,
          'warehouse_location_id_from': null,
          'warehouse_location_id_to': null,
          'quantity': 0.0,
          'extra_info': <String, dynamic>{},
        });
      } else {
        _lines.add({
          'product_id': null,
          'warehouse_id': null,
          'movement': _movementForDocType(_docType),
          'warehouse_location_id': null,
          'quantity': 0.0,
          'extra_info': <String, dynamic>{},
        });
      }
    });
  }

  void _removeLine(int index) {
    setState(() {
      _lines.removeAt(index);
    });
  }

  void _updateLine(int index, Map<String, dynamic> updates) {
    setState(() {
      _lines[index] = {..._lines[index], ...updates};
    });
  }

  Future<void> _loadProductInfo(int productId) async {
    if (_productCache.containsKey(productId)) return;

    try {
      final product = await _productService.getProduct(
        businessId: widget.businessId,
        productId: productId,
      );
      _productCache[productId] = product;

      // بارگذاری ویژگی‌های کالا
      if (product['attribute_ids'] != null) {
        final attrIds = (product['attribute_ids'] as List<dynamic>?) ?? [];
        if (attrIds.isNotEmpty) {
          try {
            final productAttrs = await _attributeService.getByIds(
              businessId: widget.businessId,
              ids: attrIds,
            );
            _productAttributesCache[productId] = productAttrs;
          } catch (e) {
            debugPrint('Error loading product attributes: $e');
            _productAttributesCache[productId] = [];
          }
        } else {
          _productAttributesCache[productId] = [];
        }
      } else {
        _productAttributesCache[productId] = [];
      }
    } catch (e) {
      debugPrint('Error loading product info: $e');
    }
  }

  bool _isProductUnique(int productId) {
    final product = _productCache[productId];
    if (product == null) return false;
    return product['inventory_mode'] == 'unique';
  }

  bool _isProductInventoryVariant(int productId) {
    final product = _productCache[productId];
    if (product == null) return false;
    return (product['variant_mode']?.toString() ?? 'none') == 'inventory';
  }

  bool _isProductExpiryTracked(int productId) {
    final product = _productCache[productId];
    if (product == null) return false;
    if (product['track_expiry'] != true) return false;
    if ((product['inventory_mode']?.toString() ?? 'bulk') == 'unique') return false;
    return true;
  }

  bool get _lotPickerInbound =>
      _docType == 'receipt' || _docType == 'production_in';

  Future<void> _selectLotAllocations(int lineIndex) async {
    final line = _lines[lineIndex];
    final productId = line['product_id'] as int?;
    if (productId == null) return;
    await _loadProductInfo(productId);
    if (!mounted) return;
    if (!_isProductExpiryTracked(productId)) return;
    final product = _productCache[productId]!;
    final extra = Map<String, dynamic>.from(line['extra_info'] ?? const {});
    final warehouseId = _docType == 'transfer'
        ? (line['warehouse_id_from'] as int? ?? _warehouseIdFrom)
        : (_warehouseIdFrom ?? line['warehouse_id'] as int?);
    final variantAllocs = allocationsFromExtra(extra);
    int? variantId;
    if (variantAllocs.length == 1) {
      variantId = (variantAllocs.first['variant_id'] as num?)?.toInt();
    } else {
      variantId = (extra['variant_id'] as num?)?.toInt();
    }
    final result = await showDialog<List<Map<String, dynamic>>>(
      context: context,
      builder: (context) => InvoiceLineLotPickerDialog(
        businessId: widget.businessId,
        productId: productId,
        productName: product['name']?.toString() ?? '',
        lineQuantity: (line['quantity'] as num?) ?? 0,
        warehouseId: warehouseId,
        variantId: variantId,
        initialAllocations: lotAllocationsFromExtra(extra),
        inbound: _lotPickerInbound || (_docType == 'adjustment' && line['movement'] == 'in'),
        includeUnsellable: _docType == 'issue' ||
            _docType == 'production_out' ||
            (_docType == 'adjustment' && line['movement'] == 'out'),
        calendarController: widget.calendarController,
      ),
    );
    if (result == null || !mounted) return;
    extra['lot_allocations'] = result;
    _updateLine(lineIndex, {'extra_info': extra, 'lot_allocations': result});
  }

  Future<void> _selectVariantAllocations(int lineIndex) async {
    final line = _lines[lineIndex];
    final productId = line['product_id'] as int?;
    if (productId == null) return;
    await _loadProductInfo(productId);
    if (!_isProductInventoryVariant(productId)) return;
    final product = _productCache[productId]!;
    final extra = Map<String, dynamic>.from(line['extra_info'] ?? const {});
    final warehouseId = _docType == 'transfer'
        ? (line['warehouse_id_from'] as int? ?? _warehouseIdFrom)
        : (_warehouseIdFrom ?? line['warehouse_id'] as int?);
    final result = await showDialog<List<Map<String, dynamic>>>(
      context: context,
      builder: (context) => InvoiceLineVariantPickerDialog(
        businessId: widget.businessId,
        productId: productId,
        productName: product['name']?.toString() ?? '',
        lineQuantity: (line['quantity'] as num?) ?? 0,
        warehouseId: warehouseId,
        initialAllocations: allocationsFromExtra(extra),
      ),
    );
    if (result == null || !mounted) return;
    extra['allocations'] = result;
    _updateLine(lineIndex, {'extra_info': extra, 'allocations': result});
  }

  Future<void> _registerUniqueProductInstances(int lineIndex) async {
    final line = _lines[lineIndex];
    final productId = line['product_id'] as int?;
    if (productId == null) return;

    // بارگذاری اطلاعات کالا
    await _loadProductInfo(productId);

    if (!_isProductUnique(productId)) return;

    final product = _productCache[productId]!;
    final productName = product['name']?.toString() ?? AppLocalizations.of(context).product;
    final trackSerial = product['track_serial'] == true;
    final trackBarcode = product['track_barcode'] == true;
    final attributes = _productAttributesCache[productId] ?? [];

    final quantity = (line['quantity'] as num?)?.toInt() ?? 0;
    if (quantity <= 0) {
      SnackBarHelper.show(context, message: AppLocalizations.of(context).whDocPleaseEnterTheQuantityFirst);
      return;
    }

    // دریافت instance های قبلی (اگر وجود داشته باشد)
    final existingInstances =
        (line['instance_data'] as List<dynamic>?)
            ?.map((e) => Map<String, dynamic>.from(e as Map))
            .toList() ??
        [];

    // نمایش دیالوگ مدیریت instance ها
    final result = await showDialog<List<Map<String, dynamic>>>(
      context: context,
      builder: (context) => _ProductInstancesManagerDialog(
        businessId: widget.businessId,
        productId: productId,
        productName: productName,
        trackSerial: trackSerial,
        trackBarcode: trackBarcode,
        trackExpiry: product['track_expiry'] == true,
        productAttributes: attributes,
        existingInstances: existingInstances,
        requiredQuantity: quantity,
        calendarController: widget.calendarController,
      ),
    );

    if (result != null) {
      // بررسی اینکه تعداد instance_data از quantity بیشتر نشود
      if (result.length > quantity) {
        SnackBarHelper.showError(
          context,
          message:
              AppLocalizations.of(context).whDocRecordedUniqueItemsP0CannotExceed('${result.length}', '${quantity}'),
        );
        return;
      }

      // ذخیره instance_data در خط
      // توجه: quantity اصلی حفظ می‌شود و تغییر نمی‌کند
      // instance_data فقط برای ردیابی است و بر موجودی تأثیری ندارد
      _updateLine(lineIndex, {
        'instance_data': result,
        // quantity تغییر نمی‌کند - موجودی از quantity محاسبه می‌شود
      });
    }
  }

  Future<void> _selectUniqueProductInstances(int lineIndex) async {
    final line = _lines[lineIndex];
    final productId = line['product_id'] as int?;
    if (productId == null) return;

    // بارگذاری اطلاعات کالا
    await _loadProductInfo(productId);

    if (!_isProductUnique(productId)) {
      SnackBarHelper.show(context, message: AppLocalizations.of(context).whDocThisProductIsNotInUnique);
      return;
    }

    final product = _productCache[productId]!;
    final productName = product['name']?.toString() ?? AppLocalizations.of(context).whDocProduct;
    final quantity = (line['quantity'] as num?)?.toInt();
    // برای transfer، از انبار مبدا استفاده می‌کنیم (از خط یا سطح سند)
    // برای issue/production_out، از انبار خروج استفاده می‌کنیم
    final forReturn = _docType == 'receipt' || _docType == 'production_in';
    final warehouseId = forReturn
        ? null
        : (_docType == 'transfer'
            ? (line['warehouse_id_from'] as int? ?? _warehouseIdFrom)
            : (_warehouseIdFrom ?? line['warehouse_id'] as int?));

    // نمایش دیالوگ انتخاب
    final selectedIds = await showDialog<List<int>>(
      context: context,
      builder: (context) => UniqueProductSelectorDialog(
        businessId: widget.businessId,
        productId: productId,
        productName: productName,
        warehouseId: warehouseId,
        selectedInstanceIds: line['instance_ids'] as List<int>?,
        requiredQuantity: quantity,
        calendarController: _calendarController,
        forReturn: forReturn,
      ),
    );

    if (selectedIds != null && selectedIds.isNotEmpty) {
      // بررسی اینکه تعداد instance های انتخاب شده از quantity بیشتر نشود
      final currentQuantity = (line['quantity'] as num?)?.toInt();
      if (currentQuantity != null && currentQuantity > 0) {
        if (selectedIds.length > currentQuantity) {
          SnackBarHelper.showError(
            context,
            message:
                AppLocalizations.of(context).whDocSelectedUniqueItemsP0CannotExceed('${selectedIds.length}', '${currentQuantity}'),
          );
          return;
        }
        // اگر quantity از قبل تنظیم شده، آن را حفظ می‌کنیم
        _updateLine(lineIndex, {'instance_ids': selectedIds});
      } else {
        // اگر quantity تنظیم نشده، آن را به تعداد instance ها تنظیم می‌کنیم
        _updateLine(lineIndex, {
          'instance_ids': selectedIds,
          'quantity': selectedIds.length.toDouble(),
        });
      }
    }
  }

  void _autoCompleteLine(int index) {
    final line = _lines[index];
    final quantities = _quantitiesForLineInFieldUnit(line);
    if (quantities == null) return;

    final remaining = quantities['remaining'] ?? 0.0;
    if (remaining > 0) {
      _updateLine(index, {'quantity': remaining});
    }
  }

  void _autoCompleteAllLines() {
    for (var i = 0; i < _lines.length; i++) {
      final line = _lines[i];
      final quantities = _quantitiesForLineInFieldUnit(line);
      if (quantities == null) continue;

      final remaining = quantities['remaining'] ?? 0.0;
      if (remaining > 0) {
        _updateLine(i, {'quantity': remaining});
      }
    }
  }

  Future<void> _save() async {
    if (!_formKey.currentState!.validate()) return;
    if (_docType == null) {
      SnackBarHelper.show(context, message: AppLocalizations.of(context).whDocPleaseSelectATransferType);
      return;
    }
    if (_lines.isEmpty) {
      SnackBarHelper.show(context, message: AppLocalizations.of(context).whDocPleaseAddAtLeastOneLine);
      return;
    }

    // اعتبارسنجی انبارها
    if (_docType == 'transfer') {
      if (_warehouseIdFrom == null) {
        SnackBarHelper.show(
          context,
          message: AppLocalizations.of(context).whDocPleaseSelectASourceWarehouse,
        );
        return;
      }
      if (_warehouseIdTo == null) {
        SnackBarHelper.show(
          context,
          message: AppLocalizations.of(context).whDocPleaseSelectADestinationWarehouse,
        );
        return;
      }
    } else if (_docType == 'issue' || _docType == 'production_out') {
      if (_warehouseIdFrom == null) {
        SnackBarHelper.show(context, message: AppLocalizations.of(context).whDocPleaseSelectAWarehouse);
        return;
      }
    } else if (_docType == 'receipt' || _docType == 'production_in') {
      if (_warehouseIdTo == null) {
        SnackBarHelper.show(context, message: AppLocalizations.of(context).whDocPleaseSelectAWarehouse);
        return;
      }
    }

    // اعتبارسنجی خطوط
    var activeLineCount = 0;
    for (var i = 0; i < _lines.length; i++) {
      final line = _lines[i];
      final qty = _lineQuantity(line);
      if (_isFromInvoice && qty <= 0) {
        continue;
      }
      if (line['product_id'] == null) {
        SnackBarHelper.show(
          context,
          message: AppLocalizations.of(context).whDocLineP0PleaseSelectAProduct('${i + 1}'),
        );
        return;
      }
      if (qty <= 0) {
        SnackBarHelper.show(
          context,
          message: AppLocalizations.of(context).whDocLineP0QuantityMustBePositive('${i + 1}'),
        );
        return;
      }
      activeLineCount++;

      if (_isFromInvoice) {
        final quantities = _quantitiesForLineInFieldUnit(line);
        final remaining = quantities?['remaining'] ?? 0.0;
        if (qty > remaining + 0.000001) {
          SnackBarHelper.show(
            context,
            message:
                AppLocalizations.of(context).whDocLineP0QuantityP1ExceedsRemaining('${i + 1}', '${qty}', '${remaining}'),
          );
          return;
        }
      }

      // بررسی تعداد instance ها برای کالاهای یونیک
      final productId = line['product_id'] as int?;
      if (productId != null) {
        await _loadProductInfo(productId);
        if (_isProductUnique(productId)) {
          final quantity = (line['quantity'] as num?)?.toInt() ?? 0;
          final instanceIds = line['instance_ids'] as List?;
          final instanceData = line['instance_data'] as List?;

          if (instanceIds != null && instanceIds.isNotEmpty) {
            if (instanceIds.length > quantity) {
              SnackBarHelper.showError(
                context,
                message:
                    AppLocalizations.of(context).whDocLineP0SelectedUniqueItemsP1('${i + 1}', '${instanceIds.length}', '${quantity}'),
              );
              return;
            }
          }

          if (instanceData != null && instanceData.isNotEmpty) {
            if (instanceData.length > quantity) {
              SnackBarHelper.showError(
                context,
                message:
                    AppLocalizations.of(context).whDocLineP0RecordedUniqueItemsP1('${i + 1}', '${instanceData.length}', '${quantity}'),
              );
              return;
            }
          }
        }
      }

      // اعتبارسنجی انبار با استفاده از تابع مرکزی
      final warehouseError = _validateLineWarehouse(line, i);
      if (warehouseError != null) {
        SnackBarHelper.show(context, message: warehouseError);
        return;
      }
    }

    if (_isFromInvoice && activeLineCount == 0) {
      SnackBarHelper.show(
        context,
        message: AppLocalizations.of(context).whDocAtLeastOneLineWithA,
      );
      return;
    }

    setState(() => _saving = true);
    try {
      if (_isFromInvoice) {
        await _saveFromInvoice();
      } else {
        await _saveManual();
      }
    } catch (e) {
      if (!mounted) return;
      final t = AppLocalizations.of(context);
      final extracted = ErrorExtractor.extractErrorMessage(e, t);
      final cc =
          _calendarController ??
          widget.calendarController ??
          ApiClient.getCalendarController();
      final isJalali = cc?.isJalali ?? true;
      final errorMessage = HesabixDateUtils.formatIsoDatesInPlainText(
        extracted,
        isJalali,
      );
      SnackBarHelper.showError(context, message: errorMessage);
    } finally {
      if (mounted) {
        setState(() => _saving = false);
      }
    }
  }

  Future<void> _saveManual() async {
    final payload = {
      'doc_type': _docType,
      'document_date': _documentDate?.toIso8601String().split('T')[0],
      'warehouse_id_from': _warehouseIdFrom,
      'warehouse_id_to': _warehouseIdTo,
      'lines': _buildLinePayloads(),
      // فیلدهای ارسال
      if (_description != null && _description!.isNotEmpty)
        'description': _description,
      if (_deliveryMethod != null && _deliveryMethod!.isNotEmpty)
        'delivery_method': _deliveryMethod,
      if (_carrierName != null && _carrierName!.isNotEmpty)
        'carrier_name': _carrierName,
      if (_recipientName != null && _recipientName!.isNotEmpty)
        'recipient_name': _recipientName,
      if (_recipientPhone != null && _recipientPhone!.isNotEmpty)
        'recipient_phone': _recipientPhone,
      if (_trackingNumber != null && _trackingNumber!.isNotEmpty)
        'tracking_number': _trackingNumber,
    };

    if (_isEditMode && widget.documentId != null) {
      // حالت ویرایش
      await _svc.updateDoc(
        businessId: widget.businessId,
        docId: widget.documentId!,
        payload: payload,
      );
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).whDocTransferUpdated);
    } else {
      // حالت ایجاد جدید
      await _svc.createManual(businessId: widget.businessId, payload: payload);
      if (!mounted) return;
      SnackBarHelper.show(context, message: AppLocalizations.of(context).whDocTransferCreated);
    }

    Navigator.of(context).pop(true);
    widget.onSuccess?.call();
  }

  Future<void> _saveFromInvoice() async {
    final payload = {
      'doc_type': _docType,
      'document_date': _documentDate?.toIso8601String().split('T')[0],
      'lines': _buildLinePayloads(),
      // فیلدهای ارسال
      if (_description != null && _description!.isNotEmpty)
        'description': _description,
      if (_deliveryMethod != null && _deliveryMethod!.isNotEmpty)
        'delivery_method': _deliveryMethod,
      if (_carrierName != null && _carrierName!.isNotEmpty)
        'carrier_name': _carrierName,
      if (_recipientName != null && _recipientName!.isNotEmpty)
        'recipient_name': _recipientName,
      if (_recipientPhone != null && _recipientPhone!.isNotEmpty)
        'recipient_phone': _recipientPhone,
      if (_trackingNumber != null && _trackingNumber!.isNotEmpty)
        'tracking_number': _trackingNumber,
    };

    await _svc.createFromInvoice(
      businessId: widget.businessId,
      invoiceId: widget.sourceInvoiceId!,
      body: payload,
    );
    if (!mounted) return;
    SnackBarHelper.show(context, message: AppLocalizations.of(context).whDocTransferCreatedFromInvoice);
    Navigator.of(context).pop();
    widget.onSuccess?.call();
  }

  /// یک خط حواله (کارت) — برای دسکتاپ و تب موبایل
  Widget _warehouseLineCard(int index, {required bool compactActions}) {
    final line = _lines[index];
    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: Padding(
        padding: const EdgeInsets.all(8),
        child: Column(
          children: [
            _buildLineProductAndActions(index, compactActions: compactActions),
            // نمایش اطلاعات مقادیر (فقط برای حواله از فاکتور)
            if (_isFromInvoice && line['product_id'] != null)
              Builder(
                builder: (context) {
                  final quantities = _quantitiesForLineInFieldUnit(line);
                  if (quantities == null) return const SizedBox.shrink();

                  final required = quantities['required'] ?? 0.0;
                  final processed = quantities['processed'] ?? 0.0;
                  final remaining = quantities['remaining'] ?? 0.0;
                  final unit = _lineSelectedUnit(line);

                  return Container(
                    margin: const EdgeInsets.only(top: 8, bottom: 8),
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: Theme.of(
                        context,
                      ).colorScheme.surfaceContainerHighest.withOpacity(0.5),
                      borderRadius: BorderRadius.circular(8),
                      border: Border.all(
                        color: remaining > 0
                            ? Theme.of(
                                context,
                              ).colorScheme.error.withOpacity(0.3)
                            : Theme.of(
                                context,
                              ).colorScheme.primary.withOpacity(0.3),
                        width: 1,
                      ),
                    ),
                    child: LayoutBuilder(
                      builder: (context, constraints) {
                        final isMobile = constraints.maxWidth < 600;
                        if (isMobile) {
                          return Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              _buildQuantityRow(
                                AppLocalizations.of(context).whDocFmRequired,
                                required,
                                context,
                                unit: unit,
                              ),
                              const SizedBox(height: 4),
                              _buildQuantityRow(
                                AppLocalizations.of(context).whDocFmAlready,
                                processed,
                                context,
                                unit: unit,
                              ),
                              const SizedBox(height: 4),
                              _buildQuantityRow(
                                AppLocalizations.of(context).whDocFmRemaining,
                                remaining,
                                context,
                                isRemaining: true,
                                unit: unit,
                              ),
                            ],
                          );
                        }
                        return Row(
                          mainAxisAlignment: MainAxisAlignment.spaceAround,
                          children: [
                            _buildQuantityRow(
                              AppLocalizations.of(context).whDocFmRequired,
                              required,
                              context,
                              unit: unit,
                            ),
                            _buildQuantityRow(
                              AppLocalizations.of(context).whDocFmAlready,
                              processed,
                              context,
                              unit: unit,
                            ),
                            _buildQuantityRow(
                              AppLocalizations.of(context).whDocFmRemaining,
                              remaining,
                              context,
                              isRemaining: true,
                              unit: unit,
                            ),
                          ],
                        );
                      },
                    ),
                  );
                },
              ),
            // نمایش اطلاعات ثبت شده کالاهای یونیک
            if (line['instance_data'] != null) ...[
              const SizedBox(height: 8),
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: Theme.of(
                    context,
                  ).colorScheme.primaryContainer.withOpacity(0.3),
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(
                    color: Theme.of(
                      context,
                    ).colorScheme.primary.withOpacity(0.3),
                  ),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Icon(
                          Icons.check_circle,
                          size: 18,
                          color: Theme.of(context).colorScheme.primary,
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            AppLocalizations.of(context).whDocDetailsRecordedForP0UniqueItems('${line['instance_data'].length}'),
                            style: Theme.of(context).textTheme.bodyMedium
                                ?.copyWith(
                                  fontWeight: FontWeight.bold,
                                  color: Theme.of(context).colorScheme.primary,
                                ),
                          ),
                        ),
                        TextButton.icon(
                          onPressed: () =>
                              _registerUniqueProductInstances(index),
                          icon: const Icon(Icons.edit, size: 16),
                          label: Text(AppLocalizations.of(context).whDocEdit),
                          style: TextButton.styleFrom(
                            padding: const EdgeInsets.symmetric(
                              horizontal: 8,
                              vertical: 4,
                            ),
                            minimumSize: Size.zero,
                            tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 8),
                    ...(line['instance_data'] as List<dynamic>)
                        .asMap()
                        .entries
                        .map((entry) {
                          final idx = entry.key;
                          final inst = entry.value;
                          final instMap = Map<String, dynamic>.from(
                            inst as Map,
                          );
                          final serial = instMap['serial_number']?.toString();
                          final barcode = instMap['barcode']?.toString();
                          final attrs =
                              instMap['custom_attributes']
                                  as Map<String, dynamic>?;

                          final parts = <String>[];
                          if (serial != null && serial.isNotEmpty) {
                            parts.add(AppLocalizations.of(context).qsSerialP0('${serial}'));
                          }
                          if (barcode != null && barcode.isNotEmpty) {
                            parts.add(AppLocalizations.of(context).qsBarcodeP0('${barcode}'));
                          }
                          if (attrs != null && attrs.isNotEmpty) {
                            // دریافت productAttributes برای فرمت صحیح
                            final productId = line['product_id'] as int?;
                            final productAttrs = productId != null
                                ? _productAttributesCache[productId]
                                : null;

                            if (productAttrs != null &&
                                productAttrs.isNotEmpty) {
                              // ساخت attributesMap
                              final attrsMap = <String, Map<String, dynamic>>{};
                              for (var attr in productAttrs) {
                                final title = attr['title']?.toString();
                                if (title != null) {
                                  attrsMap[title] = attr;
                                }
                              }

                              final isJalali =
                                  _calendarController?.isJalali ?? true;
                              final formattedAttrs =
                                  AttributeFormatter.formatAttributesForDisplay(
                                    attrs,
                                    attrsMap,
                                    isJalali,
                                  );
                              if (formattedAttrs.isNotEmpty) {
                                parts.add(AppLocalizations.of(context).whDocFmAttributesP0('${formattedAttrs}'));
                              }
                            } else {
                              // اگر productAttributes در دسترس نیست، نمایش خام
                              final attrParts = attrs.entries
                                  .map((e) => '${e.key}: ${e.value}')
                                  .join(', ');
                              parts.add(AppLocalizations.of(context).whDocFmAttributesP0('${attrParts}'));
                            }
                          }

                          return Padding(
                            padding: const EdgeInsets.only(bottom: 6),
                            child: Row(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Container(
                                  width: 24,
                                  height: 24,
                                  decoration: BoxDecoration(
                                    color: Theme.of(
                                      context,
                                    ).colorScheme.primaryContainer,
                                    borderRadius: BorderRadius.circular(4),
                                  ),
                                  child: Center(
                                    child: Text(
                                      '${idx + 1}',
                                      style: TextStyle(
                                        fontSize: 12,
                                        fontWeight: FontWeight.bold,
                                        color: Theme.of(
                                          context,
                                        ).colorScheme.onPrimaryContainer,
                                      ),
                                    ),
                                  ),
                                ),
                                const SizedBox(width: 8),
                                Expanded(
                                  child: Text(
                                    parts.isEmpty
                                        ? AppLocalizations.of(context).whDocNoInformation
                                        : parts.join(' | '),
                                    style: Theme.of(
                                      context,
                                    ).textTheme.bodySmall,
                                  ),
                                ),
                              ],
                            ),
                          );
                        })
                        .toList(),
                  ],
                ),
              ),
            ],
            // نمایش اطلاعات انتخاب شده کالاهای یونیک (برای transfer و issue)
            Builder(
              builder: (context) {
                final instanceIds = line['instance_ids'] as List?;
                final instanceData = line['instance_data'] as List?;
                final hasInstanceIds =
                    instanceIds != null && instanceIds.isNotEmpty;
                final hasInstanceData =
                    instanceData != null && instanceData.isNotEmpty;

                if (!hasInstanceIds && !hasInstanceData) {
                  return const SizedBox.shrink();
                }

                return Column(
                  children: [
                    const SizedBox(height: 8),
                    Container(
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: Theme.of(
                          context,
                        ).colorScheme.secondaryContainer.withOpacity(0.3),
                        borderRadius: BorderRadius.circular(8),
                        border: Border.all(
                          color: Theme.of(
                            context,
                          ).colorScheme.secondary.withOpacity(0.3),
                        ),
                      ),
                      child: Row(
                        children: [
                          Icon(
                            Icons.check_circle,
                            size: 18,
                            color: Theme.of(context).colorScheme.secondary,
                          ),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              hasInstanceData
                                  ? AppLocalizations.of(context).whDocDetailsRecordedForP0UniqueItems('${instanceData?.length ?? 0}')
                                  : AppLocalizations.of(context).lineItmP0UniqueItemsSelected('${instanceIds?.length ?? 0}'),
                              style: Theme.of(context).textTheme.bodyMedium
                                  ?.copyWith(
                                    fontWeight: FontWeight.bold,
                                    color: Theme.of(
                                      context,
                                    ).colorScheme.secondary,
                                  ),
                            ),
                          ),
                          if ((_docType == 'transfer' ||
                                  _docType == 'issue' ||
                                  _docType == 'production_out') &&
                              hasInstanceIds)
                            TextButton.icon(
                              onPressed: () =>
                                  _selectUniqueProductInstances(index),
                              icon: const Icon(Icons.edit, size: 16),
                              label: Text(AppLocalizations.of(context).whDocEdit),
                              style: TextButton.styleFrom(
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 8,
                                  vertical: 4,
                                ),
                                minimumSize: Size.zero,
                                tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                              ),
                            ),
                        ],
                      ),
                    ),
                  ],
                );
              },
            ),
            // نمایش اطلاعات انبار (برای انواع غیر از adjustment و transfer)
            if (_docType != 'adjustment' && _docType != 'transfer') ...[
              const SizedBox(height: 8),
              Builder(
                builder: (context) {
                  final movement =
                      (line['movement'] as String?) ??
                      _movementForDocType(_docType);
                  final resolved = _resolveLineWarehouse(line, movement);
                  final warehouseId = resolved['warehouse_id'] as int?;
                  final isFromDocumentLevel =
                      resolved['is_from_document_level'] as bool? ?? false;

                  if (warehouseId == null) {
                    return Container(
                      padding: const EdgeInsets.all(8),
                      decoration: BoxDecoration(
                        color: Theme.of(
                          context,
                        ).colorScheme.errorContainer.withOpacity(0.3),
                        borderRadius: BorderRadius.circular(6),
                        border: Border.all(
                          color: Theme.of(
                            context,
                          ).colorScheme.error.withOpacity(0.5),
                        ),
                      ),
                      child: Row(
                        children: [
                          Icon(
                            Icons.warning_amber_rounded,
                            size: 16,
                            color: Theme.of(context).colorScheme.error,
                          ),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              AppLocalizations.of(context).whDocWarehouseIsNotSetDocumentOr,
                              style: Theme.of(context).textTheme.bodySmall
                                  ?.copyWith(
                                    color: Theme.of(context).colorScheme.error,
                                  ),
                            ),
                          ),
                        ],
                      ),
                    );
                  }

                  return Container(
                    padding: const EdgeInsets.all(8),
                    decoration: BoxDecoration(
                      color: isFromDocumentLevel
                          ? Theme.of(
                              context,
                            ).colorScheme.primaryContainer.withOpacity(0.3)
                          : Theme.of(context)
                                .colorScheme
                                .surfaceContainerHighest
                                .withOpacity(0.5),
                      borderRadius: BorderRadius.circular(6),
                      border: Border.all(
                        color: isFromDocumentLevel
                            ? Theme.of(
                                context,
                              ).colorScheme.primary.withOpacity(0.3)
                            : Theme.of(
                                context,
                              ).colorScheme.outline.withOpacity(0.3),
                      ),
                    ),
                    child: Row(
                      children: [
                        Icon(
                          isFromDocumentLevel
                              ? Icons.description
                              : Icons.inventory_2,
                          size: 16,
                          color: isFromDocumentLevel
                              ? Theme.of(context).colorScheme.primary
                              : Theme.of(context).colorScheme.onSurface,
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            AppLocalizations.of(context).whDocWarehouseP0('${warehouseId}'),
                            style: Theme.of(context).textTheme.bodySmall
                                ?.copyWith(fontWeight: FontWeight.w500),
                          ),
                        ),
                        Chip(
                          label: Text(
                            isFromDocumentLevel ? AppLocalizations.of(context).whDocDocumentLevel : AppLocalizations.of(context).whDocLineLevel,
                            style: TextStyle(
                              fontSize: 10,
                              color: isFromDocumentLevel
                                  ? Theme.of(
                                      context,
                                    ).colorScheme.onPrimaryContainer
                                  : Theme.of(context).colorScheme.onSurface,
                            ),
                          ),
                          backgroundColor: isFromDocumentLevel
                              ? Theme.of(context).colorScheme.primaryContainer
                              : Theme.of(
                                  context,
                                ).colorScheme.surfaceContainerHighest,
                          padding: const EdgeInsets.symmetric(
                            horizontal: 6,
                            vertical: 2,
                          ),
                          materialTapTargetSize:
                              MaterialTapTargetSize.shrinkWrap,
                        ),
                      ],
                    ),
                  );
                },
              ),
            ],
            // نمایش اطلاعات انبار برای transfer
            if (_docType == 'transfer') ...[
              const SizedBox(height: 8),
              Builder(
                builder: (context) {
                  final movement =
                      (line['movement'] as String?) ??
                      _movementForDocType(_docType);
                  final resolved = _resolveLineWarehouse(line, movement);
                  final whFrom = resolved['warehouse_id_from'] as int?;
                  final whTo = resolved['warehouse_id_to'] as int?;
                  final isFromDocLevelFrom =
                      resolved['is_from_document_level_from'] as bool? ?? false;
                  final isFromDocLevelTo =
                      resolved['is_from_document_level_to'] as bool? ?? false;

                  return Column(
                    children: [
                      if (whFrom != null)
                        Container(
                          padding: const EdgeInsets.all(8),
                          decoration: BoxDecoration(
                            color: isFromDocLevelFrom
                                ? Theme.of(context).colorScheme.primaryContainer
                                      .withOpacity(0.3)
                                : Theme.of(context)
                                      .colorScheme
                                      .surfaceContainerHighest
                                      .withOpacity(0.5),
                            borderRadius: BorderRadius.circular(6),
                            border: Border.all(
                              color: isFromDocLevelFrom
                                  ? Theme.of(
                                      context,
                                    ).colorScheme.primary.withOpacity(0.3)
                                  : Theme.of(
                                      context,
                                    ).colorScheme.outline.withOpacity(0.3),
                            ),
                          ),
                          child: Row(
                            children: [
                              Icon(
                                isFromDocLevelFrom
                                    ? Icons.description
                                    : Icons.inventory_2,
                                size: 16,
                                color: isFromDocLevelFrom
                                    ? Theme.of(context).colorScheme.primary
                                    : Theme.of(context).colorScheme.onSurface,
                              ),
                              const SizedBox(width: 8),
                              Expanded(
                                child: Text(
                                  AppLocalizations.of(context).whDocSourceWarehouseP0('${whFrom}'),
                                  style: Theme.of(context).textTheme.bodySmall
                                      ?.copyWith(fontWeight: FontWeight.w500),
                                ),
                              ),
                              Chip(
                                label: Text(
                                  isFromDocLevelFrom ? AppLocalizations.of(context).whDocDocumentLevel : AppLocalizations.of(context).whDocLineLevel,
                                  style: TextStyle(
                                    fontSize: 10,
                                    color: isFromDocLevelFrom
                                        ? Theme.of(
                                            context,
                                          ).colorScheme.onPrimaryContainer
                                        : Theme.of(
                                            context,
                                          ).colorScheme.onSurface,
                                  ),
                                ),
                                backgroundColor: isFromDocLevelFrom
                                    ? Theme.of(
                                        context,
                                      ).colorScheme.primaryContainer
                                    : Theme.of(
                                        context,
                                      ).colorScheme.surfaceContainerHighest,
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 6,
                                  vertical: 2,
                                ),
                                materialTapTargetSize:
                                    MaterialTapTargetSize.shrinkWrap,
                              ),
                            ],
                          ),
                        ),
                      if (whFrom != null && whTo != null)
                        const SizedBox(height: 4),
                      if (whTo != null)
                        Container(
                          padding: const EdgeInsets.all(8),
                          decoration: BoxDecoration(
                            color: isFromDocLevelTo
                                ? Theme.of(context).colorScheme.primaryContainer
                                      .withOpacity(0.3)
                                : Theme.of(context)
                                      .colorScheme
                                      .surfaceContainerHighest
                                      .withOpacity(0.5),
                            borderRadius: BorderRadius.circular(6),
                            border: Border.all(
                              color: isFromDocLevelTo
                                  ? Theme.of(
                                      context,
                                    ).colorScheme.primary.withOpacity(0.3)
                                  : Theme.of(
                                      context,
                                    ).colorScheme.outline.withOpacity(0.3),
                            ),
                          ),
                          child: Row(
                            children: [
                              Icon(
                                isFromDocLevelTo
                                    ? Icons.description
                                    : Icons.inventory_2,
                                size: 16,
                                color: isFromDocLevelTo
                                    ? Theme.of(context).colorScheme.primary
                                    : Theme.of(context).colorScheme.onSurface,
                              ),
                              const SizedBox(width: 8),
                              Expanded(
                                child: Text(
                                  AppLocalizations.of(context).whDocDestinationWarehouseP0('${whTo}'),
                                  style: Theme.of(context).textTheme.bodySmall
                                      ?.copyWith(fontWeight: FontWeight.w500),
                                ),
                              ),
                              Chip(
                                label: Text(
                                  isFromDocLevelTo ? AppLocalizations.of(context).whDocDocumentLevel : AppLocalizations.of(context).whDocLineLevel,
                                  style: TextStyle(
                                    fontSize: 10,
                                    color: isFromDocLevelTo
                                        ? Theme.of(
                                            context,
                                          ).colorScheme.onPrimaryContainer
                                        : Theme.of(
                                            context,
                                          ).colorScheme.onSurface,
                                  ),
                                ),
                                backgroundColor: isFromDocLevelTo
                                    ? Theme.of(
                                        context,
                                      ).colorScheme.primaryContainer
                                    : Theme.of(
                                        context,
                                      ).colorScheme.surfaceContainerHighest,
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 6,
                                  vertical: 2,
                                ),
                                materialTapTargetSize:
                                    MaterialTapTargetSize.shrinkWrap,
                              ),
                            ],
                          ),
                        ),
                      if (whFrom == null || whTo == null)
                        Container(
                          padding: const EdgeInsets.all(8),
                          decoration: BoxDecoration(
                            color: Theme.of(
                              context,
                            ).colorScheme.errorContainer.withOpacity(0.3),
                            borderRadius: BorderRadius.circular(6),
                            border: Border.all(
                              color: Theme.of(
                                context,
                              ).colorScheme.error.withOpacity(0.5),
                            ),
                          ),
                          child: Row(
                            children: [
                              Icon(
                                Icons.warning_amber_rounded,
                                size: 16,
                                color: Theme.of(context).colorScheme.error,
                              ),
                              const SizedBox(width: 8),
                              Expanded(
                                child: Text(
                                  whFrom == null && whTo == null
                                      ? AppLocalizations.of(context).whDocSourceAndDestinationWarehousesAreNot
                                      : whFrom == null
                                      ? AppLocalizations.of(context).whDocFmSourceWarehouseIsNotSet
                                      : AppLocalizations.of(context).whDocFmDestinationWarehouseIsNotSet,
                                  style: Theme.of(context).textTheme.bodySmall
                                      ?.copyWith(
                                        color: Theme.of(
                                          context,
                                        ).colorScheme.error,
                                      ),
                                ),
                              ),
                            ],
                          ),
                        ),
                    ],
                  );
                },
              ),
            ],
            const SizedBox(height: 8),
            LayoutBuilder(
              builder: (context, constraints) {
                final isMobile = constraints.maxWidth < 600;
                if (isMobile) {
                  return Column(
                    children: [
                      if (_docType == 'adjustment') ...[
                        DropdownButtonFormField<String>(
                          value: line['movement'] as String?,
                          decoration: InputDecoration(
                            labelText: AppLocalizations.of(context).whDocMovementType,
                            border: OutlineInputBorder(),
                            isDense: true,
                          ),
                          items: [
                            DropdownMenuItem(value: 'in', child: Text(AppLocalizations.of(context).whDocInbound)),
                            DropdownMenuItem(value: 'out', child: Text(AppLocalizations.of(context).whDocOutbound)),
                          ],
                          onChanged: (value) {
                            if (value != null) {
                              _updateLine(index, {'movement': value});
                            }
                          },
                        ),
                        const SizedBox(height: 8),
                      ],
                      // نمایش فیلد انبار فقط برای adjustment
                      if (_docType == 'adjustment') ...[
                        WarehouseComboboxWidget(
                          businessId: widget.businessId,
                          selectedWarehouseId: line['warehouse_id'] as int?,
                          onChanged: _isPosted
                              ? (_) {}
                              : (id) =>
                                    _updateLine(index, {'warehouse_id': id}),
                          label: AppLocalizations.of(context).whDocWarehouse2,
                          isRequired: true,
                          selectDefaultWhenUnset: true,
                        ),
                        const SizedBox(height: 8),
                      ],
                      _buildQuantityField(index),
                    ],
                  );
                }
                return Row(
                  children: [
                    if (_docType == 'adjustment')
                      Expanded(
                        child: DropdownButtonFormField<String>(
                          value: line['movement'] as String?,
                          decoration: InputDecoration(
                            labelText: AppLocalizations.of(context).whDocMovementType,
                            border: OutlineInputBorder(),
                            isDense: true,
                          ),
                          items: [
                            DropdownMenuItem(value: 'in', child: Text(AppLocalizations.of(context).whDocInbound)),
                            DropdownMenuItem(value: 'out', child: Text(AppLocalizations.of(context).whDocOutbound)),
                          ],
                          onChanged: _isPosted
                              ? null
                              : (value) {
                                  if (value != null) {
                                    _updateLine(index, {'movement': value});
                                  }
                                },
                        ),
                      ),
                    if (_docType == 'adjustment') const SizedBox(width: 8),
                    // نمایش فیلد انبار فقط برای adjustment
                    if (_docType == 'adjustment') ...[
                      Expanded(
                        child: WarehouseComboboxWidget(
                          businessId: widget.businessId,
                          selectedWarehouseId: line['warehouse_id'] as int?,
                          onChanged: _isPosted
                              ? (_) {}
                              : (id) =>
                                    _updateLine(index, {'warehouse_id': id}),
                          label: AppLocalizations.of(context).whDocWarehouse2,
                          isRequired: true,
                          selectDefaultWhenUnset: true,
                        ),
                      ),
                      const SizedBox(width: 8),
                    ],
                    Expanded(child: _buildQuantityField(index)),
                  ],
                );
              },
            ),
            const SizedBox(height: 8),
            _buildLineLocationSection(context, index),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final media = MediaQuery.of(context);
    final screenWidth = media.size.width;
    final screenHeight = media.size.height;
    final isMobile = ResponsiveHelper.isMobile(context);
    final isTablet = ResponsiveHelper.isTablet(context);

    final dialogWidth = isMobile
        ? screenWidth * 0.95
        : isTablet
        ? screenWidth * 0.85
        : screenWidth > 1400
        ? 1200.0
        : screenWidth > 1200
        ? 1100.0
        : screenWidth * 0.85;

    final dialogHeight = isMobile ? screenHeight * 0.9 : 850.0;

    if (isMobile) {
      return PopScope(
        canPop: false,
        child: Dialog.fullscreen(
          child: SafeArea(
            child: _loadingDocument
                ? const Center(child: CircularProgressIndicator())
                : DefaultTabController(
                    length: 3,
                    child: Form(
                      key: _formKey,
                      child: Scaffold(
                        appBar: AppBar(
                          leading: IconButton(
                            icon: const Icon(Icons.close),
                            onPressed: _saving
                                ? null
                                : () => Navigator.of(context).pop(),
                            tooltip: AppLocalizations.of(context).whDocClose,
                          ),
                          title: Text(
                            _isEditMode
                                ? AppLocalizations.of(context).whDocEditTransfer
                                : (_isFromInvoice
                                      ? AppLocalizations.of(context).whDocCreateTransferFromInvoice
                                      : AppLocalizations.of(context).createWarehouseDocument),
                          ),
                          bottom: TabBar(
                            isScrollable: true,
                            tabs: [
                              Tab(
                                text: AppLocalizations.of(context).whDocDocument,
                                icon: Icon(Icons.article_outlined),
                              ),
                              Tab(text: AppLocalizations.of(context).whDocLines, icon: Icon(Icons.list_alt)),
                              Tab(
                                text: AppLocalizations.of(context).whDocShipping,
                                icon: Icon(Icons.local_shipping_outlined),
                              ),
                            ],
                          ),
                        ),
                        body: TabBarView(
                          children: [
                            SingleChildScrollView(
                              padding: const EdgeInsets.all(12),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.stretch,
                                children: [
                                  if (_isFromInvoice) ...[
                                    _buildSourceBanner(),
                                    const SizedBox(height: 12),
                                  ],
                                  _buildDocumentInfoCard(),
                                ],
                              ),
                            ),
                            SingleChildScrollView(
                              padding: const EdgeInsets.all(12),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.stretch,
                                children: [
                                  _buildLinesToolbar(mobileLayout: true),
                                  const SizedBox(height: 8),
                                  if (_lines.isEmpty)
                                    Card(
                                      child: Padding(
                                        padding: const EdgeInsets.all(16),
                                        child: Column(
                                          crossAxisAlignment:
                                              CrossAxisAlignment.stretch,
                                          children: [
                                            Text(
                                              AppLocalizations.of(context).whDocNoLinesHaveBeenAddedYet,
                                              style: Theme.of(
                                                context,
                                              ).textTheme.bodyLarge,
                                            ),
                                            const SizedBox(height: 12),
                                            FilledButton.tonalIcon(
                                              onPressed: _addLine,
                                              icon: const Icon(Icons.add),
                                              label: Text(
                                                AppLocalizations.of(context).whDocAddFirstLine,
                                              ),
                                            ),
                                          ],
                                        ),
                                      ),
                                    )
                                  else
                                    ...List.generate(
                                      _lines.length,
                                      (index) => _warehouseLineCard(
                                        index,
                                        compactActions: true,
                                      ),
                                    ),
                                ],
                              ),
                            ),
                            SingleChildScrollView(
                              padding: const EdgeInsets.all(12),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.stretch,
                                children: [
                                  Text(
                                    AppLocalizations.of(context).whDocShippingInfoOptional,
                                    style: Theme.of(context)
                                        .textTheme
                                        .titleSmall
                                        ?.copyWith(fontWeight: FontWeight.w600),
                                  ),
                                  const SizedBox(height: 12),
                                  _buildShippingFormFields(forceStacked: true),
                                ],
                              ),
                            ),
                          ],
                        ),
                        bottomNavigationBar: Material(
                          elevation: 8,
                          child: SafeArea(
                            child: Padding(
                              padding: const EdgeInsets.fromLTRB(12, 8, 12, 12),
                              child: Column(
                                mainAxisSize: MainAxisSize.min,
                                crossAxisAlignment: CrossAxisAlignment.stretch,
                                children: [
                                  SizedBox(
                                    width: double.infinity,
                                    child: FilledButton(
                                      onPressed: _saving ? null : _save,
                                      child: _saving
                                          ? const SizedBox(
                                              width: 20,
                                              height: 20,
                                              child: CircularProgressIndicator(
                                                strokeWidth: 2,
                                              ),
                                            )
                                          : Text(AppLocalizations.of(context).whDocSave),
                                    ),
                                  ),
                                  TextButton(
                                    onPressed: _saving
                                        ? null
                                        : () => Navigator.of(context).pop(),
                                    child: Text(AppLocalizations.of(context).whDocCancel),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        ),
                      ),
                    ),
                  ),
          ),
        ),
      );
    }

    return PopScope(
      canPop: false,
      child: Dialog(
        insetPadding: const EdgeInsets.all(16),
        child: Container(
          constraints: BoxConstraints(
            maxWidth: dialogWidth,
            maxHeight: screenHeight * 0.9,
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              // Header
              Container(
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: Theme.of(
                    context,
                  ).colorScheme.primaryContainer.withOpacity(0.3),
                  borderRadius: const BorderRadius.only(
                    topLeft: Radius.circular(12),
                    topRight: Radius.circular(12),
                  ),
                ),
                child: Row(
                  children: [
                    Icon(
                      Icons.inventory_2_outlined,
                      color: Theme.of(context).colorScheme.primary,
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        _isEditMode
                            ? AppLocalizations.of(context).whDocEditTransfer
                            : (_isFromInvoice
                                  ? AppLocalizations.of(context).whDocCreateTransferFromInvoice
                                  : AppLocalizations.of(context).createWarehouseDocument),
                        style: Theme.of(context).textTheme.titleLarge?.copyWith(
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                    ),
                    IconButton(
                      icon: const Icon(Icons.close),
                      onPressed: _saving
                          ? null
                          : () => Navigator.of(context).pop(),
                      tooltip: AppLocalizations.of(context).whDocClose,
                    ),
                  ],
                ),
              ),
              // Content
              Flexible(
                child: Container(
                  constraints: BoxConstraints(
                    maxHeight: dialogHeight,
                    minHeight: isMobile ? 300 : 500,
                  ),
                  padding: const EdgeInsets.all(16),
                  child: _loadingDocument
                      ? const Center(child: CircularProgressIndicator())
                      : Form(
                          key: _formKey,
                          child: SingleChildScrollView(
                            child: Column(
                              mainAxisSize: MainAxisSize.min,
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                if (_isFromInvoice) ...[
                                  _buildSourceBanner(),
                                  const SizedBox(height: 12),
                                ],
                                _buildDocumentInfoCard(),
                                const SizedBox(height: 12),
                                // بخش اطلاعات ارسال (collapsible)
                                _buildShippingInfoSection(),
                                const SizedBox(height: 12),
                                _buildLinesToolbar(mobileLayout: false),
                                if (_lines.isEmpty)
                                  Padding(
                                    padding: EdgeInsets.all(16),
                                    child: Center(
                                      child: Text(AppLocalizations.of(context).whDocThereAreNoLines),
                                    ),
                                  )
                                else
                                  ...List.generate(
                                    _lines.length,
                                    (index) => _warehouseLineCard(
                                      index,
                                      compactActions: ResponsiveHelper.isMobile(
                                        context,
                                      ),
                                    ),
                                  ),
                              ],
                            ),
                          ),
                        ),
                ),
              ),
              // Actions
              Container(
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  border: Border(top: BorderSide(color: Colors.grey.shade300)),
                ),
                child: LayoutBuilder(
                  builder: (context, constraints) {
                    final isMobile = constraints.maxWidth < 600;
                    if (isMobile) {
                      return Column(
                        children: [
                          SizedBox(
                            width: double.infinity,
                            child: FilledButton(
                              onPressed: _saving ? null : _save,
                              child: _saving
                                  ? const SizedBox(
                                      width: 20,
                                      height: 20,
                                      child: CircularProgressIndicator(
                                        strokeWidth: 2,
                                      ),
                                    )
                                  : Text(AppLocalizations.of(context).whDocSave),
                            ),
                          ),
                          const SizedBox(height: 8),
                          SizedBox(
                            width: double.infinity,
                            child: TextButton(
                              onPressed: _saving
                                  ? null
                                  : () => Navigator.of(context).pop(),
                              child: Text(AppLocalizations.of(context).whDocCancel),
                            ),
                          ),
                        ],
                      );
                    }
                    return Row(
                      mainAxisAlignment: MainAxisAlignment.end,
                      children: [
                        TextButton(
                          onPressed: _saving
                              ? null
                              : () => Navigator.of(context).pop(),
                          child: Text(AppLocalizations.of(context).whDocCancel),
                        ),
                        const SizedBox(width: 8),
                        FilledButton(
                          onPressed: _saving ? null : _save,
                          child: _saving
                              ? const SizedBox(
                                  width: 20,
                                  height: 20,
                                  child: CircularProgressIndicator(
                                    strokeWidth: 2,
                                  ),
                                )
                              : Text(AppLocalizations.of(context).whDocSave),
                        ),
                      ],
                    );
                  },
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// دیالوگ مدیریت instance های کالای یونیک
class _ProductInstancesManagerDialog extends StatefulWidget {
  final int businessId;
  final int productId;
  final String productName;
  final bool trackSerial;
  final bool trackBarcode;
  final bool trackExpiry;
  final List<Map<String, dynamic>> productAttributes;
  final List<Map<String, dynamic>> existingInstances;
  final int requiredQuantity;
  final CalendarController? calendarController;

  const _ProductInstancesManagerDialog({
    required this.businessId,
    required this.productId,
    required this.productName,
    required this.trackSerial,
    required this.trackBarcode,
    this.trackExpiry = false,
    required this.productAttributes,
    required this.existingInstances,
    required this.requiredQuantity,
    this.calendarController,
  });

  @override
  State<_ProductInstancesManagerDialog> createState() =>
      _ProductInstancesManagerDialogState();
}

class _ProductInstancesManagerDialogState
    extends State<_ProductInstancesManagerDialog> {
  late List<Map<String, dynamic>> _instances;

  @override
  void initState() {
    super.initState();
    _instances = List.from(widget.existingInstances);
  }

  Future<void> _addInstance() async {
    final result = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (context) => ProductInstanceFormDialog(
        businessId: widget.businessId,
        productId: widget.productId,
        productName: widget.productName,
        trackSerial: widget.trackSerial,
        trackBarcode: widget.trackBarcode,
        trackExpiry: widget.trackExpiry,
        productAttributes: widget.productAttributes,
        calendarController: widget.calendarController,
      ),
    );

    if (result != null) {
      setState(() {
        _instances.add(result);
      });
    }
  }

  Future<void> _editInstance(int index) async {
    final existing = _instances[index];
    final result = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (context) => ProductInstanceFormDialog(
        businessId: widget.businessId,
        productId: widget.productId,
        productName: widget.productName,
        trackSerial: widget.trackSerial,
        trackBarcode: widget.trackBarcode,
        trackExpiry: widget.trackExpiry,
        productAttributes: widget.productAttributes,
        initialData: existing,
        calendarController: widget.calendarController,
      ),
    );

    if (result != null) {
      setState(() {
        _instances[index] = result;
      });
    }
  }

  void _deleteInstance(int index) {
    setState(() {
      _instances.removeAt(index);
    });
  }

  String _formatInstanceInfo(Map<String, dynamic> instance) {
    final parts = <String>[];
    final serial = instance['serial_number']?.toString();
    final barcode = instance['barcode']?.toString();
    final attrs = instance['custom_attributes'] as Map<String, dynamic>?;

    if (serial != null && serial.isNotEmpty) {
      parts.add(AppLocalizations.of(context).qsSerialP0('${serial}'));
    }
    if (barcode != null && barcode.isNotEmpty) {
      parts.add(AppLocalizations.of(context).qsBarcodeP0('${barcode}'));
    }
    final mfg = instance['manufacturing_date']?.toString();
    final exp = instance['expiry_date']?.toString();
    if (mfg != null && mfg.isNotEmpty) {
      parts.add('${AppLocalizations.of(context).expiryColManufacturing}: $mfg');
    }
    if (exp != null && exp.isNotEmpty) {
      parts.add('${AppLocalizations.of(context).expiryColExpiry}: $exp');
    }
    if (attrs != null && attrs.isNotEmpty) {
      // ساخت attributesMap از productAttributes
      final attrsMap = <String, Map<String, dynamic>>{};
      for (var attr in widget.productAttributes) {
        final title = attr['title']?.toString();
        if (title != null) {
          attrsMap[title] = attr;
        }
      }

      final isJalali = widget.calendarController?.isJalali ?? true;
      final formattedAttrs = AttributeFormatter.formatAttributesForDisplay(
        attrs,
        attrsMap,
        isJalali,
      );
      if (formattedAttrs.isNotEmpty) {
        parts.add(AppLocalizations.of(context).whDocFmAttributesP0('${formattedAttrs}'));
      }
    }

    return parts.isEmpty ? AppLocalizations.of(context).whDocNoInformation : parts.join(' | ');
  }

  @override
  Widget build(BuildContext context) {
    final isComplete = _instances.length >= widget.requiredQuantity;
    // اجازه ثبت جزئی: کاربر می‌تواند کمتر از requiredQuantity ثبت کند
    // instance ها فقط برای ردیابی هستند و بر موجودی تأثیری ندارند

    return Dialog(
      child: Container(
        constraints: const BoxConstraints(maxWidth: 800, maxHeight: 700),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            // Header
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: Theme.of(
                  context,
                ).colorScheme.primaryContainer.withOpacity(0.3),
                borderRadius: const BorderRadius.only(
                  topLeft: Radius.circular(12),
                  topRight: Radius.circular(12),
                ),
              ),
              child: Row(
                children: [
                  Icon(
                    Icons.qr_code_scanner,
                    color: Theme.of(context).colorScheme.primary,
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          AppLocalizations.of(context).whDocManageUniqueItems,
                          style: Theme.of(context).textTheme.titleLarge
                              ?.copyWith(fontWeight: FontWeight.bold),
                        ),
                        Text(
                          widget.productName,
                          style: Theme.of(context).textTheme.bodyMedium,
                        ),
                      ],
                    ),
                  ),
                  IconButton(
                    icon: const Icon(Icons.close),
                    onPressed: () => Navigator.of(context).pop(),
                    tooltip: AppLocalizations.of(context).whDocClose,
                  ),
                ],
              ),
            ),
            // Status bar
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
              color: isComplete
                  ? Theme.of(
                      context,
                    ).colorScheme.primaryContainer.withOpacity(0.3)
                  : Theme.of(
                      context,
                    ).colorScheme.surfaceContainerHighest.withOpacity(0.5),
              child: Row(
                children: [
                  Icon(
                    isComplete ? Icons.check_circle : Icons.info_outline,
                    size: 20,
                    color: isComplete
                        ? Theme.of(context).colorScheme.primary
                        : Theme.of(context).colorScheme.onSurface,
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          isComplete
                              ? AppLocalizations.of(context).whDocCompletedP0OfP1('${_instances.length}', '${widget.requiredQuantity}')
                              : AppLocalizations.of(context).whDocRecordedP0OfP1('${_instances.length}', '${widget.requiredQuantity}'),
                          style: Theme.of(context).textTheme.bodyMedium
                              ?.copyWith(
                                fontWeight: FontWeight.w500,
                                color: isComplete
                                    ? Theme.of(context).colorScheme.primary
                                    : Theme.of(context).colorScheme.onSurface,
                              ),
                        ),
                        if (!isComplete)
                          Text(
                            AppLocalizations.of(context).whDocTipYouCanRecordFewerThan('${widget.requiredQuantity}'),
                            style: Theme.of(context).textTheme.bodySmall
                                ?.copyWith(
                                  color: Theme.of(
                                    context,
                                  ).colorScheme.onSurface.withOpacity(0.7),
                                  fontSize: 11,
                                ),
                          ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
            // Content
            Flexible(
              child: Container(
                padding: const EdgeInsets.all(16),
                child: _instances.isEmpty
                    ? Center(
                        child: Column(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            Icon(
                              Icons.inventory_2_outlined,
                              size: 64,
                              color: Colors.grey[400],
                            ),
                            const SizedBox(height: 16),
                            Text(
                              AppLocalizations.of(context).whDocNoItemsHaveBeenRecorded,
                              style: Theme.of(context).textTheme.bodyLarge
                                  ?.copyWith(color: Colors.grey[600]),
                            ),
                          ],
                        ),
                      )
                    : ListView.builder(
                        itemCount: _instances.length,
                        itemBuilder: (context, index) {
                          final instance = _instances[index];
                          return Card(
                            margin: const EdgeInsets.only(bottom: 8),
                            child: ListTile(
                              leading: CircleAvatar(
                                backgroundColor: Theme.of(
                                  context,
                                ).colorScheme.primaryContainer,
                                child: Text(
                                  '${index + 1}',
                                  style: TextStyle(
                                    color: Theme.of(
                                      context,
                                    ).colorScheme.onPrimaryContainer,
                                    fontWeight: FontWeight.bold,
                                  ),
                                ),
                              ),
                              title: Text(
                                _formatInstanceInfo(instance),
                                style: Theme.of(context).textTheme.bodyMedium,
                              ),
                              trailing: Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  IconButton(
                                    icon: const Icon(Icons.edit, size: 20),
                                    onPressed: () => _editInstance(index),
                                    tooltip: AppLocalizations.of(context).whDocEdit,
                                    color: Theme.of(
                                      context,
                                    ).colorScheme.primary,
                                  ),
                                  IconButton(
                                    icon: const Icon(
                                      Icons.delete_outline,
                                      size: 20,
                                    ),
                                    onPressed: () => _deleteInstance(index),
                                    tooltip: AppLocalizations.of(context).whDocDelete,
                                    color: Theme.of(context).colorScheme.error,
                                  ),
                                ],
                              ),
                            ),
                          );
                        },
                      ),
              ),
            ),
            // Actions
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                border: Border(top: BorderSide(color: Colors.grey.shade300)),
              ),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  TextButton.icon(
                    onPressed: _addInstance,
                    icon: const Icon(Icons.add),
                    label: Text(AppLocalizations.of(context).whDocAddItem),
                  ),
                  Row(
                    children: [
                      TextButton(
                        onPressed: () => Navigator.of(context).pop(),
                        child: Text(AppLocalizations.of(context).whDocCancel),
                      ),
                      const SizedBox(width: 8),
                      FilledButton(
                        onPressed: _instances.isNotEmpty
                            ? () => Navigator.of(context).pop(_instances)
                            : null,
                        child: Text(AppLocalizations.of(context).whDocSave),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
