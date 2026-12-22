import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/models/product_media_item.dart';

void main() {
  test('legacy product photo becomes the main image for every channel', () {
    final items = ProductMediaItem.fromProduct({
      'image_file_id': 'main',
      'catalog_gallery_file_ids': ['extra'],
    });
    expect(items, hasLength(2));
    expect(items.first.isPrimary, isTrue);
    expect(items.first.channels, containsAll(['catalog', 'woocommerce', 'basalam']));
    expect(items.last.channels, ['catalog']);
  });

  test('saved product media keeps channel choices', () {
    final items = ProductMediaItem.fromProduct({
      'product_media': [
        {'file_id': 'a', 'is_primary': true, 'channels': ['woocommerce']},
      ],
    });
    expect(items.single.channels, ['woocommerce']);
  });
}
