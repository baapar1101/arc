import 'package:flutter/widgets.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';

import '../core/api_client.dart';
import '../core/date_utils.dart';

AppLocalizations _dateL10n() {
  final loc = ApiClient.currentLocale;
  if (loc != null) return lookupAppLocalizations(loc);
  return lookupAppLocalizations(const Locale('en'));
}

/// Utility functions for formatting dates from server responses
class DateFormatters {
  /// Format date from server response
  /// Handles both string dates and formatted date objects
  /// Supports user's calendar preference (Jalali/Gregorian)
  static String formatServerDate(dynamic dateData) {
    if (dateData == null) return '-';
    
    // Get calendar controller to check user's calendar preference
    final calendarController = ApiClient.getCalendarController();
    final isJalali = calendarController?.isJalali ?? false;
    
    // If it's a Map (formatted object), extract the formatted field
    if (dateData is Map<String, dynamic>) {
      final formatted = dateData['formatted'];
      if (formatted != null) return formatted.toString();
      
      // Fallback to date_only if formatted is not available
      final dateOnly = dateData['date_only'];
      if (dateOnly != null) return dateOnly.toString();
    }
    
    // If it's a string, try to parse it as ISO date and format based on calendar
    if (dateData is String) {
      try {
        // Try to parse ISO format date
        DateTime? parsedDate;
        if (dateData.contains('T') || dateData.contains(' ')) {
          // ISO format with time: 2024-01-15T10:30:00 or 2024-01-15 10:30:00
          final normalized = dateData.replaceAll(' ', 'T');
          if (normalized.endsWith('Z')) {
            parsedDate = DateTime.parse(normalized.substring(0, normalized.length - 1) + '+00:00').toLocal();
          } else if (!normalized.contains('+') && !normalized.contains('-', 10)) {
            // No timezone info, assume UTC
            parsedDate = DateTime.parse(normalized + 'Z').toLocal();
          } else {
            parsedDate = DateTime.parse(normalized).toLocal();
          }
        } else {
          // Date only: 2024-01-15
          parsedDate = DateTime.parse(dateData).toLocal();
        }
        
        if (parsedDate != null) {
          return HesabixDateUtils.formatForDisplay(parsedDate, isJalali);
        }
      } catch (e) {
        // If parsing fails, return the original string
        return dateData;
      }
    }
    
    return dateData.toString();
  }

  /// Format date with time from server response
  /// Returns formatted string with time if available, otherwise just date
  /// Supports user's calendar preference (Jalali/Gregorian)
  static String formatServerDateTime(dynamic dateData) {
    if (dateData == null) return '-';
    
    // Get calendar controller to check user's calendar preference
    final calendarController = ApiClient.getCalendarController();
    final isJalali = calendarController?.isJalali ?? false;
    
    // If it's a Map (formatted object), extract the formatted field
    if (dateData is Map<String, dynamic>) {
      final formatted = dateData['formatted'];
      if (formatted != null) return formatted.toString();
      
      // Try to construct date with time
      final dateOnly = dateData['date_only'];
      final timeOnly = dateData['time_only'];
      if (dateOnly != null && timeOnly != null) {
        return '$dateOnly $timeOnly';
      } else if (dateOnly != null) {
        return dateOnly.toString();
      }
    }
    
    // If it's a string, try to parse it as ISO datetime and format based on calendar
    if (dateData is String) {
      final trimmed = dateData.trim();
      if (trimmed.isEmpty) return '-';
      // رشتهٔ جلالی از API (قبلاً localize شده) — بدون تبدیل مجدد
      if (RegExp(r'^\d{4}/').hasMatch(trimmed)) {
        return trimmed;
      }
      try {
        DateTime? parsedDate;
        if (trimmed.contains('T') || trimmed.contains(' ')) {
          final normalized = trimmed.replaceAll(' ', 'T');
          if (normalized.endsWith('Z')) {
            parsedDate = DateTime.parse(normalized).toLocal();
          } else if (normalized.contains('+') || normalized.contains('-', 10)) {
            parsedDate = DateTime.parse(normalized).toLocal();
          } else {
            // بدون offset: ساعت دیوار از API (قبلاً localize شده) — تبدیل UTC مجدد نکن
            parsedDate = DateTime.parse(normalized);
          }
        } else {
          parsedDate = DateTime.parse(trimmed);
        }

        if (parsedDate != null) {
          return HesabixDateUtils.formatDateTime(parsedDate, isJalali);
        }
      } catch (e) {
        return trimmed;
      }
    }
    
    return dateData.toString();
  }

  /// زمان نسبی برای چند روز اخیر؛ برای قدیمی‌تر از [relativeDaysThreshold] روز، تاریخ و زمان با تقویم انتخاب‌شده کاربر (شمسی/میلادی).
  static String formatRelativeOrAbsoluteDateTime(String? dateString, {int relativeDaysThreshold = 7}) {
    if (dateString == null || dateString.isEmpty) return '-';

    if (RegExp(r'^\d{4}/').hasMatch(dateString.trim())) {
      return dateString;
    }

    late final DateTime date;
    try {
      if (dateString.contains('T') || dateString.contains(' ')) {
        final normalized = dateString.replaceAll(' ', 'T');
        if (normalized.endsWith('Z')) {
          date = DateTime.parse(normalized).toLocal();
        } else if (!normalized.contains('+') && !normalized.contains('-', 10)) {
          date = DateTime.parse(normalized);
        } else {
          date = DateTime.parse(normalized).toLocal();
        }
      } else {
        date = DateTime.parse(dateString);
      }
    } catch (_) {
      return dateString;
    }

    final now = DateTime.now();
    final difference = now.difference(date);

    if (difference.inDays == 0) {
      if (difference.inHours == 0) {
        if (difference.inMinutes == 0) {
          return _dateL10n().justNow;
        }
        return _dateL10n().minutesAgo(difference.inMinutes);
      }
      return _dateL10n().hoursAgo(difference.inHours);
    }
    if (difference.inDays == 1) {
      return _dateL10n().sessionsYesterday;
    }
    if (difference.inDays < relativeDaysThreshold) {
      return _dateL10n().daysAgo(difference.inDays);
    }

    final isJalali = ApiClient.getCalendarController()?.isJalali ?? false;
    return HesabixDateUtils.formatDateTime(date, isJalali);
  }

  /// Format date only (without time) from server response
  /// Supports user's calendar preference (Jalali/Gregorian)
  static String formatServerDateOnly(dynamic dateData) {
    if (dateData == null) return '-';
    
    // Get calendar controller to check user's calendar preference
    final calendarController = ApiClient.getCalendarController();
    final isJalali = calendarController?.isJalali ?? false;
    
    // If it's a Map (formatted object), extract the date_only field
    if (dateData is Map<String, dynamic>) {
      final dateOnly = dateData['date_only'];
      if (dateOnly != null) return dateOnly.toString();
      
      // Fallback to formatted if date_only is not available
      final formatted = dateData['formatted'];
      if (formatted != null) return formatted.toString();
    }
    
    // If it's a string, try to parse it as ISO date and format based on calendar
    if (dateData is String) {
      try {
        // Try to parse ISO format date
        DateTime? parsedDate;
        if (dateData.contains('T') || dateData.contains(' ')) {
          // ISO format with time: 2024-01-15T10:30:00 or 2024-01-15 10:30:00
          final normalized = dateData.replaceAll(' ', 'T');
          if (normalized.endsWith('Z')) {
            parsedDate = DateTime.parse(normalized.substring(0, normalized.length - 1) + '+00:00').toLocal();
          } else if (!normalized.contains('+') && !normalized.contains('-', 10)) {
            // No timezone info, assume UTC
            parsedDate = DateTime.parse(normalized + 'Z').toLocal();
          } else {
            parsedDate = DateTime.parse(normalized).toLocal();
          }
        } else {
          // Date only: 2024-01-15
          parsedDate = DateTime.parse(dateData).toLocal();
        }
        
        if (parsedDate != null) {
          return HesabixDateUtils.formatForDisplay(parsedDate, isJalali);
        }
      } catch (e) {
        // If parsing fails, return the original string
        return dateData;
      }
    }
    
    return dateData.toString();
  }
}
