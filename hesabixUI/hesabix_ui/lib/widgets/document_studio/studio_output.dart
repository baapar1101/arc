import 'dart:convert';

import 'package:crypto/crypto.dart';

import 'studio_appearance.dart';
import 'studio_block_html.dart' show studioScreenBreakpoints;
import 'studio_catalog.dart';
import 'studio_document.dart';
import 'studio_html_canvas_script.dart';
import 'studio_paper.dart';
import 'studio_render_style.dart';
import 'studio_style_css.dart';

const studioOutputCss =
    '''
* { box-sizing: border-box; }
html, body { margin: 0; min-height: 100%; }
body { color: #172a33; font: 16px StudioPrint, Tahoma, Arial, sans-serif; }
.studio-paper { display: flex; flex-direction: column; align-items: start; gap: 12px; padding: 18px; }
.studio-node { min-width: 0; overflow-wrap: anywhere; }
.studio-layout { display: flex; }
.studio-row { flex-direction: row; align-items: start; }
.studio-row > .studio-node { flex-basis: 0; }
.studio-column { flex-direction: column; }
.studio-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: start; }
.studio-text { white-space: pre-wrap; }
.studio-image { display: block; max-width: 100%; max-height: 110px; object-fit: contain; }
table { width: 100%; border-collapse: collapse; table-layout: fixed; font: inherit; }
th, td { padding: 5px 8px; border: 1px solid #cdd9dd; text-align: start; vertical-align: top; font-size: ${studioDefaultTableFontSize}px; }
th { background: #e6eff0; }
.studio-header-divider th, .studio-row-divider tbody td { border-bottom: 0; }
.studio-header-divider tbody tr:first-child td, .studio-row-divider tbody tr + tr td { border-top: 0; }
@media print {
  .studio-paper { padding: 0; }
  .studio-print-row { display: table; table-layout: fixed; }
  .studio-print-row-member { display: table-cell; }
}
''';

const _studioScreenCss = '''
.studio-paper { gap: 10px; padding: 32px 38px; }
.studio-node {
  --screen-width: var(--desktop-width);
  --screen-font: var(--desktop-font);
  --screen-gap: var(--desktop-gap);
  --screen-display: var(--desktop-display);
  --screen-axis: var(--desktop-axis);
  --screen-order: var(--desktop-order);
  order: var(--screen-order);
  --screen-basis: var(--desktop-basis);
  width: calc(var(--screen-width) * 1%);
  flex-grow: var(--screen-width);
  font-size: calc(var(--screen-font) * 1px);
  line-height: 1.4;
}
.studio-layout {
  display: var(--screen-display);
  flex-direction: var(--screen-axis);
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: calc(var(--screen-gap) * 1px);
  align-items: flex-start;
}
.studio-layout > .studio-node { flex-basis: var(--screen-basis); }
.studio-node { font-family: var(--text-family), StudioVazirmatn, Tahoma, Arial, sans-serif; }
@media (max-width: 900px) {
  .studio-node {
    --screen-width: var(--tablet-width); --screen-font: var(--tablet-font);
    --screen-gap: var(--tablet-gap); --screen-display: var(--tablet-display);
    --screen-axis: var(--tablet-axis); --screen-order: var(--tablet-order); --screen-basis: var(--tablet-basis);
  }
}
@media (max-width: 520px) {
  .studio-paper { padding: 22px 18px; }
  .studio-node {
    --screen-width: var(--mobile-width); --screen-font: var(--mobile-font);
    --screen-gap: var(--mobile-gap); --screen-display: var(--mobile-display);
    --screen-axis: var(--mobile-axis); --screen-order: var(--mobile-order); --screen-basis: var(--mobile-basis);
  }
}
''';

const studioPdfFonts = '''
@font-face { font-family: StudioPrint; src: url('{{ fa_font_url_regular }}'); }
@font-face { font-family: StudioPrint; src: url('{{ fa_font_url_bold }}'); font-weight: bold; }
''';

// A block flow lets WeasyPrint fragment a long receipt table and repeat its
// header. The ordinary sheet path keeps the existing print layout.
const _studioRollPrintCss = '''
.studio-paper { display: block; }
.studio-paper > .studio-node + .studio-node { margin-block-start: 12px; }
''';

String studioPdfCss(StudioPaper paper, String fonts) =>
    studioPdfFonts +
    fonts +
    studioOutputCss +
    (paper.isRoll ? _studioRollPrintCss : '');

String studioPrintPreview(String output, StudioPaper paper, String fonts) {
  final padding = paper.marginValues
      .map((value) => '${studioMm(value)}mm')
      .join(' ');
  final printStyle =
      '''
$fonts
$studioOutputCss
${paper.isRoll ? _studioRollPrintCss : ''}
.studio-paper { padding: $padding; min-height: ${studioMm(paper.height)}mm; }
.studio-print-row { display: table; table-layout: fixed; }
.studio-print-row-member { display: table-cell; }
''';
  return output.replaceFirst('</head>', '<style>$printStyle</style></head>');
}

final _leadingDoctype = RegExp(
  r'^\s*<!doctype\s+html\s*>',
  caseSensitive: false,
);

// Older exports prefixed their stylesheet with the studio's embedded font
// assets. Leave rendering and stored HTML intact, and omit them in the editor.
final _legacyStudioFonts = RegExp(
  r'<style>(?:@font-face\{font-family:Studio(?:Vazirmatn|Yekan);'
  r'font-weight:(?:400|700);src:url\(data:font/ttf;base64,[A-Za-z0-9+/=]+\)'
  r' format\("truetype"\);\}\s*)+(</style>)?',
);

String studioLegacyHtmlForEditing(String source) => source.replaceAllMapped(
  _legacyStudioFonts,
  (match) => match[1] == null ? '<style>' : '',
);

// Put policy in the first parsed head, before any user markup or resources.
String studioSandboxedHtml(String source) => _sandboxedHtml(source);

final _canvasScript = studioHtmlCanvasScript.replaceAll('\r\n', '\n');
final _canvasScriptHash = base64Encode(
  sha256.convert(utf8.encode(_canvasScript)).bytes,
);

String studioEditableHtml(String source) =>
    _sandboxedHtml(source, editing: true);

String _sandboxedHtml(String source, {bool editing = false}) {
  final scripts = editing ? "'sha256-$_canvasScriptHash'" : "'none'";
  return '<!doctype html><meta http-equiv="Content-Security-Policy" '
      'content="default-src \'none\'; script-src $scripts; style-src \'unsafe-inline\'; '
      'img-src data:; font-src data:; base-uri \'none\'; form-action \'none\'">'
      '<meta name="referrer" content="no-referrer">'
      '${editing ? '<script>$_canvasScript</script>' : ''}'
      '${source.replaceFirst(_leadingDoctype, '')}';
}

// Escaping curly brackets too is important because the PDF endpoint accepts a
// Jinja template. A designer's text and report values must remain literal.
String _escape(String value) => const HtmlEscape()
    .convert(value)
    .replaceAll('{', '&#123;')
    .replaceAll('}', '&#125;');

String studioOutput({
  required StudioSnapshot design,
  required StudioCatalog catalog,
  required bool rtl,
  required String Function(String) fieldLabel,
  required String title,
  required String noImage,
  required String noRows,
  bool browser = false,
  String browserFonts = '',
}) {
  final browserSpacing = StringBuffer();
  if (browser) {
    for (final entry in studioScreenBreakpoints.entries) {
      browserSpacing.write('@media (max-width:${entry.value}px){');
      for (final node in design.nodes.values) {
        final spacing = node.spacing[entry.key];
        if (spacing == null) continue;
        final css = studioEditableCss(spacing.only(studioResponsiveSpacing));
        browserSpacing.write('[data-studio-node="${node.id}"]{');
        for (final property in css.entries) {
          browserSpacing.write('${property.key}:${property.value}!important;');
        }
        browserSpacing.write('}');
      }
      browserSpacing.write('}');
    }
  }
  final out = StringBuffer(
    '<!doctype html><html dir="${rtl ? 'rtl' : 'ltr'}">'
    '<head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
    '<title>${_escape(title)}</title>'
    '${browser ? '<style>$browserFonts$studioOutputCss$_studioScreenCss$browserSpacing</style>' : ''}</head><body><main class="studio-paper">',
  );

  String inlineStyle(String css) =>
      css.isEmpty ? '' : ' style="${_escape(css)}"';

  String text(StudioNode node) {
    final style = node.paint.only(
      StudioPaintKey.values
          .skip(StudioPaintKey.family.index)
          .take(StudioPaintKey.imageFit.index - StudioPaintKey.family.index),
    );
    final rich = StringBuffer();
    final runs = studioRuns(node, catalog).toList();
    final direction =
        style.get<String>(StudioPaintKey.direction) ??
        studioBaseDirection(runs.map((run) => run.text).join());
    for (final run in runs) {
      final css = studioCss(run.style, inline: true, browser: browser);
      rich.write(
        css.isEmpty
            ? _escape(run.text)
            : '<bdi${inlineStyle(css)}>${_escape(run.text)}</bdi>',
      );
    }
    final block = switch (style.get<String>(StudioPaintKey.block)) {
      'heading' => 'h2',
      'paragraph' => 'p',
      'numbered' => 'ol',
      'bulleted' => 'ul',
      _ => 'div',
    };
    final listing = block == 'ol' || block == 'ul';
    final css =
        studioCss(style, browser: browser) +
        (browser || style.values.containsKey(StudioPaintKey.family)
            ? ''
            : 'font-family:${studioFontCss(node.font.name)}, sans-serif;');
    final items = listing
        ? '<li>${rich.toString().replaceAll('\n', '</li><li>')}</li>'
        : rich.toString();
    final dir = direction == null
        ? ''
        : ' dir="${direction == 'rtl' ? 'rtl' : 'ltr'}"';
    return '<$block class="studio-text"$dir${inlineStyle('margin:0;$css')}>$items</$block>';
  }

  void table(StudioNode node) {
    if (node.columns.isEmpty) {
      out.write(_escape(noRows));
      return;
    }
    final style = node.paint;
    final auto = style.get<String>(StudioPaintKey.tableLayout) == 'auto';
    final separated = style.get<bool>(StudioPaintKey.collapse) == false;
    final dividers = [
      if (!node.table.local('header-divider').isEmpty) 'studio-header-divider',
      if (!node.table.local('row-divider').isEmpty) 'studio-row-divider',
    ];
    final classes = dividers.isEmpty ? '' : ' class="${dividers.join(' ')}"';
    out.write(
      '<table$classes style="table-layout:${auto ? 'auto' : 'fixed'};border-collapse:${separated ? 'separate' : 'collapse'}"><colgroup>',
    );
    final percentWidths = <String, double>{
      for (final id in node.columns)
        if (node.table
                .local('column:$id')
                .get<String>(StudioPaintKey.columnMode) !=
            'fixed')
          id:
              node.table
                  .local('column:$id')
                  .length(StudioPaintKey.columnWidth) ??
              1,
    };
    final total = percentWidths.values.fold(0.0, (a, b) => a + b);
    final mixed = percentWidths.length != node.columns.length;
    for (final id in node.columns) {
      final col = node.table.local('column:$id');
      final width = col.length(StudioPaintKey.columnWidth);
      final min = col.length(StudioPaintKey.minWidth);
      var css = min == null ? '' : 'min-width:${min}px;';
      if (!percentWidths.containsKey(id) && width != null) {
        css += 'width:${width}px;';
      } else if (!mixed &&
          total > 0 &&
          node.columns.any(
            (key) => node.table
                .local('column:$key')
                .values
                .containsKey(StudioPaintKey.columnWidth),
          )) {
        css += 'width:${100 * percentWidths[id]! / total}%;';
      }
      out.write('<col${inlineStyle(css)}>');
    }
    out.write('</colgroup><thead><tr>');
    for (final id in node.columns) {
      final paint = node.table.cell('header', id, 0);
      out.write(
        '<th scope="col"${inlineStyle(studioCss(paint, browser: browser))}>${_escape(fieldLabel(id))}</th>',
      );
    }
    out.write('</tr></thead><tbody>');
    final rows = catalog.rows(node.collection).toList();
    if (rows.isEmpty) {
      out.write(
        '<tr><td colspan="${node.columns.length}"${inlineStyle(studioCss(node.table.local('empty'), browser: browser))}>'
        '${_escape(node.table.cellPatterns['empty'] ?? noRows)}</td></tr>',
      );
    }
    for (var index = 0; index < rows.length; index++) {
      final row = rows[index];
      out.write('<tr>');
      for (final id in node.columns) {
        final paint = node.table.cell('body', id, index);
        final value = catalog.value(id, row);
        final negative = value is num && value < 0
            ? studioColor(paint.values[StudioPaintKey.negative])
            : null;
        final css =
            studioCss(paint, browser: browser) +
            (negative == null ? '' : 'color:$negative;');
        out.write(
          '<td${inlineStyle(css)}>${_escape(studioCellText(node, id, row, catalog))}</td>',
        );
      }
      out.write('</tr>');
    }
    out.write('</tbody>');
    final totalField = node.table.footerField;
    if (node.columns.length >= 2 &&
        catalog.fields[totalField]?.collection == null &&
        catalog.fields.containsKey(totalField)) {
      final footer = node.table
          .local('common')
          .merge(node.table.local('footer'));
      final label = studioCss(
        footer.merge(node.table.local('footer-label')),
        browser: browser,
      );
      final value = studioCss(
        footer.merge(node.table.local('footer-value')),
        browser: browser,
      );
      out.write(
        '<tfoot><tr><th scope="row" colspan="${node.columns.length - 1}"${inlineStyle(label)}>'
        '${_escape(node.table.footerLabel.isEmpty ? fieldLabel(totalField) : node.table.footerLabel)}</th>'
        '<td${inlineStyle(value)}>${_escape(catalog.display(totalField, node.formats[totalField]))}</td></tr></tfoot>',
      );
    }
    out.write('</table>');
  }

  void render(StudioNode node, StudioNode parent) {
    if (browser) out.writeln();
    final alignment = node.alignment.name;
    final flexAlignment = switch (node.alignment) {
      StudioAlignment.start => 'flex-start',
      StudioAlignment.center => 'center',
      StudioAlignment.end => 'flex-end',
    };
    final style = StringBuffer(
      'text-align:$alignment;align-self:$flexAlignment;',
    );
    if (browser) {
      style.write(
        '--text-family:${node.font == StudioFont.yekan ? 'StudioYekan' : 'StudioVazirmatn'};',
      );
      for (final viewport in StudioViewport.values) {
        final value = node.style(viewport);
        final parentStyle = parent.style(viewport);
        final prefix = '--${viewport.name}-';
        style.write(
          '${prefix}width:${value.width};${prefix}font:${value.fontSize};'
          '${prefix}gap:${value.gap};${prefix}display:${value.layout == StudioKind.grid ? 'grid' : 'flex'};'
          '${prefix}axis:${value.layout.axis};${prefix}order:${node.order(viewport) ?? 0};'
          '${prefix}basis:${parentStyle.layout.isRow ? '0px' : 'auto'};',
        );
      }
    } else {
      final width = parent.kind.isRow ? 100 : node.width;
      style.write(
        'width:$width%;flex-grow:${node.width};font-size:${node.fontSize}px;',
      );
    }
    if (node.kind.isContainer) {
      final crossAlign = node.kind == StudioKind.grid
          ? 'justify-items:$alignment;'
          : 'align-items:$flexAlignment;';
      final sizing = browser
          ? ''
          : 'gap:${node.gap}px;flex-direction:${node.kind.axis};';
      final printRow =
          !browser &&
          node.kind.isRow &&
          node.paint.get<String>(StudioPaintKey.flexWrap) == null;
      final printClass = printRow ? ' studio-print-row' : '';
      out.write(
        '<section data-studio-node="${node.id}" class="studio-node studio-layout studio-${node.kind.name}$printClass" '
        '${inlineStyle('$style$sizing$crossAlign${studioCss(node.paint, image: catalog.image, browser: browser)}')}>',
      );
      var children = node.children.map((id) => design.nodes[id]!).toList();
      if (!browser) {
        children.sort((first, second) {
          final order = (first.order(StudioViewport.desktop) ?? 0).compareTo(
            second.order(StudioViewport.desktop) ?? 0,
          );
          return order != 0
              ? order
              : node.children
                    .indexOf(first.id)
                    .compareTo(node.children.indexOf(second.id));
        });
        if (node.kind == StudioKind.rowReverse) {
          children = children.reversed.toList();
        }
      }
      final total = printRow
          ? children.fold(0, (total, child) => total + child.width)
          : 0;
      for (final (index, child) in children.indexed) {
        if (printRow) {
          // WeasyPrint can place RTL descendants outside a nested Flex row.
          final vertical = switch (child.paint.get<String>(
            StudioPaintKey.self,
          )) {
            'flex-start' => 'top',
            'center' => 'middle',
            'flex-end' => 'bottom',
            _ => switch (node.alignment) {
              StudioAlignment.start => 'top',
              StudioAlignment.center => 'middle',
              StudioAlignment.end => 'bottom',
            },
          };
          final gutter = index == 0
              ? ''
              : 'padding-${rtl ? 'right' : 'left'}:${node.gap}px;';
          out.write(
            '<div class="studio-print-row-member"${inlineStyle('width:${100 * child.width / total}%;vertical-align:$vertical;$gutter')}>',
          );
        }
        render(child, node);
        if (printRow) out.write('</div>');
      }
      out.write('</section>');
    } else {
      final box = node.kind == StudioKind.text
          ? node.paint.only(studioBoxPaintKeys)
          : node.paint;
      out.write(
        '<div data-studio-node="${node.id}" class="studio-node"${inlineStyle('$style${studioCss(box, image: catalog.image, browser: browser)}')}>',
      );
      switch (node.kind) {
        case StudioKind.text:
          out.write(text(node));
        case StudioKind.image:
          final src = catalog.image(node.image);
          final label = node.image.isEmpty ? noImage : fieldLabel(node.image);
          if (src == null) {
            out.write(_escape(label));
          } else {
            final margins = switch (node.alignment) {
              StudioAlignment.start => 'margin-inline-end:auto',
              StudioAlignment.center => 'margin-inline:auto',
              StudioAlignment.end => 'margin-inline-start:auto',
            };
            final fit = switch (node.paint.get<String>(
              StudioPaintKey.imageFit,
            )) {
              'cover' => 'cover',
              'fill' => 'fill',
              _ => 'contain',
            };
            final height = node.paint.length(StudioPaintKey.height);
            final size = height == null
                ? ''
                : 'height:${height}px;max-height:none;';
            final width = fit == 'contain' ? '' : 'width:100%;';
            out.write(
              '<img class="studio-image"${inlineStyle('$margins;object-fit:$fit;$size$width')} alt="${_escape(label)}" src="$src">',
            );
          }
        case StudioKind.table:
          table(node);
        default:
          throw StateError('Expected a leaf');
      }
      out.write('</div>');
    }
  }

  for (final id in design.root.children) {
    render(design.nodes[id]!, design.root);
  }
  out.write('</main></body></html>');
  return out.toString();
}

String studioPreviewTab({
  required String content,
  required String title,
  required String desktop,
  String tablet = '',
  required String mobile,
  required bool rtl,
  StudioViewport viewport = StudioViewport.desktop,
  String? printContent,
  String? printLabel,
  StudioPaper? paper,
  bool showPrint = false,
}) =>
    '''
<!doctype html><html dir="${rtl ? 'rtl' : 'ltr'}">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>${_escape(title)}</title>
<style>
* { box-sizing: border-box; }
body { margin:0; background:#e9eef1; color:#172a33; font:15px Tahoma,Arial,sans-serif; text-align:center; }
header { background:#132936; color:white; padding:12px; font-size:16px; }
label { display:inline-block; padding:10px 6px; cursor:pointer; }
iframe { display:block; margin:0 auto; border:1px solid #ccd7da; border-radius:6px; background:white;
  box-sizing:content-box; width:1200px; height:calc(100vh - 105px); }
#tablet:checked ~ iframe { width:768px; }
#mobile:checked ~ iframe { width:390px; }
#studio-print-page { display:none; }
#studio-print:checked ~ iframe { display:none; }
#studio-print:checked ~ #studio-print-page { display:block; width:${(paper?.width ?? 210) * studioPixelsPerMm}px; }
</style></head>
<body><header>${_escape(title)}</header>
<input type="radio" name="viewport" id="desktop"${viewport == StudioViewport.desktop && !showPrint ? ' checked' : ''}><label for="desktop">${_escape(desktop)}</label>
${tablet.isEmpty ? '' : '<input type="radio" name="viewport" id="tablet"${viewport == StudioViewport.tablet ? ' checked' : ''}><label for="tablet">${_escape(tablet)}</label>'}
<input type="radio" name="viewport" id="mobile"${viewport == StudioViewport.mobile ? ' checked' : ''}><label for="mobile">${_escape(mobile)}</label>
${printContent != null && printLabel != null ? '<input type="radio" name="viewport" id="studio-print"${showPrint ? ' checked' : ''}><label for="studio-print">${_escape(printLabel)}</label>' : ''}
<iframe sandbox="" referrerpolicy="no-referrer" title="${_escape(title)}" srcdoc="${_escape(content)}"></iframe>
${printContent != null && printLabel != null ? '<iframe id="studio-print-page" sandbox="" referrerpolicy="no-referrer" title="${_escape(printLabel)}" srcdoc="${_escape(printContent)}"></iframe>' : ''}
</body></html>
''';
