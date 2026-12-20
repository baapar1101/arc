import 'dart:async';

import 'package:ion/workspace/workspace_api.dart';

class FakeWorkspaceApi implements WorkspaceApi {
  FakeWorkspaceApi({
    this.businessesResult = const [],
    this.conversationsResult = const [],
    this.messagesResult = const [],
    this.suggestionsResult = const [],
    this.events = const [],
    this.packageActive = true,
    this.packageSource = 'free',
    this.plans = const [],
    this.balance = 0,
    this.currency = '',
    this.gateways = const [],
    this.checkoutResult = const IonCheckout(active: true),
    this.checkoutDelay = Duration.zero,
    this.creditsResult,
  });

  List<IonBusiness> businessesResult;
  List<IonConversation> conversationsResult;
  List<IonMessage> messagesResult;
  List<IonSuggestion> suggestionsResult;
  List<IonAttachment> attachmentsResult = [];
  List<IonChatEvent> events;
  bool packageActive;
  String packageSource;
  List<IonPlan> plans;
  double balance;
  String currency;
  List<IonGateway> gateways;
  IonCheckout checkoutResult;
  Duration checkoutDelay;
  IonCredits? creditsResult;
  String transcript = 'سلام از صدا';
  final sent = <String>[];
  String lastExecutionMode = '';
  bool lastApproveWrites = false;
  bool lastWebSearchEnabled = true;
  bool lastPageVisible = true;
  final presenceReports = <bool>[];
  IonCompletionNotify notifySettings = const IonCompletionNotify(
    telegramLinked: true,
    baleLinked: true,
    emailVerified: true,
    email: 'user@example.com',
    emailEnabled: true,
  );
  final purchased = <int>[];

  @override
  Future<List<IonBusiness>> businesses({
    required String apiKey,
    required String languageCode,
  }) async {
    return businessesResult;
  }

  @override
  Future<IonBusiness> createBusiness({
    required String apiKey,
    required String languageCode,
    required String name,
    required String businessType,
    required String businessField,
  }) async {
    final created = IonBusiness(id: 101, name: name);
    businessesResult = [created, ...businessesResult];
    return created;
  }

  @override
  Future<IonBusiness> createBusinessFromDescription({
    required String apiKey,
    required String languageCode,
    required String description,
  }) async {
    final created = IonBusiness(id: 102, name: description.trim());
    businessesResult = [created, ...businessesResult];
    return created;
  }

  @override
  Future<List<IonConversation>> conversations({
    required String apiKey,
    required String languageCode,
    required int businessId,
    String search = '',
  }) async {
    if (search.isEmpty) return conversationsResult;
    return [
      for (final item in conversationsResult)
        if (item.title.contains(search)) item,
    ];
  }

  @override
  Future<IonConversation> createConversation({
    required String apiKey,
    required String languageCode,
    required int businessId,
  }) async {
    final created = IonConversation(
      id: 9,
      title: 'گفتگوی جدید',
      businessId: businessId,
      updatedAt: DateTime.now(),
    );
    conversationsResult = [created, ...conversationsResult];
    return created;
  }

  @override
  Future<void> deleteConversation({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
  }) async {
    conversationsResult =
        conversationsResult.where((item) => item.id != conversationId).toList();
  }

  @override
  Future<List<IonMessage>> messages({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
  }) async {
    return messagesResult;
  }

  @override
  Future<List<IonSuggestion>> suggestions({
    required String apiKey,
    required String languageCode,
    required int businessId,
  }) async {
    return suggestionsResult;
  }

  @override
  Future<IonAccess> access({
    required String apiKey,
    required String languageCode,
    required int businessId,
  }) async {
    final credits = creditsResult ??
        IonCredits(
          planName: packageActive
              ? (packageSource == 'paid' ? 'پلن حرفه‌ای' : 'پلن رایگان')
              : '',
          source: packageActive ? packageSource : '',
        );
    return IonAccess(
      active: packageActive,
      planName: credits.planName.isNotEmpty
          ? credits.planName
          : (packageActive
              ? (packageSource == 'paid' ? 'پلن حرفه‌ای' : 'پلن رایگان')
              : ''),
      source: packageActive ? packageSource : '',
      credits: credits,
    );
  }

  @override
  Future<IonOffer> offer({
    required String apiKey,
    required String languageCode,
    required int businessId,
  }) async {
    return IonOffer(
      plans: plans,
      balance: balance,
      currency: currency,
      gateways: gateways,
    );
  }

  @override
  Future<IonCheckout> checkout({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int planId,
    required String period,
    int? gatewayId,
  }) async {
    purchased.add(planId);
    if (checkoutDelay > Duration.zero) {
      await Future<void>.delayed(checkoutDelay);
    }
    if (checkoutResult.active) packageActive = true;
    return checkoutResult;
  }

  @override
  Future<IonCredits> credits({
    required String apiKey,
    required String languageCode,
    required int businessId,
  }) async {
    return creditsResult ??
        IonCredits(
          planName: packageSource == 'paid' ? 'پلن حرفه‌ای' : 'پلن رایگان',
          source: packageActive ? packageSource : '',
        );
  }

  @override
  Future<String> transcribe({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required List<int> pcm,
  }) async {
    return transcript;
  }

  @override
  Future<List<IonAttachment>> attachments({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
  }) async {
    return attachmentsResult;
  }

  @override
  Future<IonAttachment> uploadAttachment({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
    required String filename,
    required List<int> bytes,
    void Function(double progress)? onProgress,
  }) async {
    onProgress?.call(1);
    final uploaded = IonAttachment(
      id: attachmentsResult.length + 1,
      filename: filename,
      kind: filename.toLowerCase().endsWith('.png') ||
              filename.toLowerCase().endsWith('.jpg') ||
              filename.toLowerCase().endsWith('.jpeg')
          ? 'image'
          : 'text',
      previewBytes: bytes,
    );
    attachmentsResult = [...attachmentsResult, uploaded];
    return uploaded;
  }

  @override
  Future<List<int>> downloadAttachment({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
    required int attachmentId,
  }) async {
    return const [];
  }

  @override
  Future<void> deleteAttachment({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
    required int attachmentId,
  }) async {
    attachmentsResult =
        attachmentsResult.where((item) => item.id != attachmentId).toList();
  }

  @override
  Stream<IonChatEvent> send({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
    required String content,
    bool approveWrites = false,
    String executionMode = 'sovereign',
    bool webSearchEnabled = true,
    bool pageVisible = true,
  }) async* {
    lastExecutionMode = executionMode;
    lastApproveWrites = approveWrites;
    lastWebSearchEnabled = webSearchEnabled;
    lastPageVisible = pageVisible;
    final hold = holdSend;
    if (hold != null) await hold.future;
    sent.add(content);
    messagesResult = [
      ...messagesResult,
      IonMessage(role: 'user', content: content),
    ];
    var yielded = 0;
    for (final event in events) {
      if (failSendAfter >= 0 && yielded >= failSendAfter) {
        throw sendError ?? WorkspaceException('NETWORK', '');
      }
      _applyEventToMessages(event);
      yield event;
      yielded += 1;
    }
    if (failSendAfter >= 0 && yielded >= failSendAfter) {
      throw sendError ?? WorkspaceException('NETWORK', '');
    }
  }

  @override
  Stream<IonChatEvent> subscribeRun({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
    required String runId,
    int? lastEventId,
  }) async* {
    subscribeCount += 1;
    lastSubscribeRunId = runId;
    lastSubscribeEventId = lastEventId;
    final hold = holdSubscribe;
    if (hold != null) await hold.future;
    for (final event in subscribeEvents) {
      _applyEventToMessages(event);
      yield event;
    }
  }

  @override
  Stream<IonChatEvent> continueRun({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
    required String runId,
    int? lastEventId,
    bool approveWrites = false,
    String executionMode = 'sovereign',
    bool webSearchEnabled = true,
  }) async* {
    continueCount += 1;
    lastContinueRunId = runId;
    lastContinueEventId = lastEventId;
    lastExecutionMode = executionMode;
    lastApproveWrites = approveWrites;
    lastWebSearchEnabled = webSearchEnabled;
    for (final event in continueEvents) {
      _applyEventToMessages(event);
      yield event;
    }
  }

  void _applyEventToMessages(IonChatEvent event) {
    if (event.kind == IonChatEventKind.delta) {
      final last = messagesResult.isEmpty ? null : messagesResult.last;
      if (last != null && !last.fromUser) {
        messagesResult = [
          ...messagesResult.take(messagesResult.length - 1),
          last.copyWith(content: last.content + event.text),
        ];
      } else {
        messagesResult = [
          ...messagesResult,
          IonMessage(role: 'assistant', content: event.text, pending: true),
        ];
      }
      return;
    }
    if (event.kind == IonChatEventKind.done && messagesResult.isNotEmpty) {
      messagesResult = [
        for (final message in messagesResult) message.copyWith(pending: false),
      ];
    }
  }

  @override
  Future<IonActiveRun?> activeRun({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
  }) async {
    return activeRunResult;
  }

  Completer<void>? holdSend;
  Completer<void>? holdSubscribe;
  Object? sendError;
  int failSendAfter = -1;
  List<IonChatEvent> subscribeEvents = const [];
  List<IonChatEvent> continueEvents = const [];
  int subscribeCount = 0;
  int continueCount = 0;
  String? lastSubscribeRunId;
  int? lastSubscribeEventId;
  String? lastContinueRunId;
  int? lastContinueEventId;
  IonActiveRun? activeRunResult;
  bool steerDelivered = false;
  final steered = <String>[];
  int cancelCount = 0;

  @override
  Future<bool> steer({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
    required String content,
  }) async {
    steered.add(content);
    return steerDelivered;
  }

  IonTodoSnapshot todosResult = const IonTodoSnapshot();
  List<IonSkill> installedSkillsResult = const [];
  List<IonSkill> marketplaceSkillsResult = const [];
  IonMemory memoryResult = const IonMemory();
  final enabledSkills = <int, bool>{};
  final installedPackages = <int>[];

  @override
  Future<IonTodoSnapshot> sessionTodos({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
  }) async {
    return todosResult;
  }

  @override
  Future<List<IonSkill>> installedSkills({
    required String apiKey,
    required String languageCode,
    required int businessId,
  }) async {
    return installedSkillsResult;
  }

  @override
  Future<List<IonSkill>> marketplaceSkills({
    required String apiKey,
    required String languageCode,
    required int businessId,
  }) async {
    return marketplaceSkillsResult;
  }

  @override
  Future<void> setSkillEnabled({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int installId,
    required bool enabled,
  }) async {
    enabledSkills[installId] = enabled;
  }

  @override
  Future<void> installSkill({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int packageId,
  }) async {
    installedPackages.add(packageId);
  }

  @override
  Future<IonMemory> memory({
    required String apiKey,
    required String languageCode,
    required int businessId,
  }) async {
    return memoryResult;
  }

  @override
  Future<IonMemory> saveMemory({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required String instructions,
  }) async {
    memoryResult = IonMemory(instructions: instructions, items: memoryResult.items);
    return memoryResult;
  }

  @override
  Future<void> clearMemory({
    required String apiKey,
    required String languageCode,
    required int businessId,
  }) async {
    memoryResult = const IonMemory();
  }

  @override
  Future<void> deleteMemoryItem({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int itemId,
  }) async {
    memoryResult = IonMemory(
      instructions: memoryResult.instructions,
      items: memoryResult.items.where((item) => item.id != itemId).toList(),
    );
  }

  @override
  Future<void> cancelActiveRun({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
  }) async {
    cancelCount += 1;
  }

  @override
  Future<void> reportPresence({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
    required bool visible,
  }) async {
    presenceReports.add(visible);
  }

  @override
  Future<IonCompletionNotify> completionNotify({
    required String apiKey,
    required String languageCode,
  }) async {
    return notifySettings;
  }

  @override
  Future<IonCompletionNotify> updateCompletionNotify({
    required String apiKey,
    required String languageCode,
    bool? telegramEnabled,
    bool? baleEnabled,
    bool? emailEnabled,
  }) async {
    notifySettings = IonCompletionNotify(
      telegramEnabled: telegramEnabled ?? notifySettings.telegramEnabled,
      baleEnabled: baleEnabled ?? notifySettings.baleEnabled,
      emailEnabled: emailEnabled ?? notifySettings.emailEnabled,
      telegramLinked: notifySettings.telegramLinked,
      baleLinked: notifySettings.baleLinked,
      emailVerified: notifySettings.emailVerified,
      email: notifySettings.email,
    );
    return notifySettings;
  }
}
