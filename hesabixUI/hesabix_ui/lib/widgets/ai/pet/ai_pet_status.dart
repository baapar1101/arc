enum AiPetStatus {
  idle,
  running,
  needsInput,
  ready,
  blocked,
  teaser,
}

/// Poll cadence for the floating AI pet. Failures back off so a down API
/// is not stampeded by every open tab.
Duration aiPetPollInterval({required bool busy, required int failStreak}) {
  if (failStreak > 0) {
    final shift = (failStreak - 1).clamp(0, 3);
    final secs = (6 * (1 << shift)).clamp(6, 60).toInt();
    return Duration(seconds: secs);
  }
  return busy ? const Duration(seconds: 3) : const Duration(seconds: 6);
}

AiPetStatus aiPetStatusFromRun({
  required String status,
  bool live = false,
  bool fresh = false,
}) {
  switch (status) {
    case 'awaiting_approval':
      return AiPetStatus.needsInput;
    case 'error':
    case 'interrupted':
    case 'budget_exhausted':
      return AiPetStatus.blocked;
    case 'running':
      return (live || fresh) ? AiPetStatus.running : AiPetStatus.blocked;
    case 'completed':
      return AiPetStatus.ready;
    default:
      return AiPetStatus.idle;
  }
}

AiPetStatus aiPetStatusFromApi(String? raw) {
  switch (raw) {
    case 'needs_input':
      return AiPetStatus.needsInput;
    case 'blocked':
      return AiPetStatus.blocked;
    case 'ready':
      return AiPetStatus.ready;
    case 'running':
      return AiPetStatus.running;
    case 'teaser':
      return AiPetStatus.teaser;
    default:
      return AiPetStatus.idle;
  }
}

String aiPetStatusApiValue(AiPetStatus status) {
  switch (status) {
    case AiPetStatus.needsInput:
      return 'needs_input';
    case AiPetStatus.blocked:
      return 'blocked';
    case AiPetStatus.ready:
      return 'ready';
    case AiPetStatus.running:
      return 'running';
    case AiPetStatus.idle:
      return 'idle';
    case AiPetStatus.teaser:
      return 'teaser';
  }
}

int aiPetStatusPriority(AiPetStatus status) {
  switch (status) {
    case AiPetStatus.needsInput:
      return 0;
    case AiPetStatus.blocked:
      return 1;
    case AiPetStatus.ready:
      return 2;
    case AiPetStatus.running:
      return 3;
    case AiPetStatus.idle:
      return 4;
    case AiPetStatus.teaser:
      return 5;
  }
}

AiPetStatus pickAggregatePetStatus(Iterable<AiPetStatus> statuses) {
  var best = AiPetStatus.idle;
  var bestRank = aiPetStatusPriority(best);
  for (final status in statuses) {
    final rank = aiPetStatusPriority(status);
    if (rank < bestRank) {
      best = status;
      bestRank = rank;
    }
  }
  return best;
}
