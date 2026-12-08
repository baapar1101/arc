# ARC read-only GitHub environment audit

Use Python 3.9+ and an existing, authenticated GitHub CLI (`gh`) on a trusted administrator workstation. No new access token is requested; use approved permissions and never share credentials. Run from a private directory with no other files of the same report name. On Windows, protect the directory with NTFS access controls.

Offline tests (no network):

    py -3 -m unittest -v test_arc_environment_audit

Live read-only metadata checks:

    py -3 arc_environment_audit.py --audit

On Linux/macOS substitute `python3` for `py -3`. The script uses only GET to fixed GitHub.com endpoints for baapar1101/arc and arc-staging-db-operator. It lists secret metadata, not values, and writes only redacted check statuses to `arc-github-environment-audit.json`. It does not change GitHub or Neon, dispatch workflows, or overwrite an existing report. No raw CLI output is saved. Exit 0 means metadata screen PASS; 1 means refusal or report write error; 2 means FAIL or UNVERIFIED. Never interpret API denial as proof of absence. The `can_admins_bypass` field and branch policy type may not be returned by GitHub; missing fields remain UNVERIFIED and require independent UI verification. Reviewers' independence, actual credential contents, schema safety and operator authorization remain separate manual gates even after PASS. Metadata may change between calls; verify again before dispatch. The unsigned report is not independent approval or proof of authenticity. Do not send CLI tokens, raw responses, SQL or secrets; share only the redacted JSON. The script has synthetic fixture tests; live GitHub and Windows execution are not verified.

API references:
- https://docs.github.com/en/rest/deployments/environments
- https://docs.github.com/en/rest/deployments/branch-policies
- https://docs.github.com/en/rest/actions/secrets
