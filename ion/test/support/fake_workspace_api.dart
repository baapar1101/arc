import 'package:ion/workspace/workspace_api.dart';

class FakeWorkspaceApi implements WorkspaceApi {
  FakeWorkspaceApi({
    this.businessesResult = const [],
    this.conversationsResult = const [],
    this.messagesResult = const [],
    this.suggestionsResult = const [],
    this.events = const [],
    this.packageActive = true,
    this.plans = const [],
    this.balance = 0,
    this.currency = '',
    this.gateways = const [],
    this.checkoutResult = const IonCheckout(active: true),
  });

  List<IonBusiness> businessesResult;
  List<IonConversation> conversationsResult;
  List<IonMessage> messagesResult;
  List<IonSuggestion> suggestionsResult;
  List<IonChatEvent> events;
  bool packageActive;
  List<IonPlan> plans;
  double balance;
  String currency;
  List<IonGateway> gateways;
  IonCheckout checkoutResult;
  String transcript = 'سلام از صدا';
  final sent = <String>[];
  String lastExecutionMode = '';
  bool lastApproveWrites = false;
  final purchased = <int>[];

  @override
  Future<List<IonBusiness>> businesses({
    required String apiKey,
    required String languageCode,
  }) async {
    return businessesResult;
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
  }) async {}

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
    return IonAccess(active: packageActive, planName: packageActive ? 'پلن رایگان' : '');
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
    if (checkoutResult.active) packageActive = true;
    return checkoutResult;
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
  Stream<IonChatEvent> send({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
    required String content,
    bool approveWrites = false,
    String executionMode = 'autonomous',
  }) async* {
    lastExecutionMode = executionMode;
    lastApproveWrites = approveWrites;
    sent.add(content);
    for (final event in events) {
      yield event;
    }
  }
}
