# CRM recovery center — research frontend contract

Status: research candidate, not mounted in production. Do not enable UI actions against the legacy API.

## Read inventory

`GET /api/v1/crm/businesses/{business_id}/automation/lifecycle/recovery`

Requires the authenticated Business owner. The API returns the ordinary success envelope with a `data` object containing:

- `lifecycle_state`: disabled, admission_enabled, running, draining or paused.
- `items`: bounded list of recovery records.
- `minimum_age_minutes`: 60.
- `has_more` and `next_cursor`: cursor object or null.

Query parameters: `status=all|unresolved|review_required`, `source=all|notification|sms|lead_outbox|deal_outbox|unproven_processing`, `limit=1..100` (default 50). For subsequent pages pass all three fields of `next_cursor` as query parameters: `after_source`, `after_enrollment_id`, `after_step_order`. Reset the cursor when business or filters change. Ordering is by source, enrollment ID and step order; the result is a live list, not a frozen snapshot.

Each item contains source, enrollment_id, step_order (nullable), status, claimed_at (UTC ISO timestamp or null), stale, cancellation_requested and eligible_for_quarantine. Unproven processing items have no reliable step or claim time. Display them as blockers requiring investigation; never offer a quarantine action for them. Inventory covers known claims and known review records, not all legacy failures or historical delivery activity. No phone, message, claim token or raw error is returned.

## Mutations

For notification and SMS:
`POST /api/v1/crm/businesses/{business_id}/automation/lifecycle/processing/quarantine`

Body: `{"enrollment_id":125,"step_order":2,"worker_stopped_attested":true}`.

For Lead and Deal Outbox:
`POST /api/v1/crm/businesses/{business_id}/automation/lifecycle/claims/quarantine`

Body adds `"entity_type":"lead"` or `"deal"`.

The client must require explicit operator confirmation that the relevant worker has stopped. An eligibility flag is advisory and is not proof of worker termination. The server rechecks all guards under lock. Do not offer replay, reset, delivery confirmation or quota refund. On success reload both the inventory and lifecycle status. A 409 means stale or ineligible state; refresh before allowing a new explicit request. Do not automatically retry a mutation after a network error or timeout; refresh status first. Show 401 as sign-in required, 403 as owner access required, 422 as invalid input, and 503 as unavailable. Do not reveal raw database exceptions.

## UI acceptance criteria

- Read-only list by default, with source/status filters and bounded next-page navigation.
- Show claimed/processing, review_required, stale and cancellation-requested separately.
- Show unproven processing explicitly even when it blocks pause.
- Only display the quarantine control for eligible rows; require worker-stop attestation and explicit confirmation.
- Preserve uncertain delivery wording after quarantine. Do not imply SMS credit was refunded or the provider action stopped.
- Refresh lifecycle counts separately; inventory does not replace the authoritative pause guard.
- No production activation until migrations, retention, authorization and actual worker coordination are qualified.
