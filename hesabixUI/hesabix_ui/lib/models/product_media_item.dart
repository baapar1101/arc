class ProductMediaItem {
  final String fileId;
  final bool isPrimary;
  final List<String> channels;

  const ProductMediaItem({
    required this.fileId,
    this.isPrimary = false,
    this.channels = const ['catalog', 'woocommerce', 'basalam'],
  });

  ProductMediaItem copyWith({
    bool? isPrimary,
    List<String>? channels,
  }) {
    return ProductMediaItem(
      fileId: fileId,
      isPrimary: isPrimary ?? this.isPrimary,
      channels: channels ?? this.channels,
    );
  }

  Map<String, dynamic> toJson() => {
        'file_id': fileId,
        'is_primary': isPrimary,
        'channels': channels,
      };

  factory ProductMediaItem.fromJson(Map<String, dynamic> json) {
    final rawChannels = json['channels'];
    final channels = rawChannels is List
        ? rawChannels.map((e) => e.toString()).where((e) => e.isNotEmpty).toList()
        : const ['catalog', 'woocommerce', 'basalam'];
    return ProductMediaItem(
      fileId: (json['file_id'] ?? '').toString(),
      isPrimary: json['is_primary'] == true,
      channels: channels,
    );
  }

  static List<ProductMediaItem> fromProduct(Map<String, dynamic> product) {
    final raw = product['product_media'];
    if (raw is List && raw.isNotEmpty) {
      final items = raw
          .whereType<Map>()
          .map((e) => ProductMediaItem.fromJson(Map<String, dynamic>.from(e)))
          .where((e) => e.fileId.isNotEmpty)
          .toList();
      if (items.isNotEmpty) {
        if (!items.any((e) => e.isPrimary)) {
          items[0] = items[0].copyWith(isPrimary: true);
        }
        return items;
      }
    }
    final items = <ProductMediaItem>[];
    final primary = product['image_file_id']?.toString();
    if (primary != null && primary.isNotEmpty) {
      items.add(ProductMediaItem(fileId: primary, isPrimary: true));
    }
    final gallery = product['catalog_gallery_file_ids'];
    if (gallery is List) {
      for (final id in gallery) {
        final fileId = id.toString();
        if (fileId.isEmpty || items.any((e) => e.fileId == fileId)) continue;
        items.add(ProductMediaItem(fileId: fileId, channels: const ['catalog']));
      }
    }
    return items;
  }
}
