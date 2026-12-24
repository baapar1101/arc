import 'package:material_ui/material_ui.dart';

import '../../utils/quick_sales_variants.dart';

class QuickSalesVariantPicker extends StatelessWidget {
  const QuickSalesVariantPicker({
    super.key,
    required this.title,
    required this.matches,
  });

  final String title;
  final List<Map<String, dynamic>> matches;

  @override
  Widget build(BuildContext context) => SimpleDialog(
    title: Text(title),
    children: [
      for (final match in matches)
        SimpleDialogOption(
          onPressed: () => Navigator.of(context).pop(match),
          child: Text(
            match['name'] == null
                ? match['variant_title'].toString()
                : quickSaleLookupLabel(match),
          ),
        ),
    ],
  );
}
