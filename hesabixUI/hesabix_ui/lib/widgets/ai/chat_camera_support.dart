import 'package:flutter/foundation.dart';

const int chatCameraMaxBytes = 8 * 1024 * 1024;
const int chatCameraMaxAttachments = 10;
const int chatCameraMaxEdge = 1920;

bool get chatCameraSupported =>
    !kIsWeb && defaultTargetPlatform == TargetPlatform.android;
