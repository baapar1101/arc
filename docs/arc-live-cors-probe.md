# ARC live CORS operator probe

This probe targets only the exact isolated Backend Preview
`arc-staging-gbs7m8iib-baapar1101s-projects.vercel.app` with expected
source `6695d527e974f1e15223c32a049af2c99ebfd6a9`. It does not test the
current staging alias or the Production deployment.

Before running, independently verify the deployment ID
`dpl_Eg8RtL6p9SKjH8TK65xJHprbiUt2`, project, Preview scope, source,
approved frontend origin and existing scoped Vercel Automation Bypass
credential. Use an authorized operator terminal. Do not paste the secret
into chat, commit it, expose it in browser JavaScript, or create a new
bypass as part of the probe. No credential is required for CI fixtures.

With the existing approved credential supplied securely as
VERCEL_AUTOMATION_BYPASS_SECRET in the operator environment:

```sh
umask 077
ARC_LIVE_CORS_APPROVED=1 python3 scripts/arc_live_cors_probe.py > arc-live-cors-result.json
```

Exit 0 means all nine authenticated HTTP cases passed, exit 1 means
execution refused, exit 2 means at least one failed. The report contains
only test status and boolean assertions, not response bodies, headers,
or credentials. A direct TLS request is sent to the pinned hostname
without following redirects. The credential must be scoped and approved
for this target; the script does not prove its scope or expiry.

The CI workflow runs only synthetic fixtures and a missing-authorization
refusal test. Do not add secrets to pull request CI. A successful
authenticated HTTP report does not establish browser integration: the
test transport supplies a bypass header that ordinary frontend requests
do not send. It also does not establish CSP compatibility, alias
ownership, or authorization to move any domain. Independently validate
the real browser at the approved frontend origin under normal protection
and verify backend source identity before proposing an alias change.
Do not weaken deployment protection or expose bypass credentials to the
frontend. Production and business API remain outside the probe scope.
