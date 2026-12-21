/// Strings Gboard 18.5.3 sends to speechs3proto2. Keep in sync with
/// `GoogleSpeechIdentity.kt`.
class GoogleSpeechIdentity {
  static const apiKey = 'AIzaSyDbHU30I-v5OpOJm1-uff09-NJbd6I8InU';
  static const package = 'com.google.android.googlequicksearchbox';
  static const cert = '58E1C4133F7441EC3D2C270270A14802DA47BA0E';
  static const host = 'speechs3proto2-pa.googleapis.com';
  static const path =
      '/speech.s3.S3StubbyClientConnectorService/S3Bidi';
  static const grpcUserAgent = 'grpc-java-okhttp/1.62.2';
  /// Gboard voice typing. `beyond-a2a-recognizer` only finals after end-of-data.
  static const recognizer = 'recognizer';
  static const multiRecognizer = 'multi-recognizer';
  static const client = 'gboard';
  static const version = '18.5';
  static const routingKey = 'gboard-rambler';
  static const oggVendor = 'Google using libopus';
  static const chunk = 224;
}
