import 'dart:async';
import 'dart:io';
import 'dart:ui' as ui;

import 'package:camera/camera.dart';
import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/widgets/ai/chat_camera_image.dart';

typedef ChatCameraConfirmPhoto =
    Future<bool> Function(Uint8List bytes, String filename);

enum _CameraProblem { permission, noDevice, unavailable, capture }

class ChatCameraCaptureScreen extends StatefulWidget {
  const ChatCameraCaptureScreen({
    required this.remainingSlots,
    required this.onConfirmPhoto,
    super.key,
  });

  final int remainingSlots;
  final ChatCameraConfirmPhoto onConfirmPhoto;

  @override
  State<ChatCameraCaptureScreen> createState() =>
      _ChatCameraCaptureScreenState();
}

class _ChatCameraCaptureScreenState extends State<ChatCameraCaptureScreen>
    with WidgetsBindingObserver {
  CameraController? _camera;
  List<CameraDescription> _cameras = const [];
  Future<void> _released = Future.value();
  Uint8List? _previewBytes;
  _CameraProblem? _problem;
  int _attempt = 0;
  int _remaining = 0;
  bool _capturing = false;
  bool _confirming = false;
  bool _suspended = false;
  bool _flashAvailable = false;
  bool _flashOn = false;
  CameraLensDirection _lens = CameraLensDirection.back;
  Offset? _focusMark;

  @override
  void initState() {
    super.initState();
    _remaining = widget.remainingSlots;
    WidgetsBinding.instance.addObserver(this);
    unawaited(_openCamera());
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _attempt++;
    unawaited(_releaseCamera());
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (_previewBytes != null || _problem != null) return;
    if (state == AppLifecycleState.resumed && _suspended) {
      _suspended = false;
      unawaited(_openCamera());
      return;
    }
    final shouldSuspend =
        state == AppLifecycleState.hidden ||
        state == AppLifecycleState.paused ||
        state == AppLifecycleState.detached ||
        (state == AppLifecycleState.inactive &&
            _camera?.value.isInitialized == true);
    if (shouldSuspend && !_suspended) {
      _suspended = true;
      _attempt++;
      unawaited(_releaseCamera());
      setState(() => _capturing = false);
    }
  }

  bool _isCurrent(int attempt) => mounted && attempt == _attempt;

  Future<void> _openCamera({CameraLensDirection? lens}) async {
    if (!mounted) return;
    final attempt = ++_attempt;
    setState(() {
      _previewBytes = null;
      _problem = null;
      _focusMark = null;
    });
    if (lens != null) _lens = lens;

    await _released;
    if (!_isCurrent(attempt)) return;
    try {
      final cameras = await availableCameras();
      if (!_isCurrent(attempt)) return;
      if (cameras.isEmpty) {
        _showProblem(_CameraProblem.noDevice);
        return;
      }
      _cameras = cameras;
      final selected = cameras.firstWhere(
        (camera) => camera.lensDirection == _lens,
        orElse: () => cameras.first,
      );
      _lens = selected.lensDirection;
      final controller = CameraController(
        selected,
        ResolutionPreset.veryHigh,
        enableAudio: false,
      );
      _camera = controller;
      await controller.initialize();
      if (!_isCurrent(attempt)) return;
      if (controller.value.hasError) {
        _showProblem(_CameraProblem.unavailable);
        return;
      }
      controller.addListener(_onCameraError);
      await _applyFlash(controller, _flashOn);
      if (!_isCurrent(attempt)) return;
      setState(() {});
    } catch (error) {
      if (_isCurrent(attempt)) {
        _showProblem(_problemFor(error, _CameraProblem.unavailable));
      }
    }
  }

  Future<void> _applyFlash(CameraController controller, bool on) async {
    try {
      await controller.setFlashMode(on ? FlashMode.torch : FlashMode.off);
      _flashAvailable = true;
      _flashOn = on;
    } catch (_) {
      try {
        await controller.setFlashMode(FlashMode.off);
        _flashAvailable = false;
        _flashOn = false;
      } catch (_) {
        _flashAvailable = false;
        _flashOn = false;
      }
    }
  }

  void _onCameraError() {
    if (_camera?.value.hasError == true) {
      _showProblem(_CameraProblem.unavailable);
    }
  }

  Future<void> _toggleFlash() async {
    final camera = _camera;
    if (camera == null || !camera.value.isInitialized) return;
    await _applyFlash(camera, !_flashOn);
    if (mounted) setState(() {});
  }

  Future<void> _switchCamera() async {
    if (_cameras.length < 2) return;
    final next = _lens == CameraLensDirection.front
        ? CameraLensDirection.back
        : CameraLensDirection.front;
    _flashOn = false;
    await _releaseCamera();
    await _openCamera(lens: next);
  }

  Future<void> _focusAt(TapDownDetails details, Size size) async {
    final camera = _camera;
    if (camera == null || !camera.value.isInitialized) return;
    if (size.width <= 0 || size.height <= 0) return;
    final point = Offset(
      (details.localPosition.dx / size.width).clamp(0.0, 1.0),
      (details.localPosition.dy / size.height).clamp(0.0, 1.0),
    );
    setState(() => _focusMark = details.localPosition);
    try {
      if (camera.value.focusPointSupported) {
        await camera.setFocusPoint(point);
      }
      if (camera.value.exposurePointSupported) {
        await camera.setExposurePoint(point);
      }
    } catch (_) {}
    Future<void>.delayed(const Duration(milliseconds: 900), () {
      if (mounted && _focusMark == details.localPosition) {
        setState(() => _focusMark = null);
      }
    });
  }

  Future<void> _takePhoto() async {
    final camera = _camera;
    if (camera == null || !camera.value.isInitialized || _capturing) return;
    final attempt = _attempt;
    setState(() => _capturing = true);
    try {
      if (_flashOn) {
        try {
          await camera.setFlashMode(FlashMode.always);
        } catch (_) {}
      }
      final file = await camera.takePicture();
      final raw = await file.readAsBytes();
      unawaited(_deleteTemp(file.path));
      if (!_isCurrent(attempt)) return;
      if (_flashOn) {
        try {
          await camera.setFlashMode(FlashMode.torch);
        } catch (_) {}
      }
      final prepared = await prepareChatCameraJpeg(raw);
      if (prepared == null) {
        _showProblem(_CameraProblem.capture);
        return;
      }
      final codec = await ui.instantiateImageCodec(prepared, targetWidth: 32);
      try {
        final frame = await codec.getNextFrame();
        frame.image.dispose();
      } finally {
        codec.dispose();
      }
      if (!_isCurrent(attempt)) return;
      unawaited(_releaseCamera());
      setState(() {
        _capturing = false;
        _previewBytes = prepared;
      });
    } catch (error) {
      if (_isCurrent(attempt)) {
        _showProblem(_problemFor(error, _CameraProblem.capture));
      }
    }
  }

  Future<void> _deleteTemp(String path) async {
    if (path.isEmpty || kIsWeb) return;
    try {
      await File(path).delete();
    } catch (_) {}
  }

  void _rejectPhoto() {
    unawaited(_openCamera());
  }

  Future<void> _confirmPhoto() async {
    final bytes = _previewBytes;
    if (bytes == null || _confirming) return;
    setState(() => _confirming = true);
    final ok = await widget.onConfirmPhoto(bytes, chatCameraFilename(bytes));
    if (!mounted) return;
    setState(() => _confirming = false);
    final t = appL10n();
    if (!ok) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(t.aiChatCameraUploadFailed)));
      return;
    }
    _remaining -= 1;
    if (_remaining <= 0) {
      Navigator.of(context).pop();
      return;
    }
    final again = await showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (context) {
        final dialogL10n = appL10n();
        return AlertDialog(
          title: Text(dialogL10n.aiChatTakeAnotherPhotoTitle),
          content: Text(dialogL10n.aiChatTakeAnotherPhotoBody),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: Text(dialogL10n.aiChatTakeAnotherPhotoNo),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(context, true),
              child: Text(dialogL10n.aiChatTakeAnotherPhotoYes),
            ),
          ],
        );
      },
    );
    if (!mounted) return;
    if (again == true) {
      unawaited(_openCamera());
      return;
    }
    Navigator.of(context).pop();
  }

  void _showProblem(_CameraProblem problem) {
    if (!mounted) return;
    _attempt++;
    unawaited(_releaseCamera());
    setState(() {
      _problem = problem;
      _capturing = false;
    });
  }

  Future<void> _releaseCamera() {
    final camera = _camera;
    if (camera != null) {
      _camera = null;
      camera.removeListener(_onCameraError);
      _released = _disposeCamera(camera);
    }
    return _released;
  }

  Future<void> _disposeCamera(CameraController camera) async {
    try {
      await camera.dispose();
    } catch (error) {
      debugPrint('Could not close chat camera: $error');
    }
  }

  _CameraProblem _problemFor(Object error, _CameraProblem fallback) {
    if (error is! CameraException) return fallback;
    return switch (error.code) {
      'CameraAccessDenied' ||
      'CameraAccessDeniedWithoutPrompt' ||
      'CameraAccessRestricted' ||
      'permissionDenied' ||
      'cameraPermission' ||
      'accessDenied' => _CameraProblem.permission,
      'cameraNotFound' ||
      'noSuchCamera' ||
      'notFound' => _CameraProblem.noDevice,
      _ => fallback,
    };
  }

  String _problemText(_CameraProblem problem) {
    final t = appL10n();
    return switch (problem) {
      _CameraProblem.permission => t.aiChatCameraPermissionDenied,
      _CameraProblem.noDevice => t.aiChatCameraNotFound,
      _CameraProblem.unavailable => t.aiChatCameraUnavailable,
      _CameraProblem.capture => t.aiChatCameraCaptureFailed,
    };
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final preview = _previewBytes;
    final camera = _camera;
    final problem = _problem;
    final ready = camera?.value.isInitialized == true;
    final reviewing = preview != null;

    return Scaffold(
      backgroundColor: Colors.black,
      body: SafeArea(
        child: Column(
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(8, 4, 8, 4),
              child: Row(
                children: [
                  IconButton(
                    key: const Key('chat-camera-close'),
                    tooltip: t.aiChatCameraClose,
                    onPressed: _confirming
                        ? null
                        : () => Navigator.of(context).pop(),
                    icon: const Icon(Icons.close, color: Colors.white),
                  ),
                  const Spacer(),
                  if (!reviewing && problem == null) ...[
                    IconButton(
                      key: const Key('chat-camera-flash'),
                      tooltip: !_flashAvailable
                          ? t.aiChatCameraFlashUnavailable
                          : (_flashOn
                                ? t.aiChatCameraFlashOff
                                : t.aiChatCameraFlashOn),
                      onPressed: ready && _flashAvailable ? _toggleFlash : null,
                      icon: Icon(
                        _flashOn ? Icons.flash_on : Icons.flash_off,
                        color: Colors.white,
                      ),
                    ),
                    IconButton(
                      key: const Key('chat-camera-switch'),
                      tooltip: t.aiChatCameraSwitch,
                      onPressed: ready && _cameras.length > 1
                          ? _switchCamera
                          : null,
                      icon: const Icon(Icons.cameraswitch, color: Colors.white),
                    ),
                  ],
                ],
              ),
            ),
            Expanded(
              child: Center(
                child: switch (problem) {
                  final value? => Padding(
                    padding: const EdgeInsets.all(24),
                    child: Text(
                      _problemText(value),
                      textAlign: TextAlign.center,
                      style: const TextStyle(color: Colors.white, fontSize: 16),
                    ),
                  ),
                  null =>
                    reviewing
                        ? Image.memory(preview, fit: BoxFit.contain)
                        : (ready
                              ? Center(
                                  child: CameraPreview(
                                    camera!,
                                    child: LayoutBuilder(
                                      builder: (context, constraints) {
                                        final size = Size(
                                          constraints.maxWidth,
                                          constraints.maxHeight,
                                        );
                                        return GestureDetector(
                                          key: const Key('chat-camera-preview'),
                                          behavior: HitTestBehavior.opaque,
                                          onTapDown: (details) =>
                                              _focusAt(details, size),
                                          child: Stack(
                                            fit: StackFit.expand,
                                            children: [
                                              if (_focusMark != null)
                                                Positioned(
                                                  left: _focusMark!.dx - 22,
                                                  top: _focusMark!.dy - 22,
                                                  child: Container(
                                                    width: 44,
                                                    height: 44,
                                                    decoration: BoxDecoration(
                                                      border: Border.all(
                                                        color: Colors.white,
                                                        width: 2,
                                                      ),
                                                      borderRadius:
                                                          BorderRadius.circular(
                                                            8,
                                                          ),
                                                    ),
                                                  ),
                                                ),
                                            ],
                                          ),
                                        );
                                      },
                                    ),
                                  ),
                                )
                              : const CircularProgressIndicator(
                                  color: Colors.white,
                                )),
                },
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 20),
              child: reviewing
                  ? Row(
                      children: [
                        Expanded(
                          child: OutlinedButton(
                            key: const Key('chat-camera-reject'),
                            onPressed: _confirming ? null : _rejectPhoto,
                            style: OutlinedButton.styleFrom(
                              foregroundColor: Colors.white,
                              side: const BorderSide(color: Colors.white54),
                            ),
                            child: Text(t.aiChatCameraRejectPhoto),
                          ),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: FilledButton(
                            key: const Key('chat-camera-confirm'),
                            onPressed: _confirming ? null : _confirmPhoto,
                            child: _confirming
                                ? const SizedBox(
                                    width: 18,
                                    height: 18,
                                    child: CircularProgressIndicator(
                                      strokeWidth: 2,
                                    ),
                                  )
                                : Text(t.aiChatCameraConfirmPhoto),
                          ),
                        ),
                      ],
                    )
                  : problem != null
                  ? FilledButton(onPressed: _openCamera, child: Text(t.retry))
                  : IconButton.filled(
                      key: const Key('chat-camera-shutter'),
                      tooltip: t.aiChatCameraShutter,
                      onPressed: ready && !_capturing ? _takePhoto : null,
                      iconSize: 36,
                      style: IconButton.styleFrom(
                        backgroundColor: Colors.white,
                        foregroundColor: Colors.black,
                        minimumSize: const Size(72, 72),
                      ),
                      icon: const Icon(Icons.photo_camera),
                    ),
            ),
          ],
        ),
      ),
    );
  }
}
