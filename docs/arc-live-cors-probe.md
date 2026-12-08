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

## Interactive launcher

On a trusted operator computer, copy the three Python scripts from the
same reviewed commit to a private directory. Run these commands from that
directory (on Windows use `py -3` instead of `python3`):

```sh
python3 run_arc_live_cors.py
python3 run_arc_live_cors.py --run
```

The default command runs only the synthetic fixtures. Live mode requires
an interactive terminal, working DNS, confirmation of the approved
Preview target and existing credential, and hidden credential entry.
It refuses to overwrite an existing result. The child process receives
the secret in its environment; sufficiently privileged local processes
may access it. Do not run on an untrusted or shared machine. On Windows,
protect the directory using NTFS permissions. Send only the redacted
`arc-live-cors-result.json` for review. Do not send the credential.
The launcher validates basic receipt identity and count, not independent
authenticity or the actual scope of the credential. No live/browser
qualification is implied by offline tests. Interactive Windows live execution remains unverified.

## CI-generated operator package

After both Linux and Windows offline jobs pass, the package job reads
only the four allowlisted regular Git blobs from the exact PR head:
the probe, fixture tests, launcher, and this runbook (README.md).
It includes a manifest recording both the pinned backend source and
the actual operator commit, plus individual SHA-256 values. It builds
the ZIP twice, compares the bytes, and runs the extracted offline tests
before uploading a seven-day GitHub Actions artifact. The artifact has
no credential, response data or historical database archive.

Download the artifact only from a successful run of the independently
reviewed commit. The downloaded Actions wrapper may contain a nested
operator ZIP. Verify the inner ZIP SHA-256 against the package job log,
then independently verify its manifest and file hashes. A digest and CI
receipt establish reproducibility and integrity, not approval, signature,
or trustworthy code in an unreviewed PR. No live credentials are passed
to CI. Windows CI exercises offline startup and noninteractive refusal,
not the hidden-input path or actual authenticated traffic.

The command line examples above remain unchanged after extracting the
inner ZIP to a trusted private directory.
