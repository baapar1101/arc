import 'dart:convert';
import 'dart:js_interop';

import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';

@JS('hesabixOpenBarcodeScan')
external JSPromise<JSString?> _hesabixOpenBarcodeScan(JSString optionsJson);

Map<String, Object?> _scanLabels(AppLocalizations t) => <String, Object?>{
      'title': t.barWebScanBarcodeOrQr,
      'hint': t.barWebHoldTheBarcodeOrQrIn,
      'manual': t.barWebEnterCodeManually,
      'manualHint': t.barWebBarcodeQrOrProductCode,
      'confirm': t.reportTemplateSetDefaultTitle,
      'close': t.barWebScanBarcodeOrQr,
      'switchCamera': t.barWebSwitchCamera,
      'flash': t.barWebTurnFlashOnIfTheDevice,
      'flashOff': t.barWebTurnFlashOff,
      'previewFailed': t.barWebCameraPreviewCouldNotStartEnter,
      'autoScanUnavailable': t.barWebAutoScanIsNotAvailableIn,
      'cameraFailed': t.barWebCameraAccessFailedHttpsOrLocalhost(''),
    };

/// Opens the DOM camera overlay used on web.
///
/// Call this directly from the tap handler so iOS Safari still treats
/// [getUserMedia] as a user gesture. The overlay is attached to `document.body`
/// so CanvasKit cannot hide the preview behind the Flutter canvas.
Future<String?> openWebBarcodeScan(BuildContext context) async {
  final t = AppLocalizations.of(context);
  try {
    final result = await _hesabixOpenBarcodeScan(
      jsonEncode(<String, Object?>{'labels': _scanLabels(t)}).toJS,
    ).toDart;
    final value = result?.toDart.trim();
    if (value == null || value.isEmpty) return null;
    return value;
  } catch (e, st) {
    debugPrint('WebBarcodeScan: overlay failed: $e\n$st');
    return null;
  }
}

/// Fallback route that opens the same DOM overlay, then pops with the result.
class WebBarcodeScanScreen extends StatefulWidget {
  const WebBarcodeScanScreen({super.key});

  @override
  State<WebBarcodeScanScreen> createState() => _WebBarcodeScanScreenState();
}

class _WebBarcodeScanScreenState extends State<WebBarcodeScanScreen> {
  bool _started = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_started) return;
    _started = true;
    WidgetsBinding.instance.addPostFrameCallback((_) => _run());
  }

  Future<void> _run() async {
    final code = await openWebBarcodeScan(context);
    if (!mounted) return;
    Navigator.of(context).pop<String>(code);
  }

  @override
  Widget build(BuildContext context) {
    return const Scaffold(
      backgroundColor: Colors.black,
      body: SizedBox.expand(),
    );
  }
}
