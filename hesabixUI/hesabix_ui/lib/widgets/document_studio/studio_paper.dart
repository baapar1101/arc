import '../report_template/studio/report_template_media_settings.dart'
    show reportTemplateSheetPresetsMm;

const studioRollSectionHeightMm = 297.0;
const studioPixelsPerMm = 96 / 25.4;
const studioPaperSides = ['top', 'right', 'bottom', 'left'];

typedef StudioMargins = ({
  double top,
  double right,
  double bottom,
  double left,
});

const studioSheetMargins = (top: 12.0, right: 12.0, bottom: 12.0, left: 12.0);
const studioRollMargins = (top: 3.0, right: 2.0, bottom: 4.0, left: 2.0);

String studioMm(num value) =>
    value.toString().replaceFirst(RegExp(r'\.0$'), '');

class StudioPaper {
  const StudioPaper({
    this.preset = 'A4',
    this.landscape = false,
    this.customWidth,
    this.customHeight,
    this.margins = studioSheetMargins,
  });

  final String preset;
  final bool landscape;
  final double? customWidth, customHeight;
  final StudioMargins margins;

  bool get isRoll => preset == 'customRoll' || preset.endsWith('mm');
  bool get isCustom => preset == 'customSheet' || preset == 'customRoll';
  double get _baseWidth => isRoll
      ? (customWidth ?? double.tryParse(preset.replaceFirst('mm', '')) ?? 80)
      : customWidth ?? reportTemplateSheetPresetsMm[preset]?.width ?? 210;
  double get _baseHeight => isRoll
      ? studioRollSectionHeightMm
      : customHeight ?? reportTemplateSheetPresetsMm[preset]?.height ?? 297;
  double get width => landscape && !isRoll ? _baseHeight : _baseWidth;
  double get height => landscape && !isRoll ? _baseWidth : _baseHeight;
  double get contentWidth => width - (margins.left + margins.right);
  double get contentHeight => height - (margins.top + margins.bottom);
  bool get valid =>
      (isCustom ||
          reportTemplateSheetPresetsMm.containsKey(preset) ||
          const ['58mm', '60mm', '80mm', '100mm'].contains(preset)) &&
      (!isRoll || !landscape) &&
      (isCustom
          ? _dimension(customWidth, isRoll ? 500 : 2000)
          : customWidth == null) &&
      (preset == 'customSheet'
          ? _dimension(customHeight, 2000)
          : customHeight == null) &&
      marginValues.every(
        (value) => value.isFinite && value >= 0 && value <= 100,
      ) &&
      contentWidth > 0 &&
      contentHeight > 0;

  static bool _dimension(double? value, double maximum) =>
      value != null && value.isFinite && value >= 20 && value <= maximum;

  List<double> get marginValues => [
    margins.top,
    margins.right,
    margins.bottom,
    margins.left,
  ];
  Map<String, double> get marginsJson =>
      Map.fromIterables(studioPaperSides, marginValues);
  String get orientation => landscape ? 'landscape' : 'portrait';
  String get pdfSize => isRoll
      ? '${studioMm(width)}mm'
      : isCustom
      ? '${studioMm(width)}mm ${studioMm(height)}mm'
      : preset;

  Map<String, dynamic> toJson() => {
    'preset': preset,
    'orientation': orientation,
    if (customWidth != null) 'width_mm': customWidth,
    if (customHeight != null) 'height_mm': customHeight,
    'margins_mm': marginsJson,
  };

  static StudioPaper fromJson(Object? source) {
    if (source is! Map ||
        source.keys.any(
          (key) => !const {
            'preset',
            'orientation',
            'width_mm',
            'height_mm',
            'margins_mm',
          }.contains(key),
        )) {
      throw const FormatException();
    }
    final orientation = source['orientation'];
    final margins = source['margins_mm'];
    if ((orientation != 'portrait' && orientation != 'landscape') ||
        margins is! Map ||
        margins.length != 4 ||
        !studioPaperSides.every(margins.containsKey)) {
      throw const FormatException();
    }
    double mm(String side) => (margins[side] as num).toDouble();
    final paper = StudioPaper(
      preset: source['preset'] as String,
      landscape: orientation == 'landscape',
      customWidth: (source['width_mm'] as num?)?.toDouble(),
      customHeight: (source['height_mm'] as num?)?.toDouble(),
      margins: (
        top: mm('top'),
        right: mm('right'),
        bottom: mm('bottom'),
        left: mm('left'),
      ),
    );
    if (!paper.valid) throw const FormatException();
    return paper;
  }

  @override
  bool operator ==(Object other) =>
      other is StudioPaper &&
      preset == other.preset &&
      landscape == other.landscape &&
      customWidth == other.customWidth &&
      customHeight == other.customHeight &&
      margins == other.margins;

  @override
  int get hashCode =>
      Object.hash(preset, landscape, customWidth, customHeight, margins);
}
