import 'dart:convert';
import 'dart:math' show Point;

import 'package:camera_platform_interface/camera_platform_interface.dart';
import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/widgets/ai/chat_camera_capture_screen.dart';
import 'package:hesabix_ui/widgets/ai/chat_camera_image.dart';
import 'package:hesabix_ui/widgets/ai/chat_camera_support.dart';

final _png = Uint8List.fromList(
  base64Decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAEklEQVR4nGNkYPjPwMDAxAAGAAsfAQMU4wsAAAAAAElFTkSuQmCC',
  ),
);

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('camera capture is offered on Android only', () {
    debugDefaultTargetPlatformOverride = TargetPlatform.android;
    addTearDown(() => debugDefaultTargetPlatformOverride = null);
    expect(chatCameraSupported, isTrue);
    debugDefaultTargetPlatformOverride = TargetPlatform.windows;
    expect(chatCameraSupported, isFalse);
  });

  test(
    'prepareChatCameraJpeg writes an image under the chat size limit',
    () async {
      final prepared = await prepareChatCameraJpeg(_png);
      expect(prepared, isNotNull);
      expect(prepared!.length, lessThanOrEqualTo(chatCameraMaxBytes));
      expect(prepared, isNotEmpty);
      expect(
        chatCameraFilename(prepared, DateTime.fromMillisecondsSinceEpoch(7)),
        'chat-photo-7.png',
      );
    },
  );

  testWidgets('confirming a photo asks whether to take another one', (
    tester,
  ) async {
    final original = CameraPlatform.instance;
    final camera = _TestCamera();
    CameraPlatform.instance = camera;
    addTearDown(() => CameraPlatform.instance = original);

    final uploaded = <String>[];
    await tester.pumpWidget(
      MaterialApp(
        locale: const Locale('en'),
        localizationsDelegates: AppLocalizations.localizationsDelegates,
        supportedLocales: AppLocalizations.supportedLocales,
        home: ChatCameraCaptureScreen(
          remainingSlots: 3,
          onConfirmPhoto: (bytes, filename) async {
            uploaded.add(filename);
            return true;
          },
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('chat-camera-shutter')), findsOneWidget);

    await tester.tap(find.byKey(const Key('chat-camera-flash')));
    await tester.pump();
    await tester.tap(find.byKey(const Key('chat-camera-preview')));
    await tester.pump();
    await tester.tap(find.byKey(const Key('chat-camera-switch')));
    await tester.pumpAndSettle();

    await tester.tap(find.byKey(const Key('chat-camera-shutter')));
    await _waitFor(tester, find.byKey(const Key('chat-camera-confirm')));
    await tester.tap(find.byKey(const Key('chat-camera-reject')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('chat-camera-shutter')), findsOneWidget);

    await tester.tap(find.byKey(const Key('chat-camera-shutter')));
    await _waitFor(tester, find.byKey(const Key('chat-camera-confirm')));
    await tester.tap(find.byKey(const Key('chat-camera-confirm')));
    await tester.pumpAndSettle();
    expect(uploaded, hasLength(1));
    expect(find.text('Take another photo?'), findsOneWidget);

    await tester.tap(find.text('Next photo'));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('chat-camera-shutter')));
    await _waitFor(tester, find.byKey(const Key('chat-camera-confirm')));
    await tester.tap(find.byKey(const Key('chat-camera-confirm')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Done'));
    await tester.pumpAndSettle();
    expect(uploaded, hasLength(2));
    expect(find.byType(ChatCameraCaptureScreen), findsNothing);
    expect(camera.active, isEmpty);
  });
}

Future<void> _waitFor(WidgetTester tester, Finder finder) async {
  for (var attempt = 0; attempt < 100 && finder.evaluate().isEmpty; attempt++) {
    await tester.runAsync(
      () => Future<void>.delayed(const Duration(milliseconds: 10)),
    );
    await tester.pump(const Duration(milliseconds: 20));
  }
  expect(finder, findsOneWidget);
}

class _TestCamera extends CameraPlatform {
  final active = <int>{};
  int _nextId = 0;
  int _taken = 0;

  @override
  Future<List<CameraDescription>> availableCameras() async {
    return const [
      CameraDescription(
        name: 'back',
        lensDirection: CameraLensDirection.back,
        sensorOrientation: 90,
      ),
      CameraDescription(
        name: 'front',
        lensDirection: CameraLensDirection.front,
        sensorOrientation: 270,
      ),
    ];
  }

  @override
  Future<int> createCameraWithSettings(
    CameraDescription description,
    MediaSettings settings,
  ) async {
    final id = ++_nextId;
    active.add(id);
    return id;
  }

  @override
  Future<void> initializeCamera(
    int cameraId, {
    ImageFormatGroup imageFormatGroup = ImageFormatGroup.unknown,
  }) async {}

  @override
  Stream<DeviceOrientationChangedEvent> onDeviceOrientationChanged() =>
      const Stream.empty();

  @override
  Stream<CameraErrorEvent> onCameraError(int cameraId) => Stream.multi((_) {});

  @override
  Stream<CameraInitializedEvent> onCameraInitialized(int cameraId) =>
      Stream.value(
        CameraInitializedEvent(
          cameraId,
          640,
          480,
          ExposureMode.auto,
          true,
          FocusMode.auto,
          true,
        ),
      );

  @override
  Widget buildPreview(int cameraId) => const ColoredBox(color: Colors.blue);

  @override
  Future<void> setFlashMode(int cameraId, FlashMode mode) async {}

  @override
  Future<void> setFocusMode(int cameraId, FocusMode mode) async {}

  @override
  Future<void> setFocusPoint(int cameraId, Point<double>? point) async {}

  @override
  Future<void> setExposurePoint(int cameraId, Point<double>? point) async {}

  @override
  Future<XFile> takePicture(int cameraId) async {
    return _TestPhoto('capture-${++_taken}.png');
  }

  @override
  Future<void> dispose(int cameraId) async {
    active.remove(cameraId);
  }
}

class _TestPhoto extends XFile {
  _TestPhoto(this.name) : super.fromData(_png);

  @override
  final String name;
}
