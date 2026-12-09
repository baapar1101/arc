# ARC — ChatGPT handoff / research checkpoint

- Recorded: 2026-12-09 (UTC date; session started approximately 15:01 UTC; exact write time is recorded by GitHub commit metadata).
- Repository: `baapar1101/arc`
- Branch: `research/clean-schema-rehearsal-6695d52`
- Status: HANDOFF RECONSTRUCTED; research-only; no release or deployment approval.
- Scope: restore durable continuity and reconcile the existing research branch; only this document is changed in this checkpoint.

## Provenance and access
The file was absent or inaccessible at the exact requested path: repeated GitHub Contents API reads returned HTTP 404, including the preceding turn in this conversation. The repository exists, is not archived, and GitHub returned pull=true, push=true, admin=true. The exact branch was found and its HEAD resolved. The user then explicitly authorized creation if absent, with valid conversation history and write access. This is a reconstructed initial checkpoint, not a recovered copy of previous notes. Earlier chat summaries are not treated as current verified facts; no prior file content could be preserved because none was retrievable. Successful creation and readback must be verified from GitHub after writing.

## Verified code baseline (before this documentation commit)
- HEAD: [a00e860c8f5b1ee5b8aaadc2abee9320ad74e843](https://github.com/baapar1101/arc/commit/a00e860c8f5b1ee5b8aaadc2abee9320ad74e843), timestamp 2026-12-09T08:11:11Z.
- Message: test(db): qualify related CRM RLS reads, task identity refusals and scope revocation.
- Changed code file in baseline commit: `hesabixAPI/arc_clean_schema_rehearsal.py`.
- Diff verified: `rehearse_full_scheduler_under_rls` extends own-tenant versus foreign-tenant visibility checks across process definitions, process stages, close reasons, persons and activities; checks eight invalid activity insertion variants and five forbidden metadata/activity mutations (SQLSTATE 42501); checks actual ORM task visibility and revocation of scheduler scope. Receipt fields are extended for these checks. These counts are from the inspected test code, not separately inspected receipt artifacts.
- [PR #15](https://github.com/baapar1101/arc/pull/15): open, draft, not merged; head matches verified baseline; base `feature/vercel-backend`; GitHub reports mergeable=true (not authorization). PR explicitly limits work to disposable PostgreSQL 17 loopback research, exact source ancestry, no historical archive, no migrations or stamping, no Neon connection, no replacement bootstrap or live authorization.

## Actual CI evidence at the code baseline
All four returned pull_request runs completed successfully. No push runs were returned for this SHA.

| Workflow | Run | Result |
|---|---|---|
| ARC clean schema research rehearsal | [#187](https://github.com/baapar1101/arc/actions/runs/48258508851) | success |
| Distribution reconciliation | [#426](https://github.com/baapar1101/arc/actions/runs/48258509047) | success |
| ARC CRM recovery UI research | [#21](https://github.com/baapar1101/arc/actions/runs/48258508882) | success |
| Distribution Flutter regression | [#417](https://github.com/baapar1101/arc/actions/runs/48258508922) | success |

Run #187 job clean-schema: success, including exact source/archive exclusion/dependencies, disposable loopback PostgreSQL rehearsal, and qualified structural manifest upload. Manifest contents and individual receipt values were not retrieved. Other runs were verified at workflow level only. No new local tests were executed in this session. These results apply only to the above code SHA, not automatically to the new documentation commit.

## Changes in this session
- Added only `docs/CHATGPT_HANDOFF.md`; no application code, schema, workflow, PR state, or environment modifications.
- Documentation commit SHA is determined by GitHub on creation; self-referencing a commit hash inside its own content is not possible. The commit containing this version and its timestamp are available via GitHub file history. Readback and any new CI must be verified separately.
- No merge, deployment, production change, migration execution, role grant, or live environment access was performed.

## Open items, environment and approval gates
- Prior handoff history unavailable; do not infer unverified milestones or release readiness from this reconstruction.
- CI for the documentation commit is unverified at recording time.
- Research fixture: disposable PostgreSQL 17 loopback only, as evidenced by PR and successful rehearsal job. Staging, production, Neon, Redis, Vercel and live tenant/runtime state are not verified in this session; no authorization to change them.
- No independently approved next application-code change is established by this conversation or PR metadata. Preserve the draft PR and research scope.
- No secrets or credentials recorded.

## Next permitted step
1. Read this exact file from the branch and confirm repository pull/push access and current HEAD; stop on any read/write error.
2. Verify the documentation commit/readback and query pull_request and push CI for the current HEAD. If queued/in progress, record actual status; if failed, inspect job/step evidence without changing other files until a permitted next change is established.
3. For the code baseline, inspect run #187 structural manifest/receipt if available via GitHub and reconcile extended RLS counters (5 related tables, 8 denied inserts, 5 denied mutations, scope revocation) against actual artifact evidence; distinguish code assertions from observed receipt values. Review PR #15 research scope and any unresolved gates. Record evidence and propose a precise next research step if no approved step can be established.
4. Only after an independently authorized next implementation step is identified, act within the specified branch/path scope. No merge, deploy, staging/production changes or live database operations without separate approval. Update this handoff with real identifiers, actual test/CI outcomes, limits and next actions, then commit and reread it.
