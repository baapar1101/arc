import 'ai_pet_status.dart';

class AiPetApprovalOp {
  final String functionName;
  final String? label;
  final String? approvalId;
  final String? message;
  final Map<String, dynamic> arguments;

  const AiPetApprovalOp({
    required this.functionName,
    this.label,
    this.approvalId,
    this.message,
    this.arguments = const {},
  });

  factory AiPetApprovalOp.fromJson(Map<String, dynamic> json) {
    final args = json['arguments'];
    return AiPetApprovalOp(
      functionName: (json['function'] ?? json['name'] ?? '').toString(),
      label: json['label'] as String?,
      approvalId: json['approval_id'] as String?,
      message: json['message'] as String?,
      arguments: args is Map
          ? Map<String, dynamic>.from(args)
          : const <String, dynamic>{},
    );
  }

  String get displayLabel {
    final text = (label ?? '').trim();
    if (text.isNotEmpty) return text;
    return functionName;
  }
}

class AiPetActivityItem {
  final int sessionId;
  final String title;
  final String? runId;
  final String status;
  final AiPetStatus petStatus;
  final bool live;
  final bool canContinue;
  final String? phase;
  final String headline;
  final String? stopMessageFa;
  final DateTime? updatedAt;
  final List<AiPetApprovalOp> approvalOps;

  const AiPetActivityItem({
    required this.sessionId,
    required this.title,
    this.runId,
    required this.status,
    required this.petStatus,
    this.live = false,
    this.canContinue = false,
    this.phase,
    required this.headline,
    this.stopMessageFa,
    this.updatedAt,
    this.approvalOps = const [],
  });

  factory AiPetActivityItem.fromJson(Map<String, dynamic> json) {
    final opsRaw = json['approval_ops'];
    return AiPetActivityItem(
      sessionId: (json['session_id'] as num?)?.toInt() ?? 0,
      title: (json['title'] ?? '').toString(),
      runId: json['run_id']?.toString(),
      status: (json['status'] ?? '').toString(),
      petStatus: aiPetStatusFromApi(json['pet_status']?.toString()),
      live: json['live'] as bool? ?? false,
      canContinue: json['can_continue'] as bool? ?? false,
      phase: json['phase'] as String?,
      headline: (json['headline'] ?? json['title'] ?? '').toString(),
      stopMessageFa: json['stop_message_fa'] as String?,
      updatedAt: DateTime.tryParse(json['updated_at']?.toString() ?? ''),
      approvalOps: opsRaw is List
          ? opsRaw
                .whereType<Map>()
                .map(
                  (e) => AiPetApprovalOp.fromJson(Map<String, dynamic>.from(e)),
                )
                .toList()
          : const [],
    );
  }
}

class AiPetAlert {
  final String id;
  final String level;
  final String title;
  final String message;
  final String? actionPrompt;

  const AiPetAlert({
    required this.id,
    required this.level,
    required this.title,
    required this.message,
    this.actionPrompt,
  });

  factory AiPetAlert.fromJson(Map<String, dynamic> json) {
    return AiPetAlert(
      id: (json['id'] ?? '').toString(),
      level: (json['level'] ?? 'info').toString(),
      title: (json['title'] ?? json['message'] ?? '').toString(),
      message: (json['message'] ?? json['title'] ?? '').toString(),
      actionPrompt: json['action_prompt'] as String?,
    );
  }
}

class AiPetActivitySnapshot {
  final List<AiPetActivityItem> items;
  final AiPetStatus petStatus;
  final String headline;
  final List<AiPetAlert> alerts;
  final bool petEnabled;
  final bool hasSubscription;

  const AiPetActivitySnapshot({
    this.items = const [],
    this.petStatus = AiPetStatus.idle,
    this.headline = '',
    this.alerts = const [],
    this.petEnabled = true,
    this.hasSubscription = true,
  });

  factory AiPetActivitySnapshot.fromJson(Map<String, dynamic> json) {
    final itemsRaw = json['items'];
    final alertsRaw = json['alerts'];
    final items = itemsRaw is List
        ? itemsRaw
              .whereType<Map>()
              .map(
                (e) => AiPetActivityItem.fromJson(Map<String, dynamic>.from(e)),
              )
              .toList()
        : <AiPetActivityItem>[];
    return AiPetActivitySnapshot(
      items: items,
      petStatus: aiPetStatusFromApi(json['pet_status']?.toString()),
      headline: (json['headline'] ?? '').toString(),
      alerts: alertsRaw is List
          ? alertsRaw
                .whereType<Map>()
                .map((e) => AiPetAlert.fromJson(Map<String, dynamic>.from(e)))
                .toList()
          : const [],
      petEnabled: json['pet_enabled'] as bool? ?? true,
      hasSubscription: json['has_subscription'] as bool? ?? true,
    );
  }

  AiPetActivitySnapshot copyWith({
    List<AiPetActivityItem>? items,
    AiPetStatus? petStatus,
    String? headline,
    List<AiPetAlert>? alerts,
    bool? petEnabled,
    bool? hasSubscription,
  }) {
    return AiPetActivitySnapshot(
      items: items ?? this.items,
      petStatus: petStatus ?? this.petStatus,
      headline: headline ?? this.headline,
      alerts: alerts ?? this.alerts,
      petEnabled: petEnabled ?? this.petEnabled,
      hasSubscription: hasSubscription ?? this.hasSubscription,
    );
  }

  AiPetActivityItem? get focused {
    if (items.isEmpty) return null;
    return items.first;
  }

  AiPetActivityItem? itemForSession(int sessionId) {
    for (final item in items) {
      if (item.sessionId == sessionId) return item;
    }
    return null;
  }

  AiPetStatus statusForFollow(int? followSessionId) {
    if (followSessionId == null) return petStatus;
    if (followSessionId <= 0) return AiPetStatus.idle;
    return itemForSession(followSessionId)?.petStatus ?? AiPetStatus.idle;
  }

  bool hasAttentionBesides(int? followSessionId) {
    return items.any((item) {
      if (followSessionId != null && item.sessionId == followSessionId) {
        return false;
      }
      return item.petStatus == AiPetStatus.needsInput ||
          item.petStatus == AiPetStatus.blocked;
    });
  }
}
