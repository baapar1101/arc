import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/widgets/ai/ai_chat_file_chips.dart';

void main() {
  test('chat files are read from assistant function results', () {
    final files = chatFilesFromResults({
      '_chat_files': [
        {'id': 4, 'filename': 'customers.csv', 'mime_type': 'text/csv'},
      ],
    });
    expect(files, hasLength(1));
    expect(files.first['filename'], 'customers.csv');
    expect(chatFilesFromResults({'search_persons': {}}), isEmpty);
  });

  testWidgets('generated files show a download button', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: AIChatFileChips(
            files: const [
              {'id': 4, 'filename': 'customers.csv', 'mime_type': 'text/csv'},
            ],
            onDownload: (_) async => [1, 2, 3],
          ),
        ),
      ),
    );
    expect(find.textContaining('customers.csv'), findsOneWidget);
    expect(find.byIcon(Icons.download_outlined), findsOneWidget);
  });
}
