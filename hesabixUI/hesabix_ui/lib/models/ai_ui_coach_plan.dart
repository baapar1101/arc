class AiUiCoachStep {
  final String action;
  final String targetId;
  final String? path;
  final String? message;

  const AiUiCoachStep({
    required this.action,
    required this.targetId,
    this.path,
    this.message,
  });

  factory AiUiCoachStep.fromJson(Map<String, dynamic> json) {
    return AiUiCoachStep(
      action: json['action']?.toString() ?? '',
      targetId: json['target_id']?.toString() ?? '',
      path: json['path']?.toString(),
      message: json['message']?.toString(),
    );
  }
}

class AiUiCoachPlan {
  final String mode;
  final String query;
  final String targetId;
  final String message;
  final List<AiUiCoachStep> steps;
  final List<Map<String, dynamic>> alternatives;

  const AiUiCoachPlan({
    required this.mode,
    required this.query,
    required this.targetId,
    required this.message,
    required this.steps,
    this.alternatives = const [],
  });

  factory AiUiCoachPlan.fromJson(Map<String, dynamic> json) {
    var source = json;
    final nested = json['plan'];
    if (nested is Map && json['steps'] == null) {
      source = Map<String, dynamic>.from(nested);
    }
    final rawSteps = source['steps'];
    return AiUiCoachPlan(
      mode: source['mode']?.toString() ?? 'guide',
      query: source['query']?.toString() ?? '',
      targetId: source['target_id']?.toString() ?? '',
      message: source['message']?.toString() ?? '',
      steps: rawSteps is List
          ? rawSteps
                .whereType<Map>()
                .map((e) => AiUiCoachStep.fromJson(Map<String, dynamic>.from(e)))
                .where((s) => s.action.isNotEmpty)
                .toList()
          : const <AiUiCoachStep>[],
      alternatives: source['alternatives'] is List
          ? (source['alternatives'] as List)
                .whereType<Map>()
                .map((e) => Map<String, dynamic>.from(e))
                .toList()
          : const <Map<String, dynamic>>[],
    );
  }

  bool get isEmpty => steps.isEmpty;
}
