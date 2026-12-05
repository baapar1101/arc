import 'package:flutter/widgets.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';

import '../core/date_utils.dart';

AppLocalizations _trL10n() {
  final loc = ApiClient.currentLocale;
  if (loc != null) return lookupAppLocalizations(loc);
  return lookupAppLocalizations(const Locale('en'));
}

/// مدل سند انتقال
class TransferDocument {
  final int id;
  final String code;
  final DateTime documentDate;
  final DateTime registeredAt;
  final double totalAmount;
  final String? currencyCode;
  final String? createdByName;
  final String? description;
  final String? sourceType;
  final String? sourceName;
  final String? destinationType;
  final String? destinationName;
  final int? projectId;
  final String? projectName;

  TransferDocument({
    required this.id,
    required this.code,
    required this.documentDate,
    required this.registeredAt,
    required this.totalAmount,
    this.currencyCode,
    this.createdByName,
    this.description,
    this.sourceType,
    this.sourceName,
    this.destinationType,
    this.destinationName,
    this.projectId,
    this.projectName,
  });

  factory TransferDocument.fromJson(Map<String, dynamic> json) {
    return TransferDocument(
      id: json['id'] as int,
      code: (json['code'] ?? '').toString(),
      documentDate: HesabixDateUtils.parseApiDate(
            json['document_date'],
            rawValue: json['document_date_raw'],
          ) ??
          DateTime.now(),
      registeredAt: HesabixDateUtils.parseApiDate(
            json['registered_at'],
            rawValue: json['registered_at_raw'],
          ) ??
          DateTime.now(),
      totalAmount: (json['total_amount'] as num?)?.toDouble() ?? 0,
      currencyCode: json['currency_code']?.toString(),
      createdByName: (json['created_by_name'] ?? '') as String?,
      description: (json['description'] ?? '') as String?,
      sourceType: (json['source_type'] ?? '') as String?,
      sourceName: (json['source_name'] ?? '') as String?,
      destinationType: (json['destination_type'] ?? '') as String?,
      destinationName: (json['destination_name'] ?? '') as String?,
      projectId: json['project_id'] as int?,
      projectName: json['project_name']?.toString(),
    );
  }

  String get documentTypeName => _trL10n().transfer;
}


