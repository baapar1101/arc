import 'studio_appearance.dart';

class StudioScope {
  const StudioScope(this.id, this.module, this.subtype, this.label);

  factory StudioScope.fromJson(
    Map<String, dynamic> json, {
    required bool persian,
  }) => StudioScope(
    json['scope_id'] as String,
    json['module_key'] as String,
    json['subtype'] as String?,
    json[persian ? 'label_fa' : 'label_en'] as String,
  );

  final String id;
  final String module;
  final String? subtype;
  final String label;
}

class StudioField {
  const StudioField(
    this.path,
    this.group, {
    this.collection,
    this.isImage = false,
    this.kind,
    this.titleFa,
    this.titleEn,
    this.descriptionFa,
    this.descriptionEn,
    this.groupFa,
    this.groupEn,
    this.insertable = true,
  });

  final String path;
  final String group;
  final String? collection;
  final bool isImage;
  final StudioValueKind? kind;
  final String? titleFa,
      titleEn,
      descriptionFa,
      descriptionEn,
      groupFa,
      groupEn;
  final bool insertable;

  String get id => collection == null ? path : '$collection[].$path';

  String? title(bool persian) => persian ? titleFa : titleEn;
  String? description(bool persian) => persian ? descriptionFa : descriptionEn;
  String? groupLabel(bool persian) => persian ? groupFa : groupEn;
}

class StudioCatalog {
  StudioCatalog._(this.context, this.fields);

  factory StudioCatalog.fromSchema(Map<String, dynamic> schema) {
    final context = Map<String, dynamic>.from(
      schema['sample_context'] as Map? ?? const {},
    );
    final fields = <String, StudioField>{};
    final allowedPath = RegExp(r'^[A-Za-z_]\w*(\.[A-Za-z_]\w*)*$');
    final definitions = schema['studio_fields'];
    final hasDefinitions = definitions is List;
    if (hasDefinitions) {
      for (final entry in definitions.whereType<Map>()) {
        final path = entry['path'];
        final collection = entry['collection'];
        final group = entry['group'];
        if (path is! String ||
            !allowedPath.hasMatch(path) ||
            group is! String) {
          continue;
        }
        if (collection != null &&
            (collection is! String || !allowedPath.hasMatch(collection))) {
          continue;
        }
        final image = entry['type'] == 'image';
        final kind = StudioValueKind.values
            .where((kind) => kind.name == entry['type'])
            .firstOrNull;
        if ((image && collection != null) || (!image && kind == null)) continue;
        final field = StudioField(
          path,
          group,
          collection: collection as String?,
          isImage: image,
          kind: kind,
          titleFa: entry['title_fa'] as String?,
          titleEn: entry['title_en'] as String?,
          descriptionFa: entry['description_fa'] as String?,
          descriptionEn: entry['description_en'] as String?,
          groupFa: entry['group_fa'] as String?,
          groupEn: entry['group_en'] as String?,
        );
        if (field.id == entry['id']) fields.putIfAbsent(field.id, () => field);
      }
    }
    final names = <String>{};
    for (final entry in schema['keys'] as List? ?? const []) {
      if (entry is Map && entry['name'] is String) {
        final name = entry['name'] as String;
        if (allowedPath.hasMatch(name)) names.add(name);
      }
    }
    if (names.contains('business_logo_data_uri') &&
        studioImage(context['business_logo_data_uri']) == null) {
      context['business_logo_data_uri'] = _demoLogo;
    }

    // Keep old draft bindings readable. When the explicit contract is present,
    // sample-only fields are retained for existing designs, outside the picker.
    void collectLegacy(String path, Object? value, {String? collection}) {
      if (!allowedPath.hasMatch(path)) return;
      if (value is Map) {
        for (final entry in value.entries) {
          collectLegacy(
            '$path.${entry.key}',
            entry.value,
            collection: collection,
          );
        }
      } else if (value is List) {
        if (collection != null) return;
        for (final row in value.whereType<Map>()) {
          for (final entry in row.entries) {
            collectLegacy(entry.key.toString(), entry.value, collection: path);
          }
        }
      } else {
        final group = collection ?? path.split('.').first;
        final field = StudioField(
          path,
          group == path ? '' : group,
          collection: collection,
          isImage: studioImage(value) != null || path.endsWith('_data_uri'),
          insertable: !hasDefinitions,
        );
        fields.putIfAbsent(field.id, () => field);
      }
    }

    for (final name in names) {
      collectLegacy(name, studioValue(context, name));
    }
    return StudioCatalog._(Map.unmodifiable(context), Map.unmodifiable(fields));
  }

  final Map<String, dynamic> context;
  final Map<String, StudioField> fields;
  Iterable<StudioField> get insertableFields =>
      fields.values.where((field) => field.insertable);

  Object? value(String id, [Map? row]) {
    final field = fields[id];
    return studioValue(row ?? context, field?.path ?? id);
  }

  StudioValueKind valueKind(String id) {
    final field = fields[id];
    final kind = field?.kind;
    if (kind != null) return kind;
    final example = field?.collection == null
        ? value(id)
        : rows(field!.collection!)
              .map((row) => value(id, row))
              .where((value) => value != null)
              .firstOrNull;
    if (example is num) return StudioValueKind.number;
    if (example is bool) return StudioValueKind.boolean;
    if (example is String &&
        RegExp(r'^\d{4}[-/]\d{1,2}[-/]\d{1,2}$').hasMatch(example)) {
      return StudioValueKind.date;
    }
    return StudioValueKind.text;
  }

  String display(String id, StudioValueFormat? format, [Map? row]) {
    final data = value(id, row);
    if (format == null) return data?.toString() ?? '—';
    final currency =
        row?['currency_symbol'] ??
        row?['currency_code'] ??
        studioValue(context, 'invoice.currency_symbol') ??
        studioValue(context, 'invoice.currency_code') ??
        context['currency_symbol'] ??
        context['currency_code'];
    return format.display(
      data,
      recordCurrency: currency is String ? currency : null,
    );
  }

  String resolveText(String text) =>
      text.replaceAllMapped(studioTokens, (match) {
        final field = fields[match[1]];
        if (field == null || field.collection != null || field.isImage) {
          return match[0]!;
        }
        return studioValue(context, field.path)?.toString() ?? '—';
      });

  String? image(String path) => fields[path]?.isImage == true
      ? studioImage(studioValue(context, path))
      : null;

  Iterable<Map> rows(String collection) {
    final value = studioValue(context, collection);
    return value is List ? value.whereType<Map>() : const [];
  }

  String cell(String fieldId, Map row) {
    final field = fields[fieldId];
    return field == null
        ? '—'
        : studioValue(row, field.path)?.toString() ?? '—';
  }
}

Object? studioValue(Map data, String path) {
  Object? cursor = data;
  for (final part in path.split('.')) {
    if (cursor is! Map) return null;
    cursor = cursor[part];
  }
  return cursor;
}

String? studioImage(Object? value) {
  if (value is! String ||
      value.length > 700000 ||
      !RegExp(
        r'^data:image/(?:png|jpeg|webp);base64,(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$',
      ).hasMatch(value)) {
    return null;
  }
  return value;
}

// A synthetic mark used only when the server's sample logo field is empty.
const _demoLogo =
    'data:image/png;base64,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';
