import 'package:hesabix_ui/core/api_client.dart';
import 'package:flutter/widgets.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'dart:convert';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:hesabix_ui/models/saved_filter.dart';


AppLocalizations _svcL10n() {
  final loc = ApiClient.currentLocale;
  if (loc != null) return lookupAppLocalizations(loc);
  return lookupAppLocalizations(const Locale('en'));
}

class SavedFiltersService {
  static const String _operatorKeyPrefix = 'operator_tickets_saved_filters_';
  static const String _userKeyPrefix = 'user_tickets_saved_filters_';

  /// Get all saved filters for operator tickets
  static Future<List<SavedFilter>> getSavedFilters({bool isOperator = true}) async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final keyPrefix = isOperator ? _operatorKeyPrefix : _userKeyPrefix;
      final key = '${keyPrefix}list';
      final jsonString = prefs.getString(key);

      if (jsonString == null) return [];

      final List<dynamic> jsonList = jsonDecode(jsonString) as List<dynamic>;
      return jsonList.map((json) => SavedFilter.fromJson(json as Map<String, dynamic>)).toList();
    } catch (e) {
      return [];
    }
  }

  /// Save a filter
  static Future<void> saveFilter(SavedFilter filter, {bool isOperator = true}) async {
    try {
      final filters = await getSavedFilters(isOperator: isOperator);
      
      // Check if filter with same name exists, replace it
      final index = filters.indexWhere((f) => f.name == filter.name);
      if (index >= 0) {
        filters[index] = filter;
      } else {
        filters.add(filter);
      }

      final prefs = await SharedPreferences.getInstance();
      final keyPrefix = isOperator ? _operatorKeyPrefix : _userKeyPrefix;
      final key = '${keyPrefix}list';
      final jsonString = jsonEncode(filters.map((f) => f.toJson()).toList());
      await prefs.setString(key, jsonString);
    } catch (e) {
      // Handle error silently
    }
  }

  /// Delete a saved filter
  static Future<void> deleteFilter(String filterName, {bool isOperator = true}) async {
    try {
      final filters = await getSavedFilters(isOperator: isOperator);
      filters.removeWhere((f) => f.name == filterName);

      final prefs = await SharedPreferences.getInstance();
      final keyPrefix = isOperator ? _operatorKeyPrefix : _userKeyPrefix;
      final key = '${keyPrefix}list';
      if (filters.isEmpty) {
        await prefs.remove(key);
      } else {
        final jsonString = jsonEncode(filters.map((f) => f.toJson()).toList());
        await prefs.setString(key, jsonString);
      }
    } catch (e) {
      // Handle error silently
    }
  }

  /// Get default filters
  static List<SavedFilter> getDefaultFilters(int? currentUserId) {
    return [
      SavedFilter(
        name: _svcL10n().savFltMyTickets,
        filters: currentUserId != null
            ? {'assigned_operator_id': currentUserId}
            : {},
      ),
      SavedFilter(
        name: _svcL10n().savFltUnassignedTickets,
        filters: {'assigned_operator_id': null},
      ),
      SavedFilter(
        name: _svcL10n().savFltHighPriority,
        filters: {'priority.name': ['بالا', 'فوری']},
      ),
      SavedFilter(
        name: _svcL10n().savFltOpenTickets,
        filters: {'status.name': ['باز']},
      ),
    ];
  }
}




