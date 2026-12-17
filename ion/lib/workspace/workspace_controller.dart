import 'dart:async';

import 'package:ion/shell/package_url.dart';
import 'package:ion/workspace/workspace_api.dart';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

const String _businessPreferenceKey = 'ion_business_id';
const String _genericServerTitle = 'گفتگوی جدید';

enum VoiceMode { dictate, live }

class WorkspaceController extends ChangeNotifier {
  WorkspaceController({required this.api, required this.apiKey});

  final WorkspaceApi api;
  String apiKey;
  String languageCode = 'fa';

  List<IonBusiness> businesses = const [];
  IonBusiness? business;
  List<IonConversation> conversations = const [];
  IonConversation? conversation;
  List<IonMessage> messages = const [];
  List<IonSuggestion> suggestions = const [];
  String search = '';
  String? status;
  String? errorCode;
  String? errorMessage;
  bool loading = true;
  bool loadingMessages = false;
  bool sending = false;
  bool needsApproval = false;
  bool packageResolved = false;
  bool packageActive = false;
  String packageName = '';
  List<IonPlan> plans = const [];
  double walletBalance = 0;
  String walletCurrency = '';
  List<IonGateway> gateways = const [];
  bool purchasing = false;
  String paymentUrl = '';
  VoiceMode? voice;
  Future<void> Function(Uri uri)? openUrl;

  bool _disposed = false;
  Object _ticket = Object();
  StreamSubscription<IonChatEvent>? _subscription;
  Timer? _searchTimer;

  bool get hasBusiness => business != null;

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
    loading = true;
    errorCode = null;
    errorMessage = null;
    _notify();
    try {
      final list = await api.businesses(apiKey: apiKey, languageCode: languageCode);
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
        await _loadBusiness(chosen.id);
      } else {
        conversations = const [];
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
    plans = const [];
    paymentUrl = '';
    final preferences = await SharedPreferences.getInstance();
    await preferences.setInt(_businessPreferenceKey, next.id);
    _notify();
    await _loadBusiness(next.id);
    _notify();
  }

  Future<void> selectConversation(IonConversation next) async {
    if (sending) stop();
    conversation = next;
    messages = const [];
    needsApproval = false;
    voice = null;
    loadingMessages = true;
    errorCode = null;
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
    needsApproval = false;
    voice = null;
    errorCode = null;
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

  void showVoice(VoiceMode mode) {
    if (!hasBusiness || sending || !packageActive) return;
    voice = mode;
    _notify();
  }

  void hideVoice() {
    if (voice == null) return;
    voice = null;
    _notify();
  }

  Future<void> send(String content, {bool approveWrites = false}) async {
    final text = content.trim();
    final current = business;
    if (current == null || sending || !packageActive) return;
    if (text.isEmpty && !approveWrites) return;
    final ticket = Object();
    _ticket = ticket;
    errorCode = null;
    needsApproval = false;
    voice = null;
    sending = true;
    status = '';
    _notify();
    try {
      var active = conversation;
      if (active == null) {
        active = await api.createConversation(
          apiKey: apiKey,
          languageCode: languageCode,
          businessId: current.id,
        );
        if (_disposed || !identical(ticket, _ticket)) return;
        final line = text.split('\n').first.trim();
        final titled = line.isEmpty
            ? active
            : active.copyWith(title: line.length > 42 ? '${line.substring(0, 42)}…' : line);
        conversation = titled;
        conversations = [titled, ...conversations.where((item) => item.id != titled.id)];
      }
      messages = [
        ...messages,
        IonMessage(role: 'user', content: text.isEmpty ? content : text),
      ];
      _notify();
      final stream = api.send(
        apiKey: apiKey,
        languageCode: languageCode,
        businessId: current.id,
        conversationId: active.id,
        content: text,
        approveWrites: approveWrites,
      );
      _subscription = stream.listen(
        (event) => _onEvent(ticket, event),
        onError: (Object error) {
          if (!identical(ticket, _ticket) || _disposed) return;
          sending = false;
          status = null;
          _capture(error);
          _notify();
        },
        onDone: () {
          if (!identical(ticket, _ticket) || _disposed) return;
          if (sending) {
            sending = false;
            status = null;
            _notify();
          }
          unawaited(_loadConversations(current.id));
        },
      );
    } catch (error) {
      sending = false;
      status = null;
      _capture(error);
      _notify();
    }
  }

  void stop() {
    _ticket = Object();
    _subscription?.cancel();
    _subscription = null;
    if (!sending && status == null) return;
    sending = false;
    status = null;
    _notify();
  }

  Future<void> deleteConversation(IonConversation target) async {
    final current = business;
    if (current == null) return;
    if (conversation?.id == target.id) startNewChat();
    conversations = conversations.where((item) => item.id != target.id).toList();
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
    }
  }

  @override
  void dispose() {
    _disposed = true;
    _searchTimer?.cancel();
    _subscription?.cancel();
    super.dispose();
  }

  Future<void> _loadBusiness(int businessId) async {
    await Future.wait([
      _loadConversations(businessId),
      _loadSuggestions(businessId),
      _loadPackage(businessId),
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
      if (!access.active) {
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
      }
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
      walletCurrency = result.currency.isEmpty ? walletCurrency : result.currency;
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
      conversations = [
        for (final item in list) _preferTitle(item, active),
      ];
      if (active != null) {
        for (final item in conversations) {
          if (item.id == active.id) conversation = item;
        }
      }
      errorCode = null;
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
    switch (event.kind) {
      case IonChatEventKind.delta:
        final current = [...messages];
        if (current.isNotEmpty && !current.last.fromUser && current.last.pending) {
          final last = current.removeLast();
          current.add(last.copyWith(content: last.content + event.text));
        } else {
          current.add(IonMessage(role: 'assistant', content: event.text, pending: true));
        }
        messages = current;
        status = null;
      case IonChatEventKind.status:
        if (event.text.isNotEmpty) status = event.text;
      case IonChatEventKind.approval:
        needsApproval = true;
      case IonChatEventKind.error:
        sending = false;
        status = null;
        errorCode = event.text.isEmpty ? 'HTTP_ERROR' : event.text;
        errorMessage = '';
        if (errorCode == 'NO_ACTIVE_SUBSCRIPTION') {
          packageActive = false;
          final current = business;
          if (current != null) unawaited(_loadPackage(current.id));
        }
      case IonChatEventKind.done:
        sending = false;
        status = null;
        needsApproval = event.needsApproval || needsApproval;
        messages = [
          for (final message in messages) message.copyWith(pending: false),
        ];
    }
    _notify();
  }

  IonConversation _preferTitle(IonConversation incoming, IonConversation? active) {
    if (active == null || incoming.id != active.id) return incoming;
    if (incoming.title.isNotEmpty && incoming.title != _genericServerTitle) {
      return incoming;
    }
    if (active.title.isEmpty || active.title == _genericServerTitle) return incoming;
    return incoming.copyWith(title: active.title);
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
