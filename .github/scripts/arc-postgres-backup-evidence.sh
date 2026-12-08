#!/usr/bin/env bash
# Syntactic checks only. Never grants authorization or proves backup content.
set -euo pipefail
[[ "$OPERATION" == bootstrap || "$OPERATION" == migrate ]]
[[ "$SNAPSHOT" =~ ^snap-[a-z0-9-]{8,100}$ ]]
[[ "$RESTORE_BRANCH" =~ ^br-[a-z0-9-]{8,100}$ ]]
[[ "$RECEIPT_SHA" =~ ^[a-f0-9]{64}$ ]]
test "$RESTORE_BRANCH" != "br-calm-hall-bc5gmmtt"
if [[ "$OPERATION" == migrate ]]; then
  # The known empty-state backup cannot qualify the migrated baseline.
  test "$SNAPSHOT" != "snap-quiet-hat-bc2d27m5"
  test "$RESTORE_BRANCH" != "br-late-surf-bc7fvhyx"
fi
printf 'Operation: %s\nReviewed backup: %s\nSeparate restore branch: %s\nEvidence digest: %s\n' "$OPERATION" "$SNAPSHOT" "$RESTORE_BRANCH" "$RECEIPT_SHA" >> "$GITHUB_STEP_SUMMARY"
echo 'Identifiers are syntactic checks only; provider identity, freshness, content and restore success require independent protected-environment review.' >> "$GITHUB_STEP_SUMMARY"
