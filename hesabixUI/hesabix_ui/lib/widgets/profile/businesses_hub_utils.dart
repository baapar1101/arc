import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';

/// رنگ آواتار پایدار از روی نام کسب‌وکار.
Color businessAvatarColor(String name, ColorScheme scheme) {
  if (name.trim().isEmpty) return scheme.primary;
  const hues = [215.0, 168.0, 278.0, 28.0, 338.0, 128.0, 48.0, 190.0];
  final index = name.hashCode.abs() % hues.length;
  return HSLColor.fromAHSL(1, hues[index], 0.52, 0.48).toColor();
}

String businessAvatarInitial(String name) {
  final trimmed = name.trim();
  if (trimmed.isEmpty) return '?';
  return trimmed[0].toUpperCase();
}

String translateBusinessType(String type, AppLocalizations l10n) {
  switch (type) {
    case AppLocalizations.of(context).company:
      return l10n.company;
    case AppLocalizations.of(context).shop:
      return l10n.shop;
    case AppLocalizations.of(context).store:
      return l10n.store;
    case AppLocalizations.of(context).union:
      return l10n.union;
    case AppLocalizations.of(context).club:
      return l10n.club;
    case AppLocalizations.of(context).institute:
      return l10n.institute;
    case AppLocalizations.of(context).individual:
      return l10n.individual;
    default:
      return type;
  }
}

String translateBusinessField(String field, AppLocalizations l10n) {
  switch (field) {
    case AppLocalizations.of(context).manufacturing:
      return l10n.manufacturing;
    case AppLocalizations.of(context).trading:
      return l10n.trading;
    case AppLocalizations.of(context).service:
      return l10n.service;
    case AppLocalizations.of(context).other:
      return l10n.other;
    default:
      return field;
  }
}

bool businessBlocksAccess(bool isDeleted, bool isDeletionPending) =>
    isDeleted || isDeletionPending;
