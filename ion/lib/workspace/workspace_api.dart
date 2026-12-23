import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:ion/auth/arc_config.dart';

class WorkspaceException implements Exception {
  WorkspaceException(this.code, this.message);

  final String code;
  final String message;
}

class IonBusiness {
  const IonBusiness({required this.id, required this.name});

  final int id;
  final String name;

  factory IonBusiness.fromJson(Map<String, dynamic> json) {
    return IonBusiness(
      id: (json['id'] as num?)?.toInt() ?? 0,
      name: json['name']?.toString().trim() ?? '',
    );
  }
}

/// عنوان گفت‌وگو متن ساده است. مدل گاهی **عنوان** برمی‌گرداند و نوار کناری
/// آن را خام نشان می‌دهد.
String plainChatTitle(String raw) {
  var text = raw.replaceAll('\n', ' ').trim();
  text = text.replaceAll(RegExp(r'''^["'«»“”]+|["'«»“”]+$'''), '');
  text = text.replaceAll(RegExp(r'^#+\s*'), '');
  text = text.replaceAll('**', '').replaceAll('__', '').replaceAll('`', '');
  text = text.replaceAllMapped(RegExp(r'\*([^*]+)\*'), (match) => match.group(1) ?? '');
  text = text.replaceAll('*', '');
  return text.replaceAll(RegExp(r'\s+'), ' ').trim();
}

class IonConversation {
  const IonConversation({
    required this.id,
    required this.title,
    required this.businessId,
    required this.updatedAt,
    this.live = false,
  });

  final int id;
  final String title;
  final int businessId;
  final DateTime? updatedAt;
  final bool live;

  IonConversation copyWith({String? title, DateTime? updatedAt, bool? live}) {
    return IonConversation(
      id: id,
      title: title ?? this.title,
      businessId: businessId,
      updatedAt: updatedAt ?? this.updatedAt,
      live: live ?? this.live,
    );
  }

  factory IonConversation.fromJson(Map<String, dynamic> json) {
    return IonConversation(
      id: (json['id'] as num?)?.toInt() ?? 0,
      title: plainChatTitle(json['title']?.toString() ?? ''),
      businessId: (json['business_id'] as num?)?.toInt() ?? 0,
      updatedAt: DateTime.tryParse(json['updated_at']?.toString() ?? '')?.toLocal(),
      live: json['live'] == true,
    );
  }
}

class IonAttachment {
  const IonAttachment({
    required this.id,
    required this.filename,
    required this.kind,
    this.mimeType = '',
    this.sizeBytes = 0,
    this.previewBytes,
    this.source = 'user',
    this.messageId,
  });

  final int id;
  final String filename;
  final String kind;
  final String mimeType;
  final int sizeBytes;
  final List<int>? previewBytes;
  final String source;
  final int? messageId;

  bool get isImage => kind == 'image';
  bool get isGenerated => source == 'assistant';

  IonAttachment copyWith({List<int>? previewBytes}) {
    return IonAttachment(
      id: id,
      filename: filename,
      kind: kind,
      mimeType: mimeType,
      sizeBytes: sizeBytes,
      previewBytes: previewBytes ?? this.previewBytes,
      source: source,
      messageId: messageId,
    );
  }

  factory IonAttachment.fromJson(Map<String, dynamic> json) {
    return IonAttachment(
      id: (json['id'] as num?)?.toInt() ?? 0,
      filename: json['filename']?.toString() ?? '',
      kind: json['kind']?.toString() ?? 'text',
      mimeType: json['mime_type']?.toString() ?? '',
      sizeBytes: (json['size_bytes'] as num?)?.toInt() ?? 0,
      source: json['source']?.toString() ?? 'user',
      messageId: (json['message_id'] as num?)?.toInt(),
    );
  }
}

class IonSubagentCard {
  const IonSubagentCard({
    required this.id,
    required this.goal,
    required this.state,
  });

  final String id;
  final String goal;
  final String state;

  bool get isActive => state == 'active';
  bool get isError => state == 'error';

  IonSubagentCard copyWith({String? goal, String? state}) {
    return IonSubagentCard(
      id: id,
      goal: goal ?? this.goal,
      state: state ?? this.state,
    );
  }

  factory IonSubagentCard.fromTrace(Map<String, dynamic> json) {
    final params = json['title_params'];
    final fromParams = params is Map ? params['goal']?.toString().trim() ?? '' : '';
    final body = json['body_markdown']?.toString().trim() ?? '';
    final id = (json['subagent_id'] ?? json['explore_target'] ?? json['step_id'] ?? '')
        .toString()
        .trim();
    return IonSubagentCard(
      id: id,
      goal: fromParams.isNotEmpty ? fromParams : body,
      state: json['state']?.toString() ?? 'done',
    );
  }
}

List<IonSubagentCard> subagentsFromFunctionResults(Object? raw) {
  Object? results = raw;
  if (results is String && results.trim().isNotEmpty) {
    try {
      results = jsonDecode(results);
    } catch (_) {
      return const [];
    }
  }
  if (results is! Map) return const [];
  final trace = results['_agent_trace'] ?? results['agent_trace'];
  if (trace is! List) return const [];
  final cards = <IonSubagentCard>[];
  final seen = <String>{};
  for (final item in trace) {
    if (item is! Map) continue;
    final map = Map<String, dynamic>.from(item);
    if (map['kind']?.toString() != 'subagent') continue;
    final card = IonSubagentCard.fromTrace(map);
    if (card.id.isEmpty || !seen.add(card.id)) continue;
    cards.add(card);
  }
  return cards;
}

List<IonSubagentCard> upsertSubagentCard(
  List<IonSubagentCard> current,
  IonSubagentCard next,
) {
  final cards = [...current];
  final index = cards.indexWhere((card) => card.id == next.id);
  if (index < 0) {
    cards.add(next);
  } else {
    cards[index] = next;
  }
  return cards;
}

class IonMessage {
  const IonMessage({
    required this.role,
    required this.content,
    this.id,
    this.pending = false,
    this.queued = false,
    this.subagents = const [],
  });

  final int? id;
  final String role;
  final String content;
  final bool pending;
  final bool queued;
  final List<IonSubagentCard> subagents;

  bool get fromUser => role == 'user';

  IonMessage copyWith({
    String? content,
    bool? pending,
    bool? queued,
    int? id,
    List<IonSubagentCard>? subagents,
  }) {
    return IonMessage(
      id: id ?? this.id,
      role: role,
      content: content ?? this.content,
      pending: pending ?? this.pending,
      queued: queued ?? this.queued,
      subagents: subagents ?? this.subagents,
    );
  }

  factory IonMessage.fromJson(Map<String, dynamic> json) {
    return IonMessage(
      id: (json['id'] as num?)?.toInt(),
      role: json['role']?.toString() ?? '',
      content: json['content']?.toString() ?? '',
      subagents: subagentsFromFunctionResults(json['function_results']),
    );
  }
}

class IonCreditWindow {
  const IonCreditWindow({
    required this.used,
    this.limit,
    this.remaining,
    this.percent = 0,
    this.resetAt = '',
    this.capped = false,
  });

  final double used;
  final int? limit;
  final double? remaining;
  final double percent;
  final String resetAt;
  final bool capped;

  factory IonCreditWindow.fromJson(Map<String, dynamic> json) {
    return IonCreditWindow(
      used: _amount(json['used']),
      limit: (json['limit'] as num?)?.toInt(),
      remaining: json['remaining'] == null ? null : _amount(json['remaining']),
      percent: _amount(json['percent']),
      resetAt: json['reset_at']?.toString() ?? '',
      capped: json['capped'] == true,
    );
  }
}

class IonCredits {
  const IonCredits({
    this.daily,
    this.weekly,
    this.monthly,
    this.blockedWindow,
    this.planName = '',
    this.source = '',
  });

  final IonCreditWindow? daily;
  final IonCreditWindow? weekly;
  final IonCreditWindow? monthly;
  final String? blockedWindow;
  final String planName;
  final String source;

  factory IonCredits.fromJson(Map<String, dynamic> json) {
    final credits = json['credits'] is Map
        ? Map<String, dynamic>.from(json['credits'] as Map)
        : json;
    final windows = credits['windows'] is Map
        ? Map<String, dynamic>.from(credits['windows'] as Map)
        : const <String, dynamic>{};
    IonCreditWindow? window(String name) {
      final raw = windows[name];
      if (raw is! Map) return null;
      return IonCreditWindow.fromJson(Map<String, dynamic>.from(raw));
    }

    final plan = json['plan'];
    return IonCredits(
      daily: window('daily'),
      weekly: window('weekly'),
      monthly: window('monthly'),
      blockedWindow: credits['blocked_window']?.toString(),
      planName: plan is Map ? plan['name']?.toString() ?? '' : '',
      source: json['source']?.toString() ?? '',
    );
  }
}

class IonAccess {
  const IonAccess({
    required this.active,
    this.planName = '',
    this.credits,
    this.source = '',
  });

  final bool active;
  final String planName;
  final IonCredits? credits;
  final String source;
}

class IonPlan {
  const IonPlan({
    required this.id,
    required this.name,
    required this.description,
    required this.monthlyPrice,
    required this.yearlyPrice,
  });

  final int id;
  final String name;
  final String description;
  final double monthlyPrice;
  final double yearlyPrice;

  factory IonPlan.fromJson(Map<String, dynamic> json) {
    final pricing = json['pricing_config'];
    final subscription = pricing is Map ? pricing['subscription'] : null;
    final prices = subscription is Map ? subscription : const {};
    return IonPlan(
      id: (json['id'] as num?)?.toInt() ?? 0,
      name: json['name']?.toString().trim() ?? '',
      description: json['description']?.toString().trim() ?? '',
      monthlyPrice: json['price'] != null
          ? _amount(json['price'])
          : _amount(prices['monthly_price']),
      yearlyPrice: _amount(prices['yearly_price']),
    );
  }
}

class IonCompletionNotify {
  const IonCompletionNotify({
    this.telegramEnabled = true,
    this.baleEnabled = true,
    this.emailEnabled = false,
    this.telegramLinked = false,
    this.baleLinked = false,
    this.emailVerified = false,
    this.email = '',
  });

  final bool telegramEnabled;
  final bool baleEnabled;
  final bool emailEnabled;
  final bool telegramLinked;
  final bool baleLinked;
  final bool emailVerified;
  final String email;

  factory IonCompletionNotify.fromJson(Map<String, dynamic> json) {
    return IonCompletionNotify(
      telegramEnabled: json['telegram_enabled'] != false,
      baleEnabled: json['bale_enabled'] != false,
      emailEnabled: json['email_enabled'] == true,
      telegramLinked: json['telegram_linked'] == true,
      baleLinked: json['bale_linked'] == true,
      emailVerified: json['email_verified'] == true,
      email: json['email']?.toString().trim() ?? '',
    );
  }
}

class IonGateway {
  const IonGateway({required this.id, required this.name});

  final int id;
  final String name;

  factory IonGateway.fromJson(Map<String, dynamic> json) {
    final name = json['display_name']?.toString().trim() ?? '';
    return IonGateway(
      id: (json['id'] as num?)?.toInt() ?? 0,
      name: name.isEmpty ? (json['provider']?.toString() ?? '') : name,
    );
  }
}

class IonOffer {
  const IonOffer({
    required this.plans,
    required this.balance,
    required this.currency,
    required this.gateways,
  });

  final List<IonPlan> plans;
  final double balance;
  final String currency;
  final List<IonGateway> gateways;
}

class IonCheckout {
  const IonCheckout({
    required this.active,
    this.paymentUrl = '',
    this.amount = 0,
    this.shortfall = 0,
    this.currency = '',
  });

  final bool active;
  final String paymentUrl;
  final double amount;
  final double shortfall;
  final String currency;

  factory IonCheckout.fromJson(Map<String, dynamic> json) {
    return IonCheckout(
      active: json['status']?.toString() == 'active',
      paymentUrl: json['payment_url']?.toString() ?? '',
      amount: _amount(json['amount']),
      shortfall: _amount(json['shortfall']),
      currency: json['currency']?.toString() ?? '',
    );
  }
}

double _amount(Object? value) {
  if (value is num) return value.toDouble();
  return double.tryParse(value?.toString() ?? '') ?? 0;
}

class IonSuggestion {
  const IonSuggestion({
    required this.label,
    required this.prompt,
    this.icon = '',
  });

  final String label;
  final String prompt;
  final String icon;

  factory IonSuggestion.fromJson(Map<String, dynamic> json) {
    return IonSuggestion(
      label: json['label']?.toString().trim() ?? '',
      prompt: json['prompt']?.toString().trim() ?? '',
      icon: json['icon']?.toString() ?? '',
    );
  }
}

class IonTodoItem {
  const IonTodoItem({
    required this.id,
    required this.title,
    required this.status,
  });

  final String id;
  final String title;
  final String status;

  bool get done => status == 'done' || status == 'skipped';

  factory IonTodoItem.fromJson(Map<String, dynamic> json) {
    return IonTodoItem(
      id: json['id']?.toString() ?? '',
      title: json['title']?.toString().trim() ?? '',
      status: json['status']?.toString().trim() ?? 'pending',
    );
  }
}

class IonTodoSnapshot {
  const IonTodoSnapshot({
    this.items = const [],
    this.planTitle = '',
    this.completed = 0,
    this.total = 0,
  });

  final List<IonTodoItem> items;
  final String planTitle;
  final int completed;
  final int total;

  bool get isEmpty => items.isEmpty;

  factory IonTodoSnapshot.fromJson(Map<String, dynamic> json) {
    final summary = json['summary'] is Map
        ? Map<String, dynamic>.from(json['summary'] as Map)
        : const <String, dynamic>{};
    final items = [
      for (final item in (json['items'] as List? ?? const []))
        if (item is Map) IonTodoItem.fromJson(Map<String, dynamic>.from(item)),
    ].where((item) => item.title.isNotEmpty).toList();
    return IonTodoSnapshot(
      items: items,
      planTitle: json['plan_title']?.toString().trim() ?? '',
      completed: (summary['completed'] as num?)?.toInt() ?? 0,
      total: (summary['total'] as num?)?.toInt() ?? items.length,
    );
  }
}

class IonQuestionOption {
  const IonQuestionOption({required this.id, required this.label});

  final String id;
  final String label;

  factory IonQuestionOption.fromJson(Map<String, dynamic> json) {
    return IonQuestionOption(
      id: json['id']?.toString() ?? '',
      label: json['label']?.toString().trim() ?? '',
    );
  }
}

class IonQuestionItem {
  const IonQuestionItem({
    required this.id,
    required this.prompt,
    this.options = const [],
    this.allowMultiple = false,
  });

  final String id;
  final String prompt;
  final List<IonQuestionOption> options;
  final bool allowMultiple;

  factory IonQuestionItem.fromJson(Map<String, dynamic> json) {
    return IonQuestionItem(
      id: json['id']?.toString() ?? '',
      prompt: json['prompt']?.toString().trim() ?? '',
      allowMultiple: json['allow_multiple'] == true,
      options: [
        for (final item in (json['options'] as List? ?? const []))
          if (item is Map)
            IonQuestionOption.fromJson(Map<String, dynamic>.from(item)),
      ].where((item) => item.label.isNotEmpty).toList(),
    );
  }
}

class IonQuestion {
  const IonQuestion({this.title = '', this.questions = const []});

  final String title;
  final List<IonQuestionItem> questions;

  bool get isEmpty => questions.isEmpty && title.trim().isEmpty;

  factory IonQuestion.fromJson(Map<String, dynamic> json) {
    final questions = [
      for (final item in (json['questions'] as List? ?? const []))
        if (item is Map) IonQuestionItem.fromJson(Map<String, dynamic>.from(item)),
    ].where((item) => item.prompt.isNotEmpty).toList();
    return IonQuestion(
      title: json['title']?.toString().trim() ?? '',
      questions: questions,
    );
  }
}

class IonSkill {
  const IonSkill({
    required this.installId,
    required this.packageId,
    required this.title,
    required this.description,
    required this.enabled,
  });

  final int installId;
  final int packageId;
  final String title;
  final String description;
  final bool enabled;

  factory IonSkill.fromInstalled(Map<String, dynamic> json) {
    final package = json['package'] is Map
        ? Map<String, dynamic>.from(json['package'] as Map)
        : const <String, dynamic>{};
    return IonSkill(
      installId: (json['id'] as num?)?.toInt() ?? 0,
      packageId: (json['package_id'] as num?)?.toInt() ??
          (package['id'] as num?)?.toInt() ??
          0,
      title: (json['custom_title'] ?? package['title'] ?? package['skill_slug'] ?? '')
          .toString()
          .trim(),
      description: (package['description'] ?? package['short_description'] ?? '')
          .toString()
          .trim(),
      enabled: json['is_enabled'] != false,
    );
  }

  factory IonSkill.fromMarketplace(Map<String, dynamic> json) {
    return IonSkill(
      installId: 0,
      packageId: (json['id'] as num?)?.toInt() ?? 0,
      title: (json['title'] ?? json['skill_slug'] ?? '').toString().trim(),
      description: (json['description'] ?? json['short_description'] ?? '')
          .toString()
          .trim(),
      enabled: false,
    );
  }
}

class IonMemoryItem {
  const IonMemoryItem({required this.id, required this.content});

  final int id;
  final String content;

  factory IonMemoryItem.fromJson(Map<String, dynamic> json) {
    return IonMemoryItem(
      id: (json['id'] as num?)?.toInt() ?? 0,
      content: json['content']?.toString().trim() ?? '',
    );
  }
}

class IonMemory {
  const IonMemory({this.instructions = '', this.items = const []});

  final String instructions;
  final List<IonMemoryItem> items;

  factory IonMemory.fromJson(Map<String, dynamic> json) {
    return IonMemory(
      instructions: (json['instructions'] ?? json['content'] ?? '').toString(),
      items: [
        for (final item in (json['items'] as List? ?? const []))
          if (item is Map) IonMemoryItem.fromJson(Map<String, dynamic>.from(item)),
      ].where((item) => item.id > 0 && item.content.isNotEmpty).toList(),
    );
  }
}

enum IonChatEventKind {
  delta,
  status,
  approval,
  error,
  done,
  steer,
  subagent,
  todos,
  question,
  heartbeat,
  run,
}

class IonChatEvent {
  const IonChatEvent._(
    this.kind, {
    this.text = '',
    this.code = '',
    this.needsApproval = false,
    this.subagentId = '',
    this.subagentGoal = '',
    this.subagentState = '',
    this.todos,
    this.question,
    this.activatedSkills = const [],
    this.eventId,
    this.runId = '',
    this.canContinue = false,
  });

  const IonChatEvent.delta(String text) : this._(IonChatEventKind.delta, text: text);

  const IonChatEvent.status(String text) : this._(IonChatEventKind.status, text: text);

  const IonChatEvent.approval() : this._(IonChatEventKind.approval, needsApproval: true);

  const IonChatEvent.error(String text, {String code = ''})
    : this._(IonChatEventKind.error, text: text, code: code);

  const IonChatEvent.done({
    bool needsApproval = false,
    String text = '',
    IonQuestion? question,
    List<String> activatedSkills = const [],
  }) : this._(
         IonChatEventKind.done,
         needsApproval: needsApproval,
         text: text,
         question: question,
         activatedSkills: activatedSkills,
       );

  const IonChatEvent.todos(IonTodoSnapshot snapshot)
    : this._(IonChatEventKind.todos, todos: snapshot);

  const IonChatEvent.question(IonQuestion question)
    : this._(IonChatEventKind.question, question: question);

  const IonChatEvent.steer(String text) : this._(IonChatEventKind.steer, text: text);

  const IonChatEvent.heartbeat() : this._(IonChatEventKind.heartbeat);

  const IonChatEvent.run(String runId) : this._(IonChatEventKind.run, runId: runId);

  const IonChatEvent.subagent({
    required String id,
    required String goal,
    required String state,
  }) : this._(
         IonChatEventKind.subagent,
         subagentId: id,
         subagentGoal: goal,
         subagentState: state,
       );

  final IonChatEventKind kind;
  final String text;
  final String code;
  final bool needsApproval;
  final String subagentId;
  final String subagentGoal;
  final String subagentState;
  final IonTodoSnapshot? todos;
  final IonQuestion? question;
  final List<String> activatedSkills;
  final int? eventId;
  final String runId;
  final bool canContinue;

  IonChatEvent withMeta({
    int? eventId,
    String runId = '',
    bool canContinue = false,
  }) {
    return IonChatEvent._(
      kind,
      text: text,
      code: code,
      needsApproval: needsApproval,
      subagentId: subagentId,
      subagentGoal: subagentGoal,
      subagentState: subagentState,
      todos: todos,
      question: question,
      activatedSkills: activatedSkills,
      eventId: eventId ?? this.eventId,
      runId: runId.isNotEmpty ? runId : this.runId,
      canContinue: canContinue || this.canContinue,
    );
  }
}

class IonActiveRun {
  const IonActiveRun({
    required this.runId,
    this.status = '',
    this.live = false,
    this.canContinue = false,
    this.lastEventId = 0,
  });

  final String runId;
  final String status;
  final bool live;
  final bool canContinue;
  final int lastEventId;

  factory IonActiveRun.fromJson(Map<String, dynamic> json) {
    return IonActiveRun(
      runId: json['run_id']?.toString().trim() ?? '',
      status: json['status']?.toString().trim() ?? '',
      live: json['live'] == true,
      canContinue: json['can_continue'] == true,
      lastEventId: (json['last_event_id'] as num?)?.toInt() ?? 0,
    );
  }
}

/// بافر SSE. خطوطی که با `:` شروع می‌شوند پد پروکسی‌اند و دور ریخته می‌شوند.
class SseBuffer {
  String _pending = '';

  List<IonChatEvent> add(String chunk) {
    _pending += chunk.replaceAll('\r\n', '\n');
    final events = <IonChatEvent>[];
    while (true) {
      final split = _pending.indexOf('\n\n');
      if (split < 0) break;
      final block = _pending.substring(0, split);
      _pending = _pending.substring(split + 2);
      final event = eventFromSseBlock(block);
      if (event != null) events.add(event);
    }
    return events;
  }
}

IonChatEvent? eventFromSseBlock(String block) {
  final data = StringBuffer();
  int? eventId;
  for (final line in block.split('\n')) {
    if (line.startsWith('id:')) {
      eventId = int.tryParse(line.substring(3).trim()) ?? eventId;
    } else if (line.startsWith('data:')) {
      if (data.isNotEmpty) data.write('\n');
      data.write(line.substring(5).trimLeft());
    }
  }
  if (data.isEmpty) return null;
  final Object? decoded;
  try {
    decoded = jsonDecode(data.toString());
  } catch (_) {
    return null;
  }
  if (decoded is! Map) return null;
  return eventFromSseData(Map<String, dynamic>.from(decoded), eventId: eventId);
}

IonChatEvent? eventFromSseData(Map<String, dynamic> data, {int? eventId}) {
  final type = data['type']?.toString();
  final runId = data['run_id']?.toString().trim() ?? '';
  final sseId = (data['sse_id'] as num?)?.toInt() ?? eventId;
  final canContinue = data['can_continue'] == true;
  IonChatEvent? event;
  if (type == 'heartbeat') {
    event = const IonChatEvent.heartbeat();
  } else if (type == 'agent_run' || type == 'run_resumed') {
    event = IonChatEvent.run(runId);
  } else if (type == 'user_steer') {
    event = IonChatEvent.steer(data['content']?.toString() ?? '');
  } else if (type == 'error') {
    final coded = data['error_code']?.toString().trim() ?? '';
    final message = data['message']?.toString().trim() ?? '';
    final errorField = data['error']?.toString().trim() ?? '';
    final code = coded.isNotEmpty
        ? coded
        : (_looksLikeCode(errorField) ? errorField : 'CHAT_ERROR');
    final text = message.isNotEmpty
        ? message
        : (errorField.isNotEmpty && errorField != code ? errorField : '');
    event = IonChatEvent.error(text, code: code);
  } else if (type == 'tool_end' && data['approval_required'] == true) {
    event = const IonChatEvent.approval();
  } else if (type == 'tool_start') {
    event = IonChatEvent.status(data['label']?.toString() ?? '');
  } else if (type == 'status') {
    event = IonChatEvent.status(data['phase']?.toString() ?? '');
  } else if (type == 'trace_step' && data['kind']?.toString() == 'subagent') {
    final card = IonSubagentCard.fromTrace(data);
    if (card.id.isNotEmpty) {
      event = IonChatEvent.subagent(id: card.id, goal: card.goal, state: card.state);
    }
  } else if (type == 'session_todo_snapshot') {
    event = IonChatEvent.todos(IonTodoSnapshot.fromJson(data));
  } else if (type == 'ask_user') {
    final raw = data['question'];
    if (raw is Map) {
      final question = IonQuestion.fromJson(Map<String, dynamic>.from(raw));
      if (!question.isEmpty) event = IonChatEvent.question(question);
    }
  } else if (data['done'] == true) {
    IonQuestion? question;
    final rawQuestion = data['question'];
    if (data['awaiting_question'] == true && rawQuestion is Map) {
      question = IonQuestion.fromJson(Map<String, dynamic>.from(rawQuestion));
    }
    final skills = <String>[
      for (final item in (data['activated_skills'] as List? ?? const []))
        if (item is Map && (item['slug']?.toString().trim().isNotEmpty ?? false))
          item['slug'].toString().trim()
        else if (item is String && item.trim().isNotEmpty)
          item.trim(),
    ];
    event = IonChatEvent.done(
      needsApproval: data['awaiting_approval'] == true,
      text: data['stop_message_fa']?.toString().trim() ?? '',
      question: question,
      activatedSkills: skills,
    );
  } else {
    final content = data['content']?.toString() ?? '';
    if (content.isNotEmpty) event = IonChatEvent.delta(content);
  }
  if (event == null) return null;
  return event.withMeta(eventId: sseId, runId: runId, canContinue: canContinue);
}

bool _looksLikeCode(String value) {
  if (value.isEmpty || value.contains(' ')) return false;
  return RegExp(r'^[A-Z0-9_]+$').hasMatch(value);
}

abstract class WorkspaceApi {
  Future<List<IonBusiness>> businesses({
    required String apiKey,
    required String languageCode,
  });

  Future<IonBusiness> createBusiness({
    required String apiKey,
    required String languageCode,
    required String name,
    required String businessType,
    required String businessField,
  });

  Future<IonBusiness> createBusinessFromDescription({
    required String apiKey,
    required String languageCode,
    required String description,
  });

  Future<List<IonConversation>> conversations({
    required String apiKey,
    required String languageCode,
    required int businessId,
    String search = '',
  });

  Future<IonConversation> createConversation({
    required String apiKey,
    required String languageCode,
    required int businessId,
  });

  Future<void> deleteConversation({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
  });

  Future<List<IonMessage>> messages({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
  });

  Future<List<IonSuggestion>> suggestions({
    required String apiKey,
    required String languageCode,
    required int businessId,
  });

  Future<IonAccess> access({
    required String apiKey,
    required String languageCode,
    required int businessId,
  });

  Future<IonOffer> offer({
    required String apiKey,
    required String languageCode,
    required int businessId,
  });

  Future<IonCheckout> checkout({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int planId,
    required String period,
    int? gatewayId,
  });

  Future<IonCredits> credits({
    required String apiKey,
    required String languageCode,
    required int businessId,
  });

  Future<String> transcribe({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required List<int> pcm,
  });

  Future<List<IonAttachment>> attachments({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
  });

  Future<IonAttachment> uploadAttachment({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
    required String filename,
    required List<int> bytes,
    void Function(double progress)? onProgress,
  });

  Future<List<int>> downloadAttachment({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
    required int attachmentId,
  });

  Future<void> deleteAttachment({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
    required int attachmentId,
  });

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
  });

  Stream<IonChatEvent> subscribeRun({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
    required String runId,
    int? lastEventId,
  });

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
  });

  Future<IonActiveRun?> activeRun({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
  });

  Future<void> reportPresence({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
    required bool visible,
  });

  Future<IonCompletionNotify> completionNotify({
    required String apiKey,
    required String languageCode,
  });

  Future<IonCompletionNotify> updateCompletionNotify({
    required String apiKey,
    required String languageCode,
    bool? telegramEnabled,
    bool? baleEnabled,
    bool? emailEnabled,
  });

  Future<bool> steer({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
    required String content,
  });

  Future<void> cancelActiveRun({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
  });

  Future<IonTodoSnapshot> sessionTodos({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
  });

  Future<List<IonSkill>> installedSkills({
    required String apiKey,
    required String languageCode,
    required int businessId,
  });

  Future<List<IonSkill>> marketplaceSkills({
    required String apiKey,
    required String languageCode,
    required int businessId,
  });

  Future<void> setSkillEnabled({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int installId,
    required bool enabled,
  });

  Future<void> installSkill({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int packageId,
  });

  Future<IonMemory> memory({
    required String apiKey,
    required String languageCode,
    required int businessId,
  });

  Future<IonMemory> saveMemory({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required String instructions,
  });

  Future<void> clearMemory({
    required String apiKey,
    required String languageCode,
    required int businessId,
  });

  Future<void> deleteMemoryItem({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int itemId,
  });
}

class ArcWorkspaceApi implements WorkspaceApi {
  ArcWorkspaceApi({
    http.Client? client,
    this.baseUrl = arcApiBaseUrl,
  }) : _client = client ?? http.Client();

  final http.Client _client;
  final String baseUrl;

  @override
  Future<List<IonBusiness>> businesses({
    required String apiKey,
    required String languageCode,
  }) async {
    final data = await _send(
      method: 'POST',
      path: '/api/v1/businesses/list',
      apiKey: apiKey,
      languageCode: languageCode,
      query: {
        'take': '100',
        'skip': '0',
        'sort_by': 'created_at',
        'sort_desc': 'true',
      },
    );
    return _maps(data, 'items')
        .map(IonBusiness.fromJson)
        .where((business) => business.id > 0 && business.name.isNotEmpty)
        .toList();
  }

  @override
  Future<IonBusiness> createBusiness({
    required String apiKey,
    required String languageCode,
    required String name,
    required String businessType,
    required String businessField,
  }) async {
    final currencies = await _send(
      method: 'GET',
      path: '/api/v1/currencies',
      apiKey: apiKey,
      languageCode: languageCode,
    );
    final currencyId = _preferredCurrencyId(currencies);
    if (currencyId == null) {
      throw WorkspaceException('CURRENCY_NOT_FOUND', '');
    }
    final data = await _send(
      method: 'POST',
      path: '/api/v1/businesses',
      apiKey: apiKey,
      languageCode: languageCode,
      body: {
        'name': name.trim(),
        'business_type': businessType,
        'business_field': businessField,
        'default_currency_id': currencyId,
        'fiscal_years': [_defaultFiscalYear()],
      },
    );
    if (data is! Map) throw WorkspaceException('HTTP_ERROR', '');
    final created = IonBusiness.fromJson(Map<String, dynamic>.from(data));
    if (created.id <= 0 || created.name.isEmpty) {
      throw WorkspaceException('HTTP_ERROR', '');
    }
    return created;
  }

  @override
  Future<IonBusiness> createBusinessFromDescription({
    required String apiKey,
    required String languageCode,
    required String description,
  }) async {
    final data = await _send(
      method: 'POST',
      path: '/api/v1/businesses/from-description',
      apiKey: apiKey,
      languageCode: languageCode,
      body: {'description': description.trim()},
    );
    if (data is! Map) throw WorkspaceException('HTTP_ERROR', '');
    final created = IonBusiness.fromJson(Map<String, dynamic>.from(data));
    if (created.id <= 0 || created.name.isEmpty) {
      throw WorkspaceException('HTTP_ERROR', '');
    }
    return created;
  }

  @override
  Future<List<IonConversation>> conversations({
    required String apiKey,
    required String languageCode,
    required int businessId,
    String search = '',
  }) async {
    final data = await _send(
      method: 'GET',
      path: '/api/v1/ai/chat/sessions',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
      query: {
        'business_id': '$businessId',
        'limit': '100',
        'skip': '0',
        if (search.trim().isNotEmpty) 'search': search.trim(),
      },
    );
    return _maps(data)
        .map(IonConversation.fromJson)
        .where((conversation) => conversation.id > 0)
        .toList();
  }

  @override
  Future<IonConversation> createConversation({
    required String apiKey,
    required String languageCode,
    required int businessId,
  }) async {
    final data = await _send(
      method: 'POST',
      path: '/api/v1/ai/chat/sessions',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
      body: {'business_id': businessId},
    );
    if (data is! Map) {
      throw WorkspaceException('HTTP_ERROR', '');
    }
    final conversation = IonConversation.fromJson(Map<String, dynamic>.from(data));
    if (conversation.id <= 0) {
      throw WorkspaceException('HTTP_ERROR', '');
    }
    return conversation;
  }

  @override
  Future<void> deleteConversation({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
  }) {
    return _send(
      method: 'DELETE',
      path: '/api/v1/ai/chat/sessions/$conversationId',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
    ).then((_) {});
  }

  @override
  Future<List<IonMessage>> messages({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
  }) async {
    final data = await _send(
      method: 'GET',
      path: '/api/v1/ai/chat/sessions/$conversationId/messages',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
      query: {'limit': '100', 'skip': '0'},
    );
    return _maps(data)
        .map(IonMessage.fromJson)
        .where(
          (message) =>
              (message.role == 'user' || message.role == 'assistant') &&
              (message.content.trim().isNotEmpty || message.subagents.isNotEmpty),
        )
        .toList();
  }

  @override
  Future<List<IonSuggestion>> suggestions({
    required String apiKey,
    required String languageCode,
    required int businessId,
  }) async {
    final data = await _send(
      method: 'GET',
      path: '/api/v1/ai/chat/suggestions',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
      query: {'business_id': '$businessId'},
    );
    return _maps(data)
        .map(IonSuggestion.fromJson)
        .where((item) => item.label.isNotEmpty && item.prompt.isNotEmpty)
        .take(3)
        .toList();
  }

  @override
  Future<IonAccess> access({
    required String apiKey,
    required String languageCode,
    required int businessId,
  }) async {
    final data = await _send(
      method: 'GET',
      path: '/api/v1/ai/subscription/current',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
      query: {'business_id': '$businessId'},
    );
    if (data is! Map) return const IonAccess(active: false);
    final plan = data['plan'];
    final name = plan is Map ? plan['name']?.toString().trim() ?? '' : '';
    final credits = data['credits'] is Map
        ? IonCredits.fromJson(Map<String, dynamic>.from(data))
        : null;
    return IonAccess(
      active: data['is_active'] != false,
      planName: name,
      credits: credits,
      source: data['source']?.toString() ?? '',
    );
  }

  @override
  Future<IonOffer> offer({
    required String apiKey,
    required String languageCode,
    required int businessId,
  }) async {
    final plansData = await _send(
      method: 'GET',
      path: '/api/v1/ai/subscription/plans',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
      query: {'business_id': '$businessId'},
    );
    final gateways = await _send(
      method: 'GET',
      path: '/api/v1/ai/subscription/gateways',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
    );
    return IonOffer(
      plans: _maps(plansData, 'plans')
          .map(IonPlan.fromJson)
          .where((plan) => plan.id > 0 && plan.name.isNotEmpty)
          .toList(),
      balance: 0,
      currency: '',
      gateways: _maps(gateways, 'items')
          .map(IonGateway.fromJson)
          .where((gateway) => gateway.id > 0 && gateway.name.isNotEmpty)
          .toList(),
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
    final data = await _send(
      method: 'POST',
      path: '/api/v1/ai/subscription/checkout',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
      body: {
        'plan_id': planId,
        'business_id': businessId,
        'period': period,
        'gateway_id': gatewayId,
      },
    );
    if (data is! Map) {
      throw WorkspaceException('HTTP_ERROR', '');
    }
    return IonCheckout.fromJson(Map<String, dynamic>.from(data));
  }

  @override
  Future<IonCredits> credits({
    required String apiKey,
    required String languageCode,
    required int businessId,
  }) async {
    final data = await _send(
      method: 'GET',
      path: '/api/v1/ai/subscription/credits',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
      query: {'business_id': '$businessId'},
    );
    if (data is! Map) return const IonCredits();
    return IonCredits.fromJson(Map<String, dynamic>.from(data));
  }

  @override
  Future<String> transcribe({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required List<int> pcm,
  }) async {
    final request = http.MultipartRequest(
      'POST',
      _uri('/api/v1/ai/voice/stt', {
        'business_id': '$businessId',
      }),
    );
    request.headers.addAll(
      _headers(apiKey: apiKey, languageCode: languageCode, businessId: businessId)
        ..remove('Content-Type'),
    );
    request.fields['sample_rate'] = '16000';
    request.files.add(
      http.MultipartFile.fromBytes('file', pcm, filename: 'speech.pcm'),
    );
    final http.StreamedResponse streamed;
    try {
      streamed = await _client.send(request).timeout(const Duration(seconds: 40));
    } catch (_) {
      throw WorkspaceException('NETWORK', '');
    }
    final response = await http.Response.fromStream(streamed);
    Object? decoded;
    try {
      decoded = response.body.isEmpty ? const {} : jsonDecode(response.body);
    } catch (_) {
      throw WorkspaceException('HTTP_ERROR', '');
    }
    if (decoded is! Map) throw WorkspaceException('HTTP_ERROR', '');
    final payload = Map<String, dynamic>.from(decoded);
    if (response.statusCode >= 400 || payload['success'] == false) {
      throw _errorFromPayload(response.statusCode, payload);
    }
    final data = payload['data'];
    if (data is! Map) return '';
    return data['text']?.toString().trim() ?? '';
  }

  @override
  Future<List<IonAttachment>> attachments({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
  }) async {
    final data = await _send(
      method: 'GET',
      path: '/api/v1/ai/chat/sessions/$conversationId/attachments',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
    );
    return _maps(data)
        .map(IonAttachment.fromJson)
        .where((item) => item.id > 0)
        .toList();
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
    final request = http.MultipartRequest(
      'POST',
      _uri('/api/v1/ai/chat/sessions/$conversationId/attachments', null),
    );
    request.headers.addAll(
      _headers(apiKey: apiKey, languageCode: languageCode, businessId: businessId)
        ..remove('Content-Type'),
    );
    request.files.add(
      http.MultipartFile.fromBytes('file', bytes, filename: filename),
    );
    final streamed = await _sendWithProgress(request, onProgress);
    final response = await http.Response.fromStream(streamed);
    Object? decoded;
    try {
      decoded = response.body.isEmpty ? const {} : jsonDecode(response.body);
    } catch (_) {
      throw WorkspaceException('HTTP_ERROR', '');
    }
    if (decoded is! Map) throw WorkspaceException('HTTP_ERROR', '');
    final payload = Map<String, dynamic>.from(decoded);
    if (response.statusCode >= 400 || payload['success'] == false) {
      throw _errorFromPayload(response.statusCode, payload);
    }
    final data = payload['data'];
    if (data is! Map) throw WorkspaceException('HTTP_ERROR', '');
    return IonAttachment.fromJson(Map<String, dynamic>.from(data));
  }

  @override
  Future<List<int>> downloadAttachment({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
    required int attachmentId,
  }) async {
    final request = http.Request(
      'GET',
      _uri(
        '/api/v1/ai/chat/sessions/$conversationId/attachments/$attachmentId/content',
        null,
      ),
    );
    request.headers.addAll(
      _headers(
        apiKey: apiKey,
        languageCode: languageCode,
        businessId: businessId,
        accept: '*/*',
      ),
    );
    final http.StreamedResponse streamed;
    try {
      streamed = await _client.send(request).timeout(const Duration(seconds: 40));
    } catch (_) {
      throw WorkspaceException('NETWORK', '');
    }
    if (streamed.statusCode >= 400) {
      throw WorkspaceException('HTTP_ERROR', '');
    }
    return streamed.stream.toBytes();
  }

  @override
  Future<void> deleteAttachment({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
    required int attachmentId,
  }) {
    return _send(
      method: 'DELETE',
      path: '/api/v1/ai/chat/sessions/$conversationId/attachments/$attachmentId',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
    ).then((_) {});
  }

  Future<http.StreamedResponse> _sendWithProgress(
    http.BaseRequest request,
    void Function(double progress)? onProgress,
  ) async {
    if (onProgress == null) {
      try {
        return await _client.send(request).timeout(const Duration(seconds: 120));
      } catch (_) {
        throw WorkspaceException('NETWORK', '');
      }
    }
    // MultipartRequest writes Content-Type and the boundary during finalize().
    final body = request.finalize();
    final total = request.contentLength;
    var sent = 0;
    final streamed = http.StreamedRequest(request.method, request.url);
    streamed.headers.addAll(request.headers);
    if (total != null && total > 0) streamed.contentLength = total;
    body.listen(
      (chunk) {
        sent += chunk.length;
        streamed.sink.add(chunk);
        if (total != null && total > 0) {
          onProgress((sent / total).clamp(0, 1).toDouble());
        }
      },
      onDone: streamed.sink.close,
      onError: streamed.sink.addError,
      cancelOnError: true,
    );
    try {
      return await _client.send(streamed).timeout(const Duration(seconds: 120));
    } catch (_) {
      throw WorkspaceException('NETWORK', '');
    }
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
  }) {
    return _openSse(
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
      path: '/api/v1/ai/chat/sessions/$conversationId/messages',
      query: const {'stream': 'true'},
      body: {
        'content': content,
        'approve_writes': approveWrites,
        'execution_mode': executionMode,
        'web_search_enabled': webSearchEnabled,
        'watch_presence': true,
        'page_visible': pageVisible,
      },
    );
  }

  @override
  Stream<IonChatEvent> subscribeRun({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
    required String runId,
    int? lastEventId,
  }) {
    return _openSse(
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
      path: '/api/v1/ai/chat/sessions/$conversationId/runs/$runId/events',
      lastEventId: lastEventId,
      body: {
        'last_event_id': ?lastEventId,
      },
    );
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
  }) {
    return _openSse(
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
      path: '/api/v1/ai/chat/sessions/$conversationId/runs/$runId/continue',
      query: const {'stream': 'true'},
      lastEventId: lastEventId,
      body: {
        'approve_writes': approveWrites,
        'execution_mode': executionMode,
        'web_search_enabled': webSearchEnabled,
        'last_event_id': ?lastEventId,
      },
    );
  }

  @override
  Future<IonActiveRun?> activeRun({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
  }) async {
    final data = await _send(
      method: 'GET',
      path: '/api/v1/ai/chat/sessions/$conversationId/active-run',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
    );
    if (data is! Map) return null;
    final parsed = IonActiveRun.fromJson(Map<String, dynamic>.from(data));
    if (parsed.runId.isEmpty) return null;
    return parsed;
  }

  Stream<IonChatEvent> _openSse({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required String path,
    Map<String, String>? query,
    Map<String, Object?>? body,
    int? lastEventId,
  }) async* {
    final request = http.Request('POST', _uri(path, query));
    request.headers.addAll(
      _headers(
        apiKey: apiKey,
        languageCode: languageCode,
        businessId: businessId,
        accept: 'text/event-stream',
      ),
    );
    if (lastEventId != null) {
      request.headers['Last-Event-ID'] = '$lastEventId';
    }
    if (body != null) request.body = jsonEncode(body);
    final http.StreamedResponse response;
    try {
      response = await _client.send(request);
    } catch (_) {
      throw WorkspaceException('NETWORK', '');
    }
    if (response.statusCode >= 400) {
      final bodyText = await response.stream.bytesToString();
      throw _errorFromBody(response.statusCode, bodyText);
    }
    final buffer = SseBuffer();
    try {
      await for (final chunk in response.stream.transform(utf8.decoder)) {
        for (final event in buffer.add(chunk)) {
          yield event;
        }
      }
    } catch (error) {
      if (error is WorkspaceException) rethrow;
      throw WorkspaceException('NETWORK', '');
    }
  }

  @override
  Future<bool> steer({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
    required String content,
  }) async {
    final data = await _send(
      method: 'POST',
      path: '/api/v1/ai/chat/sessions/$conversationId/steer',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
      body: {'content': content},
    );
    return data is Map && data['delivered'] == true;
  }

  @override
  Future<void> reportPresence({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
    required bool visible,
  }) async {
    await _send(
      method: 'POST',
      path: '/api/v1/ai/chat/sessions/$conversationId/presence',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
      body: {'visible': visible},
    );
  }

  @override
  Future<IonCompletionNotify> completionNotify({
    required String apiKey,
    required String languageCode,
  }) async {
    final data = await _send(
      method: 'GET',
      path: '/api/v1/ai/chat/completion-notify',
      apiKey: apiKey,
      languageCode: languageCode,
    );
    if (data is! Map) return const IonCompletionNotify();
    return IonCompletionNotify.fromJson(Map<String, dynamic>.from(data));
  }

  @override
  Future<IonCompletionNotify> updateCompletionNotify({
    required String apiKey,
    required String languageCode,
    bool? telegramEnabled,
    bool? baleEnabled,
    bool? emailEnabled,
  }) async {
    final data = await _send(
      method: 'PUT',
      path: '/api/v1/ai/chat/completion-notify',
      apiKey: apiKey,
      languageCode: languageCode,
      body: {
        'telegram_enabled': ?telegramEnabled,
        'bale_enabled': ?baleEnabled,
        'email_enabled': ?emailEnabled,
      },
    );
    if (data is! Map) return const IonCompletionNotify();
    return IonCompletionNotify.fromJson(Map<String, dynamic>.from(data));
  }

  @override
  Future<void> cancelActiveRun({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
  }) async {
    final data = await _send(
      method: 'GET',
      path: '/api/v1/ai/chat/sessions/$conversationId/active-run',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
    );
    if (data is! Map) return;
    final runId = data['run_id']?.toString().trim() ?? '';
    if (runId.isEmpty) return;
    await _send(
      method: 'POST',
      path: '/api/v1/ai/chat/sessions/$conversationId/runs/$runId/cancel',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
      body: const {},
    );
  }

  @override
  Future<IonTodoSnapshot> sessionTodos({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int conversationId,
  }) async {
    final data = await _send(
      method: 'GET',
      path: '/api/v1/ai/chat/sessions/$conversationId/todos',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
    );
    if (data is! Map) return const IonTodoSnapshot();
    return IonTodoSnapshot.fromJson(Map<String, dynamic>.from(data));
  }

  @override
  Future<List<IonSkill>> installedSkills({
    required String apiKey,
    required String languageCode,
    required int businessId,
  }) async {
    final data = await _send(
      method: 'GET',
      path: '/api/v1/businesses/$businessId/ai/skills/installed',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
    );
    return _maps(data, 'items').map(IonSkill.fromInstalled).toList();
  }

  @override
  Future<List<IonSkill>> marketplaceSkills({
    required String apiKey,
    required String languageCode,
    required int businessId,
  }) async {
    final data = await _send(
      method: 'GET',
      path: '/api/v1/ai/skills/marketplace/packages',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
      query: {'business_id': '$businessId', 'take': '20', 'skip': '0'},
    );
    return _maps(data, 'items').map(IonSkill.fromMarketplace).toList();
  }

  @override
  Future<void> setSkillEnabled({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int installId,
    required bool enabled,
  }) async {
    await _send(
      method: 'PUT',
      path: '/api/v1/businesses/$businessId/ai/skills/enabled',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
      body: {
        if (enabled) 'enable_ids': [installId] else 'disable_ids': [installId],
      },
    );
  }

  @override
  Future<void> installSkill({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int packageId,
  }) async {
    await _send(
      method: 'POST',
      path: '/api/v1/businesses/$businessId/ai/skills/install',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
      body: {'package_id': packageId},
    );
  }

  @override
  Future<IonMemory> memory({
    required String apiKey,
    required String languageCode,
    required int businessId,
  }) async {
    final data = await _send(
      method: 'GET',
      path: '/api/v1/ai/chat/memory',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
      query: {'business_id': '$businessId'},
    );
    if (data is! Map) return const IonMemory();
    return IonMemory.fromJson(Map<String, dynamic>.from(data));
  }

  @override
  Future<IonMemory> saveMemory({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required String instructions,
  }) async {
    final data = await _send(
      method: 'PUT',
      path: '/api/v1/ai/chat/memory',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
      body: {'business_id': businessId, 'instructions': instructions},
    );
    if (data is! Map) return IonMemory(instructions: instructions);
    return IonMemory.fromJson(Map<String, dynamic>.from(data));
  }

  @override
  Future<void> clearMemory({
    required String apiKey,
    required String languageCode,
    required int businessId,
  }) async {
    await _send(
      method: 'DELETE',
      path: '/api/v1/ai/chat/memory',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
      query: {'business_id': '$businessId'},
    );
  }

  @override
  Future<void> deleteMemoryItem({
    required String apiKey,
    required String languageCode,
    required int businessId,
    required int itemId,
  }) async {
    await _send(
      method: 'DELETE',
      path: '/api/v1/ai/chat/memory/items/$itemId',
      apiKey: apiKey,
      languageCode: languageCode,
      businessId: businessId,
      query: {'business_id': '$businessId'},
    );
  }

  Future<Object?> _send({
    required String method,
    required String path,
    required String apiKey,
    required String languageCode,
    int? businessId,
    Map<String, String>? query,
    Map<String, Object?>? body,
  }) async {
    final request = http.Request(method, _uri(path, query));
    request.headers.addAll(
      _headers(apiKey: apiKey, languageCode: languageCode, businessId: businessId),
    );
    if (body != null) request.body = jsonEncode(body);
    final http.StreamedResponse streamed;
    try {
      streamed = await _client.send(request).timeout(const Duration(seconds: 25));
    } catch (_) {
      throw WorkspaceException('NETWORK', '');
    }
    final response = await http.Response.fromStream(streamed);
    Object? decoded;
    try {
      decoded = response.body.isEmpty ? const {} : jsonDecode(response.body);
    } catch (_) {
      throw WorkspaceException('HTTP_ERROR', '');
    }
    if (decoded is! Map) {
      throw WorkspaceException('HTTP_ERROR', '');
    }
    final payload = Map<String, dynamic>.from(decoded);
    if (response.statusCode >= 400 || payload['success'] == false) {
      throw _errorFromPayload(response.statusCode, payload);
    }
    return payload['data'];
  }

  Uri _uri(String path, Map<String, String>? query) {
    return Uri.parse('$baseUrl$path').replace(
      queryParameters: query == null || query.isEmpty ? null : query,
    );
  }

  Map<String, String> _headers({
    required String apiKey,
    required String languageCode,
    int? businessId,
    String accept = 'application/json',
  }) {
    return {
      'Accept': accept,
      'Content-Type': 'application/json',
      'Accept-Language': languageCode,
      'Authorization': 'ApiKey $apiKey',
      'User-Agent': 'Ion/0.1.0',
      if (businessId != null) 'X-Business-ID': '$businessId',
    };
  }

  WorkspaceException _errorFromBody(int status, String body) {
    try {
      final decoded = jsonDecode(body);
      if (decoded is Map) {
        return _errorFromPayload(status, Map<String, dynamic>.from(decoded));
      }
    } catch (_) {}
    return WorkspaceException(status == 401 ? 'UNAUTHORIZED' : 'HTTP_ERROR', '');
  }

  WorkspaceException _errorFromPayload(int status, Map<String, dynamic> payload) {
    final error = payload['error'];
    var code = status == 401 ? 'UNAUTHORIZED' : 'HTTP_ERROR';
    var message = '';
    if (error is Map) {
      code = error['code']?.toString() ?? code;
      message = error['message']?.toString() ?? '';
    }
    return WorkspaceException(code, message);
  }
}

int? _preferredCurrencyId(Object? data) {
  final items = _maps(data);
  for (final item in items) {
    final code = item['code']?.toString().toUpperCase() ?? '';
    if (code == 'IRR' || code == 'IRT' || code == 'RIAL') {
      final id = (item['id'] as num?)?.toInt();
      if (id != null && id > 0) return id;
    }
  }
  if (items.isEmpty) return null;
  return (items.first['id'] as num?)?.toInt();
}

Map<String, Object?> _defaultFiscalYear() {
  final now = DateTime.now();
  final afterNowruz = now.month > 3 || (now.month == 3 && now.day >= 21);
  final startYear = afterNowruz ? now.year : now.year - 1;
  final start = DateTime(startYear, 3, 21);
  final end = DateTime(startYear + 1, 3, 20);
  String iso(DateTime value) =>
      '${value.year.toString().padLeft(4, '0')}-${value.month.toString().padLeft(2, '0')}-${value.day.toString().padLeft(2, '0')}';
  return {
    'title': 'سال مالی ${startYear - 621}',
    'start_date': iso(start),
    'end_date': iso(end),
    'is_last': true,
  };
}

List<Map<String, dynamic>> _maps(Object? data, [String? key]) {
  final Object? source;
  if (key != null && data is Map && data[key] is List) {
    source = data[key];
  } else {
    source = data;
  }
  if (source is! List) return const [];
  return [
    for (final item in source)
      if (item is Map) Map<String, dynamic>.from(item),
  ];
}
