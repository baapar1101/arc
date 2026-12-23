import 'dart:async';
import 'dart:typed_data';

import 'package:connectivity_plus/connectivity_plus.dart';
import 'package:file_picker/file_picker.dart';
import 'package:ion/l10n/generated/app_localizations.dart';
import 'package:ion/runtime/run_keepalive.dart';
import 'package:ion/settings/chat_preferences.dart';
import 'package:ion/shell/package_url.dart';
import 'package:ion/voice/dictation_stt.dart';
import 'package:ion/voice/voice_host.dart';
import 'package:ion/workspace/quota_reset.dart';
import 'package:ion/workspace/workspace_api.dart';
import 'package:flutter/widgets.dart';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

const int ionMaxReconnectAttempts = 8;
const Duration ionStreamStallTimeout = Duration(seconds: 20);

Duration ionReconnectDelay(int attempt) {
  const seconds = [0, 1, 2, 4, 8, 12, 16, 20];
  final index = attempt.clamp(0, seconds.length - 1);
  return Duration(seconds: seconds[index]);
}

const _recoverableRunCodes = {
  'NETWORK',
  'RUN_IDLE',
  'STREAM_STALL',
  'EMPTY_STREAM',
  'PROVIDER_TIMEOUT',
  'PROVIDER_OVERLOADED',
  'RATE_LIMIT',
};

int ionReplayCursor({
  required bool uiHasAssistantPartial,
  required int serverLastEventId,
}) {
  if (!uiHasAssistantPartial) return 0;
  if (serverLastEventId < 0) return 0;
  return serverLastEventId;
}

const String _businessPreferenceKey = 'ion_business_id';
const String _executionModeKey = 'ion_execution_mode';
const String _archivePreferencePrefix = 'ion_archived_';
const String _genericServerTitle = 'گفتگوی جدید';

enum VoiceMode { dictate, live }

String normalizeExecutionMode(String? value) {
  switch (value) {
    case 'analyzer':
    case 'supervised':
    case 'autonomous':
    case 'sovereign':
      return value!;
    default:
      return 'sovereign';
  }
}

class WorkspaceController extends ChangeNotifier with WidgetsBindingObserver {
  WorkspaceController({
    required this.api,
    required this.apiKey,
    DictationStt? dictationStt,
    VoiceHost? voiceHost,
    LiveDictation? liveDictation,
    this.chat,
    this.keepAlive = const RunKeepAlive(),
    this.networkChanges,
    Duration Function(int attempt)? reconnectDelay,
    this.stallTimeout = ionStreamStallTimeout,
  }) : dictationStt = dictationStt ?? HesabixDictationStt(api),
       voiceHost = voiceHost ?? DeviceVoiceHost(),
       _reconnectDelay = reconnectDelay ?? ionReconnectDelay {
    this.liveDictation =
        liveDictation ??
        PlatformLiveDictation(
          stt: this.dictationStt,
          voiceHost: this.voiceHost,
        );
  }

  final WorkspaceApi api;
  final DictationStt dictationStt;
  final VoiceHost voiceHost;
  late final LiveDictation liveDictation;
  final ChatPreferences? chat;
  final RunKeepAlive keepAlive;
  final Stream<void>? networkChanges;
  final Duration Function(int attempt) _reconnectDelay;
  final Duration stallTimeout;

  bool get webSearchEnabled => chat?.webSearchEnabled ?? true;
  String apiKey;
  String languageCode = 'fa';
  String executionMode = 'sovereign';

  List<IonBusiness> businesses = const [];
  IonBusiness? business;
  List<IonConversation> conversations = const [];
  Set<int> archivedIds = {};
  IonConversation? conversation;
  List<IonMessage> messages = const [];
  List<IonAttachment> attachments = const [];
  List<IonAttachment> generatedFiles = const [];
  bool uploadingAttachment = false;
  double uploadProgress = 0;
  String uploadName = '';
  List<IonSuggestion> suggestions = const [];
  String search = '';
  String? status;
  String? errorCode;
  String? errorMessage;
  bool loading = true;
  bool loadingMessages = false;
  bool sending = false;
  bool needsApproval = false;
  IonTodoSnapshot todos = const IonTodoSnapshot();
  IonQuestion? pendingQuestion;
  List<String> activatedSkills = const [];
  bool packageResolved = false;
  bool packageActive = false;
  String packageName = '';
  String packageSource = '';
  IonCredits? credits;
  Timer? _creditsTimer;

  bool get onBasePlan =>
      packageResolved &&
      packageActive &&
      packageSource != 'paid' &&
      packageSource != 'byok';

  bool creatingBusiness = false;

  bool get quotaBlocked {
    if ((credits?.blockedWindow ?? '').trim().isNotEmpty) return true;
    return errorCode == 'QUOTA_EXCEEDED' || errorCode == 'CREDIT';
  }

  IonCreditWindow? get blockedCreditWindow {
    switch ((credits?.blockedWindow ?? '').trim()) {
      case 'weekly':
        return credits?.weekly;
      case 'monthly':
        return credits?.monthly;
      case 'daily':
        return credits?.daily;
      default:
        return credits?.daily ?? credits?.weekly ?? credits?.monthly;
    }
  }

  QuotaResetParts? get quotaReset {
    final raw = blockedCreditWindow?.resetAt ?? '';
    return quotaResetParts(raw);
  }

  double get creditPressure {
    var max = 0.0;
    for (final window in [credits?.daily, credits?.weekly, credits?.monthly]) {
      if (window == null || !window.capped || (window.limit ?? 0) <= 0)
        continue;
      if (window.percent > max) max = window.percent;
    }
    return max;
  }

  List<IonPlan> plans = const [];
  double walletBalance = 0;
  String walletCurrency = '';
  List<IonGateway> gateways = const [];
  bool purchasing = false;
  String paymentUrl = '';
  VoiceMode? voice;
  String voiceStatus = '';
  String voiceTranscript = '';
  String voiceReply = '';
  String? voiceError;
  String voiceId = 'helios';
  double voiceSpeed = 1.0;
  String voiceLanguage = 'fa';
  String dictatedText = '';
  bool voiceBusy = false;
  bool dictating = false;

  /// `connecting` until the recognizer is ready, then `listening`.
  String dictationPhase = '';
  final ValueNotifier<double> dictationLevel = ValueNotifier<double>(0);
  final StreamController<DictationEvent> _dictationEvents =
      StreamController<DictationEvent>.broadcast();
  Stream<DictationEvent> get dictationEvents => _dictationEvents.stream;
  int _dictationTicket = 0;
  Future<void> Function(Uri uri)? openUrl;

  bool _disposed = false;
  Object _ticket = Object();
  int _voiceTicket = 0;
  StreamSubscription<IonChatEvent>? _subscription;
  StreamSubscription<void>? _networkSub;
  Timer? _searchTimer;
  Timer? _liveListTimer;
  Timer? _presenceTimer;
  Timer? _reconnectTimer;
  Timer? _stallTimer;
  bool _pageVisible = true;
  bool _observingLifecycle = false;
  bool reconnecting = false;
  String? _liveRunId;
  int? _lastEventId;
  int _reconnectAttempt = 0;
  bool _createdThisSend = false;
  DateTime? _lastStreamAt;
  bool _keepAliveOn = false;
  bool _reconnectQueued = false;

  bool get pageVisible => _pageVisible;

  bool get hasBusiness => business != null;

  List<IonConversation> get activeConversations => [
    for (final item in conversations)
      if (!archivedIds.contains(item.id)) item,
  ];

  List<IonConversation> get archivedConversations => [
    for (final item in conversations)
      if (archivedIds.contains(item.id)) item,
  ];

  void attachLifecycle() {
    if (_observingLifecycle) return;
    WidgetsBinding.instance.addObserver(this);
    _observingLifecycle = true;
    _pageVisible = _lifecycleVisible(WidgetsBinding.instance.lifecycleState);
    _listenNetwork();
  }

  bool _lifecycleVisible(AppLifecycleState? state) {
    return state == null || state == AppLifecycleState.resumed;
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    final visible = _lifecycleVisible(state);
    if (!visible && dictating) unawaited(stopDictation());
    if (_pageVisible == visible) {
      if (visible && sending) _maybeReconnectOnResume();
      return;
    }
    _pageVisible = visible;
    if (sending || conversation != null) unawaited(_reportPresence());
    if (visible) {
      _maybeReconnectOnResume();
      if (!sending) unawaited(_resumeActiveRun());
    }
  }

  void _listenNetwork() {
    try {
      final stream =
          networkChanges ?? Connectivity().onConnectivityChanged.map((_) {});
      _networkSub = stream.listen((_) => _onNetworkPulse(), onError: (_) {});
    } catch (_) {}
  }

  void _onNetworkPulse() {
    if (!sending) return;
    final last = _lastStreamAt;
    if (last != null &&
        DateTime.now().difference(last) < const Duration(seconds: 2)) {
      return;
    }
    _reconnectAttempt = 0;
    _beginReconnect(_ticket);
  }

  void _maybeReconnectOnResume() {
    if (!sending) return;
    final last = _lastStreamAt;
    if (last != null &&
        DateTime.now().difference(last) < const Duration(seconds: 3)) {
      return;
    }
    _reconnectAttempt = 0;
    _beginReconnect(_ticket);
  }

  void _startPresenceWatch() {
    _presenceTimer?.cancel();
    unawaited(_reportPresence());
    _presenceTimer = Timer.periodic(const Duration(seconds: 4), (_) {
      unawaited(_reportPresence());
    });
  }

  void _stopPresenceWatch() {
    _presenceTimer?.cancel();
    _presenceTimer = null;
  }

  Future<void> _reportPresence() async {
    await _reportPresenceVisible(_pageVisible);
  }

  Future<void> _reportPresenceHidden() => _reportPresenceVisible(false);

  Future<void> _reportPresenceVisible(bool visible) async {
    final current = business;
    final active = conversation;
    if (current == null || active == null || apiKey.isEmpty) return;
    try {
      await api.reportPresence(
        apiKey: apiKey,
        languageCode: languageCode,
        businessId: current.id,
        conversationId: active.id,
        visible: visible,
      );
    } catch (_) {
      // Presence is best-effort; the run itself continues.
    }
  }

  String heading() {
    final title = conversation?.title.trim() ?? '';
    if (title.isNotEmpty && title != _genericServerTitle) return title;
    for (final message in messages) {
      if (!message.fromUser) continue;
      final line = message.content.trim().split('\n').first.trim();
      if (line.isEmpty) continue;
      return line.length > 42 ? '${line.substring(0, 42)}…' : line;
    }
    return '';
  }

  Future<void> load() async {
    await _readExecutionMode();
    loading = true;
    errorCode = null;
    errorMessage = null;
    _notify();
    try {
      final list = await api.businesses(
        apiKey: apiKey,
        languageCode: languageCode,
      );
      if (_disposed) return;
      businesses = list;
      final preferences = await SharedPreferences.getInstance();
      final saved = preferences.getInt(_businessPreferenceKey);
      IonBusiness? chosen;
      for (final item in list) {
        if (item.id == saved) chosen = item;
      }
      chosen ??= list.isEmpty ? null : list.first;
      business = chosen;
      if (chosen != null) {
        await preferences.setInt(_businessPreferenceKey, chosen.id);
        await _loadArchive(chosen.id);
        await _loadBusiness(chosen.id);
      } else {
        conversations = const [];
        archivedIds = {};
        suggestions = const [];
        conversation = null;
        messages = const [];
      }
    } catch (error) {
      _capture(error);
    } finally {
      loading = false;
      _notify();
    }
  }

  Future<void> selectBusiness(IonBusiness next) async {
    if (business?.id == next.id) return;
    stop();
    business = next;
    conversation = null;
    messages = const [];
    suggestions = const [];
    needsApproval = false;
    voice = null;
    packageResolved = false;
    packageActive = false;
    packageName = '';
    packageSource = '';
    credits = null;
    plans = const [];
    paymentUrl = '';
    final preferences = await SharedPreferences.getInstance();
    await preferences.setInt(_businessPreferenceKey, next.id);
    await _loadArchive(next.id);
    _notify();
    await _loadBusiness(next.id);
    _notify();
  }

  Future<void> createBusiness({
    required String name,
    required String businessType,
    required String businessField,
  }) async {
    if (creatingBusiness) return;
    creatingBusiness = true;
    errorCode = null;
    errorMessage = null;
    _notify();
    try {
      final created = await api.createBusiness(
        apiKey: apiKey,
        languageCode: languageCode,
        name: name,
        businessType: businessType,
        businessField: businessField,
      );
      if (_disposed) return;
      businesses = [
        created,
        ...businesses.where((item) => item.id != created.id),
      ];
      await selectBusiness(created);
    } catch (error) {
      _capture(error);
    } finally {
      creatingBusiness = false;
      _notify();
    }
  }

  Future<void> createBusinessFromDescription(String description) async {
    if (creatingBusiness) return;
    creatingBusiness = true;
    errorCode = null;
    errorMessage = null;
    _notify();
    try {
      final created = await api.createBusinessFromDescription(
        apiKey: apiKey,
        languageCode: languageCode,
        description: description,
      );
      if (_disposed) return;
      businesses = [
        created,
        ...businesses.where((item) => item.id != created.id),
      ];
      await selectBusiness(created);
    } catch (error) {
      _capture(error);
    } finally {
      creatingBusiness = false;
      _notify();
    }
  }

  Future<void> selectConversation(IonConversation next) async {
    if (sending) stop();
    conversation = next;
    messages = const [];
    attachments = const [];
    generatedFiles = const [];
    needsApproval = false;
    todos = const IonTodoSnapshot();
    pendingQuestion = null;
    activatedSkills = const [];
    voice = null;
    loadingMessages = true;
    if (errorCode != 'QUOTA_EXCEEDED' && errorCode != 'CREDIT') {
      errorCode = null;
    }
    _notify();
    final current = business;
    if (current == null) {
      loadingMessages = false;
      _notify();
      return;
    }
    try {
      final loaded = await api.messages(
        apiKey: apiKey,
        languageCode: languageCode,
        businessId: current.id,
        conversationId: next.id,
      );
      if (_disposed || conversation?.id != next.id) return;
      messages = loaded;
      await _loadAttachments(current.id, next.id);
      await _loadTodos(current.id, next.id);
      unawaited(_resumeActiveRun());
    } catch (error) {
      _capture(error);
    } finally {
      loadingMessages = false;
      _notify();
    }
  }

  void startNewChat() {
    stop();
    conversation = null;
    messages = const [];
    attachments = const [];
    generatedFiles = const [];
    needsApproval = false;
    todos = const IonTodoSnapshot();
    pendingQuestion = null;
    activatedSkills = const [];
    voice = null;
    if (errorCode != 'QUOTA_EXCEEDED' && errorCode != 'CREDIT') {
      errorCode = null;
    }
    _notify();
  }

  void setSearch(String value) {
    search = value;
    _searchTimer?.cancel();
    _searchTimer = Timer(const Duration(milliseconds: 300), () {
      final current = business;
      if (current == null) return;
      unawaited(_loadConversations(current.id));
    });
  }

  Future<void> showVoice(VoiceMode mode) async {
    if (!hasBusiness || sending || !packageActive || quotaBlocked) return;
    if (mode == VoiceMode.dictate) {
      await toggleDictation();
      return;
    }
    if (dictating) await stopDictation();
    final ticket = ++_voiceTicket;
    voice = mode;
    voiceStatus = mode == VoiceMode.live ? 'connecting' : 'idle';
    voiceTranscript = '';
    voiceReply = '';
    voiceError = null;
    voiceBusy = mode == VoiceMode.live;
    _notify();
    if (mode != VoiceMode.live) return;
    final current = business;
    if (current == null) return;
    try {
      var active = conversation;
      if (active == null) {
        active = await api.createConversation(
          apiKey: apiKey,
          languageCode: languageCode,
          businessId: current.id,
        );
        if (_disposed || ticket != _voiceTicket) return;
        conversation = active;
        conversations = [
          active,
          ...conversations.where((item) => item.id != active!.id),
        ];
      }
      await voiceHost.startLive(
        apiKey: apiKey,
        sessionId: active.id,
        languageCode: languageCode,
        executionMode: executionMode,
        webSearchEnabled: webSearchEnabled,
        onEvent: (event) => _onVoiceEvent(ticket, event),
        onError: (message) => _onVoiceFailure(ticket, message),
      );
      if (_disposed || ticket != _voiceTicket) return;
      if (voiceError == null && voiceStatus == 'connecting')
        voiceStatus = 'listening';
    } catch (error) {
      if (_disposed || ticket != _voiceTicket) return;
      voiceError = error is VoiceFailure
          ? error.message
          : (error is WorkspaceException && error.message.trim().isNotEmpty
                ? error.message
                : 'میکروفون باز نشد.');
      voiceStatus = 'failed';
    } finally {
      if (!_disposed && ticket == _voiceTicket) {
        voiceBusy = false;
        _notify();
      }
    }
  }

  void updateLiveVoice({String? voiceId, double? speed, String? language}) {
    if (voiceId != null && voiceId.isNotEmpty) this.voiceId = voiceId;
    if (speed != null) voiceSpeed = speed;
    if (language != null && language.isNotEmpty) voiceLanguage = language;
    voiceHost.sendLiveSettings(
      voiceId: this.voiceId,
      speed: voiceSpeed,
      language: voiceLanguage,
    );
    _notify();
  }

  void hideVoice() {
    _voiceTicket++;
    voice = null;
    voiceBusy = false;
    unawaited(voiceHost.stopLive());
    final current = business;
    final active = conversation;
    _notify();
    if (current == null || active == null) return;
    unawaited(_reloadMessages(current.id, active.id));
  }

  Future<void> startDictation() async {
    if (!hasBusiness || sending || !packageActive || quotaBlocked) return;
    if (dictating) return;
    final current = business;
    if (current == null) return;
    if (voice == VoiceMode.live) hideVoice();
    final ticket = ++_dictationTicket;
    voiceError = null;
    dictating = true;
    dictationPhase = 'connecting';
    dictationLevel.value = 0;
    _notify();
    try {
      await liveDictation.start(
        languageCode: languageCode,
        businessId: current.id,
        apiKey: apiKey,
        onEvent: (event) => _onDictationEvent(ticket, event),
      );
      if (_disposed || ticket != _dictationTicket) return;
      if (dictating && dictationPhase == 'connecting') {
        dictationPhase = 'listening';
        _notify();
      }
    } on DictationException catch (error) {
      if (_disposed || ticket != _dictationTicket) return;
      dictating = false;
      dictationPhase = '';
      dictationLevel.value = 0;
      voiceError = _dictationErrorMessage(error.code, error.message);
      _emitDictation(DictationFailure(error.code, voiceError!));
      _notify();
    } on VoiceFailure catch (error) {
      if (_disposed || ticket != _dictationTicket) return;
      dictating = false;
      dictationPhase = '';
      dictationLevel.value = 0;
      voiceError = error.message;
      _emitDictation(DictationFailure('MIC', voiceError!));
      _notify();
    } catch (_) {
      if (_disposed || ticket != _dictationTicket) return;
      dictating = false;
      dictationPhase = '';
      dictationLevel.value = 0;
      voiceError = 'میکروفون باز نشد.';
      _emitDictation(const DictationFailure('MIC', 'میکروفون باز نشد.'));
      _notify();
    }
  }

  Future<void> stopDictation() async {
    final ticket = _dictationTicket;
    try {
      await liveDictation.stop();
    } finally {
      if (!_disposed && ticket == _dictationTicket && dictating) {
        dictating = false;
        dictationPhase = '';
        dictationLevel.value = 0;
        _emitDictation(const DictationEnded());
        _notify();
      }
    }
  }

  Future<void> cancelDictation() async {
    _dictationTicket++;
    dictating = false;
    dictationPhase = '';
    dictationLevel.value = 0;
    try {
      await liveDictation.cancel();
    } catch (_) {}
    if (!_disposed) _notify();
  }

  Future<void> toggleDictation() async {
    if (dictating) {
      await stopDictation();
    } else {
      await startDictation();
    }
  }

  void _onDictationEvent(int ticket, DictationEvent event) {
    if (_disposed || ticket != _dictationTicket) return;
    if (event is DictationLevel) {
      dictationLevel.value = event.level.clamp(0.0, 1.0);
      return;
    }
    if (event is DictationFailure) {
      voiceError = _dictationErrorMessage(event.code, event.message);
      dictating = false;
      dictationPhase = '';
      dictationLevel.value = 0;
    } else if (event is DictationEnded) {
      dictating = false;
      dictationPhase = '';
      dictationLevel.value = 0;
    } else if (event is DictationFinal && event.text.trim().isNotEmpty) {
      dictatedText = event.text.trim();
      if (dictationPhase == 'connecting') dictationPhase = 'listening';
    } else if (event is DictationPartial && event.text.trim().isNotEmpty) {
      dictatedText = event.text.trim();
      if (dictationPhase == 'connecting') dictationPhase = 'listening';
    }
    _emitDictation(event);
    _notify();
  }

  void _emitDictation(DictationEvent event) {
    if (_dictationEvents.isClosed) return;
    _dictationEvents.add(event);
  }

  String _dictationErrorMessage(String code, String message) {
    switch (code) {
      case 'MIC':
      case 'MIC_DENIED':
        return 'MIC_DENIED';
      case 'EMPTY':
        return message.trim().isNotEmpty ? message : 'صدایی شنیده نشد.';
      case 'NETWORK':
      case 'STT':
        return 'DICTATION_RETRY';
      default:
        return message.trim().isNotEmpty ? message : 'DICTATION_RETRY';
    }
  }

  Future<void> setExecutionMode(String mode) async {
    final next = normalizeExecutionMode(mode);
    if (next == executionMode) return;
    executionMode = next;
    final preferences = await SharedPreferences.getInstance();
    await preferences.setString(_executionModeKey, next);
    _notify();
  }

  Future<void> _readExecutionMode() async {
    final preferences = await SharedPreferences.getInstance();
    executionMode = normalizeExecutionMode(
      preferences.getString(_executionModeKey),
    );
  }

  void consumeDictation() {
    dictatedText = '';
  }

  void dismissError() {
    if (errorCode == 'QUOTA_EXCEEDED' || errorCode == 'CREDIT') return;
    errorCode = null;
    errorMessage = null;
    voiceError = null;
    _notify();
  }

  void reportAttachmentError(String code) {
    errorCode = code;
    errorMessage = '';
    _notify();
  }

  Future<int> userAttachmentCount() async {
    final current = business;
    final active = conversation;
    if (current == null) return attachments.length;
    if (active == null) return attachments.length;
    try {
      final loaded = await api.attachments(
        apiKey: apiKey,
        languageCode: languageCode,
        businessId: current.id,
        conversationId: active.id,
      );
      return loaded.where((item) => !item.isGenerated).length;
    } catch (_) {
      return attachments.length;
    }
  }

  Future<bool> attachFile({
    required String filename,
    required List<int> bytes,
  }) async {
    final current = business;
    if (current == null || uploadingAttachment || !packageActive) return false;
    if (bytes.isEmpty) {
      errorCode = 'EMPTY_FILE';
      errorMessage = '';
      _notify();
      return false;
    }
    uploadingAttachment = true;
    uploadProgress = 0;
    uploadName = filename;
    errorCode = null;
    errorMessage = null;
    _notify();
    try {
      var active = conversation;
      if (active == null) {
        active = await api.createConversation(
          apiKey: apiKey,
          languageCode: languageCode,
          businessId: current.id,
        );
        if (_disposed) return false;
        conversation = active;
        conversations = [
          active,
          ...conversations.where((item) => item.id != active!.id),
        ];
      }
      final uploaded = await api.uploadAttachment(
        apiKey: apiKey,
        languageCode: languageCode,
        businessId: current.id,
        conversationId: active.id,
        filename: filename,
        bytes: bytes,
        onProgress: (value) {
          uploadProgress = value;
          _notify();
        },
      );
      if (_disposed) return false;
      attachments = [
        ...attachments.where((item) => item.id != uploaded.id),
        uploaded.isImage ? uploaded.copyWith(previewBytes: bytes) : uploaded,
      ];
      return true;
    } catch (error) {
      _capture(error);
      return false;
    } finally {
      uploadingAttachment = false;
      uploadProgress = 0;
      uploadName = '';
      _notify();
    }
  }

  Future<void> removeAttachment(IonAttachment attachment) async {
    final current = business;
    final active = conversation;
    if (current == null || active == null) return;
    attachments = attachments
        .where((item) => item.id != attachment.id)
        .toList();
    _notify();
    try {
      await api.deleteAttachment(
        apiKey: apiKey,
        languageCode: languageCode,
        businessId: current.id,
        conversationId: active.id,
        attachmentId: attachment.id,
      );
    } catch (error) {
      _capture(error);
      await _loadAttachments(current.id, active.id);
      _notify();
    }
  }

  String busySendMode = 'queue';
  bool _drainingQueue = false;

  Future<void> send(
    String content, {
    bool approveWrites = false,
    String? busySendMode,
    bool appendBubble = true,
  }) async {
    final text = content.trim();
    final current = business;
    if (current == null || !packageActive || quotaBlocked) return;
    if (sending) {
      await _sendWhileBusy(text, busySendMode ?? this.busySendMode);
      return;
    }
    if (!_drainingQueue && messages.any((message) => message.queued)) {
      if (text.isEmpty && attachments.isEmpty && !approveWrites) return;
      messages = [
        ...messages,
        IonMessage(
          role: 'user',
          content: text.isEmpty ? _composerAttachmentLabel() : text,
          queued: true,
        ),
      ];
      _clearComposerAttachments();
      _notify();
      await _drainQueuedSend();
      return;
    }
    if (text.isEmpty && !approveWrites && attachments.isEmpty) return;
    final ticket = Object();
    _ticket = ticket;
    errorCode = null;
    errorMessage = null;
    needsApproval = false;
    pendingQuestion = null;
    voice = null;
    sending = true;
    status = '';
    _notify();
    var createdThisSend = false;
    var pendingComposer = const <IonAttachment>[];
    try {
      var active = conversation;
      if (active == null) {
        active = await api.createConversation(
          apiKey: apiKey,
          languageCode: languageCode,
          businessId: current.id,
        );
        createdThisSend = true;
        if (_disposed || !identical(ticket, _ticket)) return;
        final line = plainChatTitle(text.split('\n').first);
        final titled = line.isEmpty
            ? active
            : active.copyWith(
                title: line.length > 42 ? '${line.substring(0, 42)}…' : line,
              );
        conversation = titled;
        conversations = [
          titled,
          ...conversations.where((item) => item.id != titled.id),
        ];
      }
      if (appendBubble) {
        messages = [
          ...messages,
          IonMessage(
            role: 'user',
            content: text.isEmpty ? _composerAttachmentLabel() : text,
          ),
        ];
      }
      pendingComposer = attachments;
      _clearComposerAttachments();
      _notify();
      final stream = api.send(
        apiKey: apiKey,
        languageCode: languageCode,
        businessId: current.id,
        conversationId: active.id,
        content: text.isEmpty ? 'پیوست‌های این پیام را بررسی کن.' : text,
        approveWrites: approveWrites,
        executionMode: executionMode,
        webSearchEnabled: webSearchEnabled,
        pageVisible: _pageVisible,
      );
      _createdThisSend = createdThisSend;
      _startPresenceWatch();
      _attachStream(stream, ticket, businessId: current.id);
    } catch (error) {
      if (error is WorkspaceException && error.code == 'SESSION_RUN_ACTIVE') {
        _createdThisSend = createdThisSend;
        unawaited(_resumeActiveRun(ticket: ticket, force: true));
        return;
      }
      if (attachments.isEmpty && pendingComposer.isNotEmpty) {
        attachments = pendingComposer;
      }
      sending = false;
      status = null;
      _stopPresenceWatch();
      unawaited(_stopKeepAlive());
      _capture(error);
      if (createdThisSend &&
          (errorCode == 'QUOTA_EXCEEDED' || errorCode == 'CREDIT')) {
        unawaited(_dropEmptyQuotaConversation(current.id));
      }
      _notify();
    }
  }

  void stop() {
    _ticket = Object();
    _subscription?.cancel();
    _subscription = null;
    _reconnectTimer?.cancel();
    _stallTimer?.cancel();
    _reconnectQueued = false;
    reconnecting = false;
    _liveRunId = null;
    _lastEventId = null;
    _reconnectAttempt = 0;
    _stopPresenceWatch();
    unawaited(_stopKeepAlive());
    final current = business;
    final active = conversation;
    if (current != null && active != null) {
      unawaited(
        api.cancelActiveRun(
          apiKey: apiKey,
          languageCode: languageCode,
          businessId: current.id,
          conversationId: active.id,
        ),
      );
    }
    if (!sending && status == null) return;
    sending = false;
    status = null;
    _notify();
  }

  Future<void> _sendWhileBusy(String text, String mode) async {
    final current = business;
    final active = conversation;
    if (current == null || active == null) return;
    if (text.isEmpty && attachments.isEmpty) return;
    final wantsSteer =
        mode == 'steer' && text.isNotEmpty && attachments.isEmpty;
    if (wantsSteer) {
      try {
        final delivered = await api.steer(
          apiKey: apiKey,
          languageCode: languageCode,
          businessId: current.id,
          conversationId: active.id,
          content: text,
        );
        if (delivered) {
          final already = messages.any(
            (message) =>
                message.fromUser && message.content == text && !message.queued,
          );
          if (!already) {
            messages = [...messages, IonMessage(role: 'user', content: text)];
          }
          _notify();
          return;
        }
      } catch (_) {
        // اگر ارسال وسط کار نرسید، پیام در صف می‌ماند.
      }
    }
    messages = [
      ...messages,
      IonMessage(
        role: 'user',
        content: text.isEmpty ? _composerAttachmentLabel() : text,
        queued: true,
      ),
    ];
    _clearComposerAttachments();
    _notify();
  }

  Future<void> _drainQueuedSend() async {
    if (_drainingQueue || sending) return;
    final index = messages.indexWhere((message) => message.queued);
    if (index < 0) return;
    final next = messages[index];
    _drainingQueue = true;
    messages = [
      for (var i = 0; i < messages.length; i++)
        if (i == index) next.copyWith(queued: false) else messages[i],
    ];
    _notify();
    try {
      await send(next.content, busySendMode: 'queue', appendBubble: false);
    } finally {
      _drainingQueue = false;
    }
  }

  Future<void> archiveConversation(IonConversation target) async {
    archivedIds = {...archivedIds, target.id};
    if (conversation?.id == target.id) startNewChat();
    await _saveArchive();
    _notify();
  }

  Future<void> unarchiveConversation(IonConversation target) async {
    archivedIds = {...archivedIds}..remove(target.id);
    await _saveArchive();
    _notify();
  }

  Future<void> _dropEmptyQuotaConversation(int businessId) async {
    if (_disposed || business?.id != businessId) return;
    final active = conversation;
    if (active == null) return;
    final hasAssistant = messages.any(
      (message) => !message.fromUser && message.content.trim().isNotEmpty,
    );
    if (hasAssistant) return;
    await deleteConversation(active);
  }

  Future<void> deleteConversation(IonConversation target) async {
    final current = business;
    if (current == null) return;
    if (conversation?.id == target.id) startNewChat();
    conversations = conversations
        .where((item) => item.id != target.id)
        .toList();
    archivedIds = {...archivedIds}..remove(target.id);
    unawaited(_saveArchive());
    _notify();
    try {
      await api.deleteConversation(
        apiKey: apiKey,
        languageCode: languageCode,
        businessId: current.id,
        conversationId: target.id,
      );
    } catch (error) {
      _capture(error);
      _notify();
      await _loadConversations(current.id);
    } finally {
      conversations = conversations
          .where((item) => item.id != target.id)
          .toList();
      if (conversation?.id == target.id) startNewChat();
      _notify();
    }
  }

  @override
  void dispose() {
    _disposed = true;
    _dictationTicket++;
    dictating = false;
    dictationPhase = '';
    dictationLevel.dispose();
    unawaited(liveDictation.cancel());
    unawaited(_dictationEvents.close());
    if (sending || conversation != null) {
      _pageVisible = false;
      unawaited(_reportPresenceHidden());
    }
    _stopPresenceWatch();
    _reconnectTimer?.cancel();
    _stallTimer?.cancel();
    _reconnectQueued = false;
    _networkSub?.cancel();
    unawaited(_stopKeepAlive());
    if (_observingLifecycle) {
      WidgetsBinding.instance.removeObserver(this);
      _observingLifecycle = false;
    }
    _searchTimer?.cancel();
    _liveListTimer?.cancel();
    _creditsTimer?.cancel();
    _subscription?.cancel();
    super.dispose();
  }

  void _onVoiceEvent(int ticket, Map<String, dynamic> event) {
    if (_disposed || ticket != _voiceTicket) return;
    final type = event['type']?.toString();
    if (type == 'transcript_partial' || type == 'transcript_final') {
      voiceTranscript = event['text']?.toString().trim() ?? voiceTranscript;
      voiceStatus = type == 'transcript_final' ? 'thinking' : 'listening';
    } else if (type == 'assistant_text_delta') {
      voiceReply += event['text']?.toString() ?? '';
      voiceStatus = 'speaking';
    } else if (type == 'assistant_done') {
      final text = event['text']?.toString().trim() ?? '';
      if (text.isNotEmpty) voiceReply = text;
      voiceStatus = 'listening';
    } else if (type == 'voice_status') {
      voiceStatus = event['phase']?.toString() ?? voiceStatus;
    } else if (type == 'voice_output') {
      final nextVoice = event['voice_id']?.toString().trim() ?? '';
      if (nextVoice.isNotEmpty) voiceId = nextVoice;
      final nextSpeed = event['speed'];
      if (nextSpeed is num) voiceSpeed = nextSpeed.toDouble();
    } else if (type == 'started' || type == 'ready') {
      voiceStatus = 'listening';
      final startedVoice = event['voice_id']?.toString().trim() ?? '';
      if (startedVoice.isNotEmpty) voiceId = startedVoice;
    }
    _notify();
  }

  void _onVoiceFailure(int ticket, String message) {
    if (_disposed || ticket != _voiceTicket) return;
    final text = message.trim();
    voiceError = text.isEmpty ? 'گفتگوی صوتی قطع شد.' : text;
    _notify();
  }

  Future<void> _reloadMessages(int businessId, int conversationId) async {
    try {
      final loaded = await api.messages(
        apiKey: apiKey,
        languageCode: languageCode,
        businessId: businessId,
        conversationId: conversationId,
      );
      if (_disposed ||
          business?.id != businessId ||
          conversation?.id != conversationId)
        return;
      messages = loaded;
      await _loadAttachments(businessId, conversationId);
      await _loadTodos(businessId, conversationId);
      _notify();
    } catch (_) {}
  }

  Future<void> _loadTodos(int businessId, int conversationId) async {
    try {
      final loaded = await api.sessionTodos(
        apiKey: apiKey,
        languageCode: languageCode,
        businessId: businessId,
        conversationId: conversationId,
      );
      if (_disposed ||
          business?.id != businessId ||
          conversation?.id != conversationId) {
        return;
      }
      todos = loaded;
    } catch (_) {}
  }

  Future<void> _loadAttachments(int businessId, int conversationId) async {
    try {
      final loaded = await api.attachments(
        apiKey: apiKey,
        languageCode: languageCode,
        businessId: businessId,
        conversationId: conversationId,
      );
      final withPreview = <IonAttachment>[];
      for (final item in loaded) {
        if (!item.isImage) {
          withPreview.add(item);
          continue;
        }
        try {
          final bytes = await api.downloadAttachment(
            apiKey: apiKey,
            languageCode: languageCode,
            businessId: businessId,
            conversationId: conversationId,
            attachmentId: item.id,
          );
          withPreview.add(item.copyWith(previewBytes: bytes));
        } catch (_) {
          withPreview.add(item);
        }
      }
      if (_disposed ||
          business?.id != businessId ||
          conversation?.id != conversationId) {
        return;
      }
      generatedFiles = [
        for (final item in withPreview)
          if (item.isGenerated) item,
      ];
      final userFiles = [
        for (final item in withPreview)
          if (!item.isGenerated) item,
      ];
      // Composer chips are pending files for the next send. After a user
      // message exists they stay on the session for the model, but must not
      // reappear as attached in the input.
      if (!messages.any((message) => message.fromUser)) {
        attachments = userFiles;
      }
    } catch (_) {}
  }

  String _composerAttachmentLabel() {
    return attachments.map((item) => item.filename).join('، ');
  }

  void _clearComposerAttachments() {
    if (attachments.isEmpty) return;
    attachments = const [];
  }

  List<IonAttachment> generatedFilesFor(IonMessage message) {
    if (message.fromUser) return const [];
    final matched = [
      for (final item in generatedFiles)
        if (message.id != null && item.messageId == message.id) item,
    ];
    if (matched.isNotEmpty) return matched;
    IonMessage? lastAssistant;
    for (final item in messages) {
      if (!item.fromUser) lastAssistant = item;
    }
    if (lastAssistant == null || lastAssistant != message) return const [];
    return [
      for (final item in generatedFiles)
        if (item.messageId == null || item.messageId == message.id) item,
    ];
  }

  Future<void> downloadGeneratedFile(IonAttachment file) async {
    final current = business;
    final active = conversation;
    if (current == null || active == null) return;
    try {
      final bytes = await api.downloadAttachment(
        apiKey: apiKey,
        languageCode: languageCode,
        businessId: current.id,
        conversationId: active.id,
        attachmentId: file.id,
      );
      await FilePicker.platform.saveFile(
        fileName: file.filename,
        bytes: Uint8List.fromList(bytes),
      );
    } catch (error) {
      _capture(error);
      _notify();
    }
  }

  Future<void> _loadBusiness(int businessId) async {
    await _loadArchive(businessId);
    await Future.wait([
      _loadConversations(businessId),
      _loadSuggestions(businessId),
      _loadPackage(businessId),
    ]);
    _liveListTimer?.cancel();
    _liveListTimer = Timer.periodic(const Duration(seconds: 4), (_) {
      if (_disposed || business?.id != businessId) return;
      final watching = sending ||
          voice == VoiceMode.live ||
          conversations.any((item) => item.live);
      if (watching) unawaited(_loadConversations(businessId));
    });
  }

  String _archiveKey(int businessId) => '$_archivePreferencePrefix$businessId';

  Future<void> _loadArchive(int businessId) async {
    final preferences = await SharedPreferences.getInstance();
    archivedIds = {
      for (final value
          in preferences.getStringList(_archiveKey(businessId)) ??
              const <String>[])
        if (int.tryParse(value) != null) int.parse(value),
    };
  }

  Future<void> _saveArchive() async {
    final current = business;
    if (current == null) return;
    final preferences = await SharedPreferences.getInstance();
    await preferences.setStringList(_archiveKey(current.id), [
      for (final id in archivedIds) '$id',
    ]);
  }

  Future<void> _loadPackage(int businessId) async {
    try {
      final access = await api.access(
        apiKey: apiKey,
        languageCode: languageCode,
        businessId: businessId,
      );
      if (_disposed || business?.id != businessId) return;
      packageActive = access.active;
      packageName = access.planName;
      packageSource = access.source;
      credits = access.credits;
      final offer = await api.offer(
        apiKey: apiKey,
        languageCode: languageCode,
        businessId: businessId,
      );
      if (_disposed || business?.id != businessId) return;
      plans = offer.plans;
      walletBalance = offer.balance;
      walletCurrency = offer.currency;
      gateways = offer.gateways;
      _creditsTimer?.cancel();
      _creditsTimer = Timer.periodic(const Duration(seconds: 20), (_) {
        unawaited(refreshCredits());
      });
    } catch (error) {
      if (_disposed || business?.id != businessId) return;
      packageActive = false;
      _capture(error);
    } finally {
      if (!_disposed && business?.id == businessId) {
        packageResolved = true;
        _notify();
      }
    }
  }

  Future<void> purchase({
    required int planId,
    required String period,
    int? gatewayId,
  }) async {
    final current = business;
    if (current == null || purchasing) return;
    purchasing = true;
    errorCode = null;
    errorMessage = null;
    _notify();
    try {
      final result = await api.checkout(
        apiKey: apiKey,
        languageCode: languageCode,
        businessId: current.id,
        planId: planId,
        period: period,
        gatewayId: gatewayId,
      );
      if (_disposed || business?.id != current.id) return;
      walletCurrency = result.currency.isEmpty
          ? walletCurrency
          : result.currency;
      if (result.active) {
        packageActive = true;
        paymentUrl = '';
        await _loadPackage(current.id);
      } else {
        paymentUrl = result.paymentUrl;
      }
    } catch (error) {
      _capture(error);
    } finally {
      purchasing = false;
      _notify();
    }
  }

  Future<void> refreshCredits() async {
    final current = business;
    if (current == null || _disposed) return;
    try {
      final next = await api.credits(
        apiKey: apiKey,
        languageCode: languageCode,
        businessId: current.id,
      );
      if (_disposed || business?.id != current.id) return;
      credits = next;
      if (next.planName.isNotEmpty) packageName = next.planName;
      if (next.source.isNotEmpty) packageSource = next.source;
      final stillBlocked = (next.blockedWindow ?? '').trim().isNotEmpty;
      if (!stillBlocked &&
          (errorCode == 'QUOTA_EXCEEDED' || errorCode == 'CREDIT')) {
        errorCode = null;
        errorMessage = null;
      }
      _notify();
    } catch (_) {}
  }

  Future<void> confirmPayment() async {
    final current = business;
    if (current == null || purchasing) return;
    purchasing = true;
    errorCode = null;
    errorMessage = null;
    _notify();
    try {
      await _loadPackage(current.id);
      if (_disposed || business?.id != current.id) return;
      if (packageSource == 'paid' || packageSource == 'byok') {
        paymentUrl = '';
      } else {
        errorCode = 'PAYMENT_PENDING';
        errorMessage = '';
      }
    } catch (error) {
      _capture(error);
    } finally {
      purchasing = false;
      _notify();
    }
  }

  Future<void> openPayment() async {
    final url = paymentUrl.trim();
    if (url.isEmpty) return;
    final opener = openUrl;
    final uri = Uri.tryParse(url);
    if (uri == null) return;
    if (opener != null) {
      await opener(uri);
      return;
    }
    await launchPackageUrl(uri);
  }

  Future<void> _loadConversations(int businessId) async {
    try {
      final list = await api.conversations(
        apiKey: apiKey,
        languageCode: languageCode,
        businessId: businessId,
        search: search,
      );
      if (_disposed || business?.id != businessId) return;
      final active = conversation;
      conversations = [for (final item in list) _preferTitle(item, active)];
      if (active != null) {
        for (final item in conversations) {
          if (item.id == active.id) conversation = item;
        }
      }
    } catch (error) {
      _capture(error);
    }
    _notify();
  }

  Future<void> _loadSuggestions(int businessId) async {
    try {
      final list = await api.suggestions(
        apiKey: apiKey,
        languageCode: languageCode,
        businessId: businessId,
      );
      if (_disposed || business?.id != businessId) return;
      suggestions = list;
    } catch (_) {
      if (_disposed || business?.id != businessId) return;
      suggestions = const [];
    }
  }

  void _onEvent(Object ticket, IonChatEvent event) {
    if (!identical(ticket, _ticket) || _disposed) return;
    _noteCursor(event);
    switch (event.kind) {
      case IonChatEventKind.heartbeat:
      case IonChatEventKind.run:
        _notify();
        return;
      case IonChatEventKind.delta:
        final current = [...messages];
        if (current.isNotEmpty &&
            !current.last.fromUser &&
            (current.last.pending || reconnecting)) {
          final last = current.removeLast();
          current.add(
            last.copyWith(content: last.content + event.text, pending: true),
          );
        } else {
          current.add(
            IonMessage(role: 'assistant', content: event.text, pending: true),
          );
        }
        messages = current;
        status = null;
      case IonChatEventKind.subagent:
        messages = _withSubagent(
          messages,
          IonSubagentCard(
            id: event.subagentId,
            goal: event.subagentGoal,
            state: event.subagentState,
          ),
        );
      case IonChatEventKind.status:
        if (event.text.isNotEmpty) status = event.text;
      case IonChatEventKind.approval:
        needsApproval = true;
      case IonChatEventKind.todos:
        if (event.todos != null) todos = event.todos!;
      case IonChatEventKind.question:
        pendingQuestion = event.question;
      case IonChatEventKind.error:
        if (_recoverableStreamError(event)) {
          if (event.canContinue && (_liveRunId ?? event.runId).isNotEmpty) {
            unawaited(_continueLiveRun(ticket));
            return;
          }
          _beginReconnect(ticket);
          return;
        }
        sending = false;
        status = null;
        reconnecting = false;
        _stopPresenceWatch();
        unawaited(_stopKeepAlive());
        errorCode = event.code.isEmpty ? 'CHAT_ERROR' : event.code;
        errorMessage = event.text;
        if (errorCode == 'NO_ACTIVE_SUBSCRIPTION') {
          packageActive = false;
          final current = business;
          if (current != null) unawaited(_loadPackage(current.id));
        }
        if (errorCode == 'QUOTA_EXCEEDED' || errorCode == 'CREDIT') {
          final current = business;
          if (current != null) {
            unawaited(_dropEmptyQuotaConversation(current.id));
          }
          unawaited(refreshCredits());
        }
      case IonChatEventKind.steer:
        final text = event.text.trim();
        if (text.isEmpty) break;
        final already = messages.any(
          (message) =>
              message.fromUser && message.content == text && !message.queued,
        );
        if (!already) {
          messages = [...messages, IonMessage(role: 'user', content: text)];
        }
      case IonChatEventKind.done:
        sending = false;
        status = null;
        reconnecting = false;
        _liveRunId = null;
        _lastEventId = null;
        _reconnectAttempt = 0;
        _stallTimer?.cancel();
        unawaited(_stopKeepAlive());
        needsApproval = event.needsApproval || needsApproval;
        if (event.question != null && !event.question!.isEmpty) {
          pendingQuestion = event.question;
        }
        if (event.activatedSkills.isNotEmpty) {
          activatedSkills = event.activatedSkills;
        }
        if (event.text.trim().isNotEmpty) {
          errorCode = 'CHAT_NOTICE';
          errorMessage = event.text.trim();
        }
        messages = [
          for (final message in messages) message.copyWith(pending: false),
        ];
        final current = business;
        final active = conversation;
        if (messages.any((message) => message.queued)) {
          unawaited(_drainQueuedSend());
        } else if (current != null && active != null) {
          unawaited(_reloadMessages(current.id, active.id));
          unawaited(_loadTodos(current.id, active.id));
        }
    }
    _notify();
  }

  List<IonMessage> _withSubagent(
    List<IonMessage> current,
    IonSubagentCard card,
  ) {
    if (card.id.isEmpty) return current;
    final next = [...current];
    if (next.isNotEmpty && !next.last.fromUser) {
      final last = next.removeLast();
      next.add(
        last.copyWith(subagents: upsertSubagentCard(last.subagents, card)),
      );
      return next;
    }
    next.add(
      IonMessage(
        role: 'assistant',
        content: '',
        pending: true,
        subagents: [card],
      ),
    );
    return next;
  }

  IonConversation _preferTitle(
    IonConversation incoming,
    IonConversation? active,
  ) {
    if (active == null || incoming.id != active.id) return incoming;
    if (incoming.title.isNotEmpty && incoming.title != _genericServerTitle) {
      return incoming;
    }
    if (active.title.isEmpty || active.title == _genericServerTitle)
      return incoming;
    return incoming.copyWith(title: active.title);
  }

  void _noteCursor(IonChatEvent event) {
    _lastStreamAt = DateTime.now();
    if (reconnecting) {
      reconnecting = false;
      _reconnectAttempt = 0;
      if (status == 'reconnecting') status = '';
    }
    if (event.eventId != null && event.eventId! > (_lastEventId ?? 0)) {
      _lastEventId = event.eventId;
    }
    if (event.runId.isNotEmpty) _liveRunId = event.runId;
  }

  bool _recoverableStreamError(IonChatEvent event) {
    if (event.code == 'RUN_CANCELLED' ||
        event.code == 'QUOTA_EXCEEDED' ||
        event.code == 'CREDIT' ||
        event.code == 'MODEL_NOT_ALLOWED' ||
        event.code == 'NO_ACTIVE_SUBSCRIPTION') {
      return false;
    }
    return event.canContinue || _recoverableRunCodes.contains(event.code);
  }

  bool _isNetworkError(Object error) {
    if (error is WorkspaceException) return error.code == 'NETWORK';
    return true;
  }

  void _attachStream(
    Stream<IonChatEvent> stream,
    Object ticket, {
    required int businessId,
  }) {
    _subscription?.cancel();
    _startPresenceWatch();
    _armStallWatch(ticket);
    unawaited(_startKeepAlive());
    _subscription = stream.listen(
      (event) => _onEvent(ticket, event),
      onError: (Object error) {
        if (!identical(ticket, _ticket) || _disposed) return;
        if (!_pageVisible) unawaited(_reportPresenceHidden());
        if (_isNetworkError(error)) {
          _beginReconnect(ticket);
          return;
        }
        sending = false;
        status = null;
        reconnecting = false;
        _stopPresenceWatch();
        unawaited(_stopKeepAlive());
        _capture(error);
        if (_createdThisSend &&
            (errorCode == 'QUOTA_EXCEEDED' || errorCode == 'CREDIT')) {
          unawaited(_dropEmptyQuotaConversation(businessId));
        }
        _notify();
      },
      onDone: () {
        if (!identical(ticket, _ticket) || _disposed) return;
        if (sending) {
          if (!_pageVisible) unawaited(_reportPresenceHidden());
          if ((_liveRunId ?? '').isNotEmpty || _reconnectAttempt > 0) {
            _beginReconnect(ticket);
            return;
          }
          sending = false;
          status = null;
          reconnecting = false;
          _notify();
        }
        _stopPresenceWatch();
        _stallTimer?.cancel();
        unawaited(_stopKeepAlive());
        if (messages.any((message) => message.queued)) {
          unawaited(_drainQueuedSend());
        }
        unawaited(_loadConversations(businessId));
      },
    );
  }

  void _armStallWatch(Object ticket) {
    _stallTimer?.cancel();
    _lastStreamAt = DateTime.now();
    _stallTimer = Timer.periodic(const Duration(seconds: 4), (_) {
      if (!identical(ticket, _ticket) || _disposed || !sending) {
        _stallTimer?.cancel();
        return;
      }
      final last = _lastStreamAt;
      if (last == null) return;
      if (DateTime.now().difference(last) >= stallTimeout) {
        _beginReconnect(ticket);
      }
    });
  }

  void _beginReconnect(Object ticket) {
    if (!identical(ticket, _ticket) || _disposed) return;
    _subscription?.cancel();
    _subscription = null;
    if (_reconnectQueued || _reconnectTimer?.isActive == true) return;
    if (_reconnectAttempt >= ionMaxReconnectAttempts) {
      _failNetwork();
      return;
    }
    reconnecting = true;
    sending = true;
    status = 'reconnecting';
    if (errorCode == 'NETWORK') {
      errorCode = null;
      errorMessage = null;
    }
    _notify();
    final delay = _reconnectDelay(_reconnectAttempt);
    _reconnectAttempt += 1;
    void run() {
      _reconnectQueued = false;
      unawaited(_attemptReconnect(ticket));
    }

    if (delay <= Duration.zero) {
      _reconnectQueued = true;
      scheduleMicrotask(run);
      return;
    }
    _reconnectQueued = true;
    _reconnectTimer = Timer(delay, run);
  }

  Future<void> _attemptReconnect(Object ticket) async {
    if (!identical(ticket, _ticket) || _disposed) return;
    final current = business;
    final active = conversation;
    if (current == null || active == null) {
      _failNetwork();
      return;
    }
    var runId = _liveRunId ?? '';
    var lastEventId = _lastEventId;
    var shouldContinue = false;
    if (runId.isEmpty) {
      try {
        final live = await api.activeRun(
          apiKey: apiKey,
          languageCode: languageCode,
          businessId: current.id,
          conversationId: active.id,
        );
        if (!identical(ticket, _ticket) || _disposed) return;
        if (live == null || live.runId.isEmpty) {
          await _reloadMessages(current.id, active.id);
          sending = false;
          reconnecting = false;
          status = null;
          unawaited(_stopKeepAlive());
          _notify();
          return;
        }
        runId = live.runId;
        _liveRunId = runId;
        shouldContinue = !live.live && live.canContinue;
        lastEventId ??= ionReplayCursor(
          uiHasAssistantPartial: messages.isNotEmpty && !messages.last.fromUser,
          serverLastEventId: live.lastEventId,
        );
        _lastEventId = lastEventId;
      } catch (error) {
        if (!identical(ticket, _ticket) || _disposed) return;
        if (_isNetworkError(error)) {
          _beginReconnect(ticket);
          return;
        }
        _failNetwork();
        return;
      }
    }
    reconnecting = true;
    sending = true;
    status = 'reconnecting';
    _notify();
    final stream = shouldContinue
        ? api.continueRun(
            apiKey: apiKey,
            languageCode: languageCode,
            businessId: current.id,
            conversationId: active.id,
            runId: runId,
            lastEventId: lastEventId,
            executionMode: executionMode,
            webSearchEnabled: webSearchEnabled,
          )
        : api.subscribeRun(
            apiKey: apiKey,
            languageCode: languageCode,
            businessId: current.id,
            conversationId: active.id,
            runId: runId,
            lastEventId: lastEventId,
          );
    _attachStream(stream, ticket, businessId: current.id);
  }

  Future<void> _continueLiveRun(Object ticket) async {
    if (!identical(ticket, _ticket) || _disposed) return;
    final current = business;
    final active = conversation;
    final runId = _liveRunId ?? '';
    if (current == null || active == null || runId.isEmpty) {
      _beginReconnect(ticket);
      return;
    }
    reconnecting = true;
    sending = true;
    status = 'reconnecting';
    _notify();
    final stream = api.continueRun(
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: current.id,
      conversationId: active.id,
      runId: runId,
      lastEventId: _lastEventId,
      executionMode: executionMode,
      webSearchEnabled: webSearchEnabled,
    );
    _attachStream(stream, ticket, businessId: current.id);
  }

  Future<void> _resumeActiveRun({Object? ticket, bool force = false}) async {
    if (_disposed) return;
    if (sending && !force) return;
    final current = business;
    final active = conversation;
    if (current == null || active == null || apiKey.isEmpty) return;
    IonActiveRun? live;
    try {
      live = await api.activeRun(
        apiKey: apiKey,
        languageCode: languageCode,
        businessId: current.id,
        conversationId: active.id,
      );
    } catch (_) {
      return;
    }
    if (_disposed || sending || conversation?.id != active.id) return;
    if (live == null || live.runId.isEmpty) return;
    if (!live.live && !live.canContinue) return;
    final nextTicket = ticket ?? Object();
    _ticket = nextTicket;
    _liveRunId = live.runId;
    _lastEventId = ionReplayCursor(
      uiHasAssistantPartial: messages.isNotEmpty && !messages.last.fromUser,
      serverLastEventId: live.lastEventId,
    );
    _reconnectAttempt = 0;
    sending = true;
    reconnecting = true;
    status = 'reconnecting';
    errorCode = null;
    errorMessage = null;
    _notify();
    final stream = live.live
        ? api.subscribeRun(
            apiKey: apiKey,
            languageCode: languageCode,
            businessId: current.id,
            conversationId: active.id,
            runId: live.runId,
            lastEventId: _lastEventId,
          )
        : api.continueRun(
            apiKey: apiKey,
            languageCode: languageCode,
            businessId: current.id,
            conversationId: active.id,
            runId: live.runId,
            lastEventId: _lastEventId,
            executionMode: executionMode,
            webSearchEnabled: webSearchEnabled,
          );
    _attachStream(stream, nextTicket, businessId: current.id);
  }

  void _failNetwork() {
    sending = false;
    reconnecting = false;
    _reconnectQueued = false;
    status = null;
    errorCode = 'NETWORK';
    errorMessage = '';
    _stopPresenceWatch();
    _stallTimer?.cancel();
    unawaited(_stopKeepAlive());
    _notify();
  }

  Future<void> _startKeepAlive() async {
    if (_keepAliveOn) return;
    _keepAliveOn = true;
    final l10n = lookupAppLocalizations(Locale(languageCode));
    await keepAlive.start(title: l10n.appTitle, body: l10n.runKeepAliveBody);
  }

  Future<void> _stopKeepAlive() async {
    if (!_keepAliveOn) return;
    _keepAliveOn = false;
    await keepAlive.stop();
  }

  void _capture(Object error) {
    if (error is WorkspaceException) {
      errorCode = error.code;
      errorMessage = error.message;
      if (error.code == 'NO_ACTIVE_SUBSCRIPTION') {
        packageActive = false;
        final current = business;
        if (current != null) unawaited(_loadPackage(current.id));
      }
      return;
    }
    errorCode = 'NETWORK';
    errorMessage = '';
  }

  void _notify() {
    if (!_disposed) notifyListeners();
  }
}
