import 'package:flutter/widgets.dart';

enum AiChatHostPresentation { hidden, overlay, page, docked }

/// میزبان پایدار چت در شل کسب‌وکار — State چت با عوض شدن مسیر از بین نمی‌رود.
class AiChatHostController extends ChangeNotifier {
  AiChatHostController._();
  static final AiChatHostController instance = AiChatHostController._();

  /// یک State برای چت؛ با عوض شدن page/docked/hidden جابه‌جا می‌شود نه dispose.
  final GlobalKey chatSessionKey = GlobalKey(debugLabel: 'ai-chat-host-session');

  AiChatHostPresentation presentation = AiChatHostPresentation.hidden;
  bool mountedChat = false;
  bool busyKeepAlive = false;
  int openGeneration = 0;
  int sessionsEpoch = 0;
  int? openSessionId;
  int? mutatedSessionId;
  String? openPrompt;
  bool autoSendPrompt = true;
  bool openVoice = false;
  String? openModelCode;
  double sidebarExtent = 0;
  bool shellAttached = false;

  bool get isVisible =>
      presentation != AiChatHostPresentation.hidden ||
      (mountedChat && busyKeepAlive);

  /// چت روی صفحه است (نه Offstage نگه‌داشته‌شده).
  bool get isSurfaceVisible =>
      mountedChat && presentation != AiChatHostPresentation.hidden;

  void setSidebarExtent(double value) {
    if ((sidebarExtent - value).abs() < 0.5) return;
    sidebarExtent = value;
    notifyListeners();
  }

  void open({
    int? sessionId,
    String? prompt,
    bool autoSend = true,
    String? modelCode,
    bool fullscreen = false,
    bool voice = false,
  }) {
    openGeneration++;
    openSessionId = sessionId;
    openPrompt = prompt?.trim().isEmpty == true ? null : prompt?.trim();
    autoSendPrompt = autoSend;
    openVoice = voice;
    openModelCode = modelCode;
    mountedChat = true;
    if (busyKeepAlive) {
      // مربی دسکتاپ در حال اجراست؛ چت در حافظه می‌ماند و روی صفحه نمی‌آید.
      presentation = AiChatHostPresentation.hidden;
    } else {
      presentation = fullscreen
          ? AiChatHostPresentation.overlay
          : AiChatHostPresentation.page;
    }
    notifyListeners();
  }

  bool takeOpenVoice() {
    final value = openVoice;
    openVoice = false;
    return value;
  }

  void expandPage() {
    if (!mountedChat) return;
    if (busyKeepAlive) return;
    presentation = AiChatHostPresentation.page;
    notifyListeners();
  }

  /// لایهٔ تمام‌صفحه را برمی‌دارد تا بعد از خروج از `/ai/chat` بقیهٔ شل کار کند.
  /// State چت در حافظه می‌ماند تا استریم یا بازگشت به دستیار قطع نشود.
  void leavePageSurface() {
    if (presentation != AiChatHostPresentation.page) return;
    presentation = AiChatHostPresentation.hidden;
    notifyListeners();
  }

  /// ارسال از پت به چتِ باز، بدون عوض کردن حالت نمایش.
  bool ingestPrompt({
    int? sessionId,
    required String prompt,
    bool autoSend = true,
  }) {
    final text = prompt.trim();
    if (text.isEmpty || !isSurfaceVisible) return false;
    openGeneration++;
    if (sessionId != null && sessionId > 0) {
      openSessionId = sessionId;
    }
    openPrompt = text;
    autoSendPrompt = autoSend;
    openVoice = false;
    notifyListeners();
    return true;
  }

  /// جلسه از بیرون (پت) ساخته یا به‌روز شد — سایدبار باید reload شود.
  void notifySessionMutated({int? sessionId}) {
    if (sessionId != null && sessionId > 0) {
      mutatedSessionId = sessionId;
      openSessionId = sessionId;
    }
    sessionsEpoch++;
    notifyListeners();
  }

  /// چت را Offstage می‌کند تا SSE زنده بماند و دسکتاپ برای مربی آزاد شود.
  /// اگر چت باز نبود، آن را به‌زور باز نمی‌کند (مثلاً وقتی پت راهنما را شروع کرده).
  void dockForDesktopWork() {
    busyKeepAlive = true;
    if (mountedChat) {
      presentation = AiChatHostPresentation.hidden;
    }
    notifyListeners();
  }

  void clearDesktopWork() {
    final wasHidden = presentation == AiChatHostPresentation.hidden;
    busyKeepAlive = false;
    if (mountedChat && wasHidden) {
      presentation = AiChatHostPresentation.docked;
    }
    notifyListeners();
  }

  void forceUnmount() {
    busyKeepAlive = false;
    mountedChat = false;
    presentation = AiChatHostPresentation.hidden;
    openPrompt = null;
    notifyListeners();
  }

  /// اگر استریم یا مربی فعال باشد چت را در حافظه نگه می‌دارد، وگرنه پیاده می‌کند.
  bool requestClose({required bool busy}) {
    if (busy || busyKeepAlive) {
      presentation = busyKeepAlive
          ? AiChatHostPresentation.hidden
          : AiChatHostPresentation.docked;
      notifyListeners();
      return false;
    }
    presentation = AiChatHostPresentation.hidden;
    mountedChat = false;
    openPrompt = null;
    notifyListeners();
    return true;
  }
}
