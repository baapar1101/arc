import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:intl/intl.dart';
import 'package:data_table_2/data_table_2.dart';
import 'package:hesabix_ui/core/date_utils.dart';
import '../data_table_config.dart';

/// Utility functions for data table
class DataTableUtils {
  /// Calculates a safe [DataTable2.minWidth] when every rendered column uses
  /// [DataColumn2.fixedWidth].
  ///
  /// DataTable2 removes the horizontal margins before asserting that the
  /// available width is *strictly* greater than the sum of fixed widths. The
  /// extra logical pixel keeps the calculation on the valid side of that
  /// strict inequality.
  static double getFixedColumnsMinTableWidth(
    Iterable<DataColumn2> columns, {
    required double horizontalMargin,
  }) {
    var totalFixedWidth = 0.0;
    for (final column in columns) {
      totalFixedWidth += column.fixedWidth ?? 0.0;
    }

    const strictInequalitySlack = 1.0;
    return totalFixedWidth + (horizontalMargin * 2) + strictInequalitySlack;
  }

  /// Format text with ellipsis if needed
  static String formatText(String text, {int? maxLength}) {
    if (maxLength != null && text.length > maxLength) {
      return '${text.substring(0, maxLength)}...';
    }
    return text;
  }

  /// Format number with thousand separators
  static String formatNumber(dynamic value, {int? decimalPlaces, String? prefix, String? suffix}) {
    if (value == null) return '';
    
    final number = value is num ? value : double.tryParse(value.toString()) ?? 0;
    // Determine effective decimal digits:
    // - If decimalPlaces provided and fractional part is effectively zero -> hide decimals
    // - Otherwise use provided decimalPlaces (or 0 by default)
    int effectiveDecimalDigits = decimalPlaces ?? 0;
    if (decimalPlaces != null && decimalPlaces > 0) {
      final fixed = number.toStringAsFixed(decimalPlaces);
      final parts = fixed.split('.');
      if (parts.length == 2) {
        final fractional = parts[1];
        final isAllZeros = fractional.replaceAll('0', '').isEmpty;
        if (isAllZeros) {
          effectiveDecimalDigits = 0;
        }
      }
    }

    final formatter = NumberFormat.currency(
      symbol: '',
      decimalDigits: effectiveDecimalDigits,
    );
    
    final formatted = formatter.format(number);
    return '${prefix ?? ''}$formatted${suffix ?? ''}';
  }

  /// Format date based on locale and format
  static String formatDate(
    dynamic value, {
    String? format,
    bool isJalali = false,
    bool showTime = false,
    dynamic rawValue,
  }) {
    if (value == null && rawValue == null) return '';

    final parsed = HesabixDateUtils.parseApiDate(value, rawValue: rawValue);
    if (parsed != null) {
      if (showTime) {
        return HesabixDateUtils.formatDateTime(parsed, isJalali);
      }
      if (!isJalali && format != null && format.isNotEmpty) {
        return DateFormat(format).format(parsed.toLocal());
      }
      return HesabixDateUtils.formatForDisplay(parsed, isJalali);
    }

    if (value is Map<String, dynamic>) {
      // Handle formatted date objects from backend
      if (value.containsKey('date_only')) {
        return value['date_only'].toString();
      } else if (value.containsKey('formatted')) {
        return value['formatted'].toString();
      }
      return value.toString();
    }

    return HesabixDateUtils.formatApiDateForDisplay(
      value,
      isJalali,
      rawValue: rawValue,
      fallback: value?.toString() ?? '',
    );
  }

  /// Get column width as double
  static double getColumnWidth(ColumnWidth width) {
    switch (width) {
      case ColumnWidth.small:
        return 100.0;
      case ColumnWidth.medium:
        return 150.0;
      case ColumnWidth.large:
        return 200.0;
      case ColumnWidth.extraLarge:
        return 300.0;
    }
  }

  /// Get column size for DataTable2
  static ColumnSize getColumnSize(ColumnWidth width) {
    switch (width) {
      case ColumnWidth.small:
        return ColumnSize.S;
      case ColumnWidth.medium:
        return ColumnSize.M;
      case ColumnWidth.large:
        return ColumnSize.L;
      case ColumnWidth.extraLarge:
        return ColumnSize.L;
    }
  }

  /// Get search operator label
  static String getSearchOperatorLabel(String operator) {
    switch (operator) {
      case '*':
        return AppLocalizations.of(context).contains;
      case '*?':
        return AppLocalizations.of(context).startsWith;
      case '?*':
        return AppLocalizations.of(context).endsWith;
      case '=':
        return AppLocalizations.of(context).exactMatch;
      default:
        return operator;
    }
  }

  /// Get search operator label in English
  static String getSearchOperatorLabelEn(String operator) {
    switch (operator) {
      case '*':
        return 'Contains';
      case '*?':
        return 'Starts With';
      case '?*':
        return 'Ends With';
      case '=':
        return 'Exact Match';
      default:
        return operator;
    }
  }

  /// Validate search value
  static bool isValidSearchValue(String value) {
    return value.trim().isNotEmpty;
  }

  /// Get default empty state message
  static String getDefaultEmptyMessage() {
    return AppLocalizations.of(context).noDataFound;
  }

  /// Get default loading message
  static String getDefaultLoadingMessage() {
    return AppLocalizations.of(context).loading;
  }

  /// Get default error message
  static String getDefaultErrorMessage() {
    return AppLocalizations.of(context).dataLoadingError;
  }

  /// Create filter item for date range
  static List<FilterItem> createDateRangeFilters(
    String field,
    DateTime startDate,
    DateTime endDate,
  ) {
    final start = DateTime(startDate.year, startDate.month, startDate.day);
    final endExclusive = DateTime(endDate.year, endDate.month, endDate.day)
        .add(const Duration(days: 1));
    
    return [
      FilterItem(
        property: field,
        operator: '>=',
        value: start.toIso8601String(),
      ),
      FilterItem(
        property: field,
        operator: '<',
        value: endExclusive.toIso8601String(),
      ),
    ];
  }

  /// Create filter item for column search
  static FilterItem createColumnFilter(
    String field,
    String value,
    String operator,
  ) {
    return FilterItem(
      property: field,
      operator: operator,
      value: value,
    );
  }

  /// Create filter item for multi-select
  static FilterItem createMultiSelectFilter(
    String field,
    List<String> values,
  ) {
    return FilterItem(
      property: field,
      operator: 'in',
      value: values,
    );
  }

  /// Create filter item for date range
  static List<FilterItem> createDateRangeFilter(
    String field,
    DateTime startDate,
    DateTime endDate,
  ) {
    final start = DateTime(startDate.year, startDate.month, startDate.day);
    final endExclusive = DateTime(endDate.year, endDate.month, endDate.day)
        .add(const Duration(days: 1));
    
    return [
      FilterItem(
        property: field,
        operator: '>=',
        value: start.toIso8601String(),
      ),
      FilterItem(
        property: field,
        operator: '<',
        value: endExclusive.toIso8601String(),
      ),
    ];
  }

  /// Get column label by key
  static String getColumnLabel(String key, List<DataTableColumn> columns) {
    final column = columns.firstWhere(
      (col) => col.key == key,
      orElse: () => TextColumn(key, key),
    );
    return column.label;
  }

  /// Get column filter type
  static ColumnFilterType? getColumnFilterType(String key, List<DataTableColumn> columns) {
    final column = columns.firstWhere(
      (col) => col.key == key,
      orElse: () => TextColumn(key, key),
    );
    return column.filterType;
  }

  /// Get column filter options
  static List<FilterOption>? getColumnFilterOptions(String key, List<DataTableColumn> columns) {
    final column = columns.firstWhere(
      (col) => col.key == key,
      orElse: () => TextColumn(key, key),
    );
    return column.filterOptions;
  }

  /// Check if column has date range filter
  static bool isDateRangeFilter(String key, List<DataTableColumn> columns) {
    return getColumnFilterType(key, columns) == ColumnFilterType.dateRange;
  }

  /// Check if column has multi-select filter
  static bool isMultiSelectFilter(String key, List<DataTableColumn> columns) {
    return getColumnFilterType(key, columns) == ColumnFilterType.multiSelect;
  }

  /// Check if column is searchable
  static bool isColumnSearchable(String key, List<DataTableColumn> columns) {
    final column = columns.firstWhere(
      (col) => col.key == key,
      orElse: () => TextColumn(key, key, searchable: false),
    );
    return column.searchable;
  }

  /// Check if column is sortable
  static bool isColumnSortable(String key, List<DataTableColumn> columns) {
    final column = columns.firstWhere(
      (col) => col.key == key,
      orElse: () => TextColumn(key, key, sortable: false),
    );
    return column.sortable;
  }

  /// Get cell value from item
  static dynamic getCellValue(dynamic item, String key) {
    if (item is Map<String, dynamic>) {
      // Handle nested properties like 'priority.name' or 'status.name'
      if (key.contains('.')) {
        final parts = key.split('.');
        dynamic current = item;
        
        for (final part in parts) {
          if (current is Map<String, dynamic> && current.containsKey(part)) {
            current = current[part];
          } else {
            return null;
          }
        }
        return current;
      }
      
      return item[key];
    }
    // For custom objects, try to access property using reflection
    // This is a simplified version - in real implementation you might need
    // to use reflection or have a more sophisticated approach
    return null;
  }

  /// Format cell value based on column type
  static String formatCellValue(
    dynamic value,
    DataTableColumn column, {
    bool isJalali = false,
    dynamic rawValue,
  }) {
    if (value == null && rawValue == null) return '';
    
    if (column is TextColumn) {
      if (column.formatter != null) {
        return column.formatter!(value) ?? '';
      }
      return value.toString();
    } else if (column is NumberColumn) {
      if (column.formatter != null) {
        return column.formatter!(value) ?? '';
      }
      return formatNumber(
        value,
        decimalPlaces: column.decimalPlaces,
        prefix: column.prefix,
        suffix: column.suffix,
      );
    } else if (column is DateColumn) {
      if (column.formatter != null) {
        return column.formatter!(value) ?? '';
      }
      return formatDate(
        value,
        format: column.dateFormat,
        showTime: column.showTime,
        isJalali: isJalali,
        rawValue: rawValue,
      );
    }
    
    return value.toString();
  }
}
