import 'package:material_ui/material_ui.dart';
import 'package:flutter_markdown_plus/flutter_markdown_plus.dart';
import 'package:url_launcher/url_launcher.dart';

/// Lightweight markdown for ticket bubbles: bold, lists, code, and tappable links.
class SupportMessageMarkdown extends StatelessWidget {
  final String data;
  final Color textColor;
  final Color? codeBackground;
  final bool selectable;

  const SupportMessageMarkdown({
    super.key,
    required this.data,
    required this.textColor,
    this.codeBackground,
    this.selectable = true,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final body = theme.textTheme.bodyMedium?.copyWith(
      color: textColor,
      height: 1.45,
      fontSize: 14,
    );
    return MarkdownBody(
      data: data,
      selectable: selectable,
      styleSheet: MarkdownStyleSheet(
        p: body,
        pPadding: const EdgeInsets.only(bottom: 4),
        strong: TextStyle(color: textColor, fontWeight: FontWeight.w700),
        em: TextStyle(color: textColor, fontStyle: FontStyle.italic),
        listBullet: body,
        a: TextStyle(
          color: textColor,
          decoration: TextDecoration.underline,
          fontWeight: FontWeight.w600,
        ),
        code: theme.textTheme.bodySmall?.copyWith(
          color: textColor,
          fontFamily: 'monospace',
          backgroundColor: codeBackground,
        ),
        codeblockPadding: const EdgeInsets.all(8),
        codeblockDecoration: BoxDecoration(
          color: codeBackground ?? textColor.withValues(alpha: 0.08),
          borderRadius: BorderRadius.circular(8),
        ),
        blockquote: body,
        h1: theme.textTheme.titleMedium?.copyWith(color: textColor, fontWeight: FontWeight.w700),
        h2: theme.textTheme.titleSmall?.copyWith(color: textColor, fontWeight: FontWeight.w700),
        h3: theme.textTheme.bodyLarge?.copyWith(color: textColor, fontWeight: FontWeight.w700),
      ),
      onTapLink: (text, href, title) => _openLink(href ?? text),
    );
  }

  static Future<void> _openLink(String raw) async {
    final trimmed = raw.trim();
    if (trimmed.isEmpty) return;
    final uri = Uri.tryParse(trimmed);
    if (uri == null) return;
    if (uri.scheme != 'http' && uri.scheme != 'https' && uri.scheme != 'mailto') {
      return;
    }
    if (await canLaunchUrl(uri)) {
      await launchUrl(uri, mode: LaunchMode.externalApplication);
    }
  }
}
