#!/usr/bin/env python3
"""Read-only CI qualification for the exact ARC PR head. Not deployment approval."""
import argparse
import json
import re
import subprocess
import sys

REPO = "baapar1101/arc"
BASE = "integration/reconcile-master-20261125"
BRANCH = "feature/vercel-backend"
REQUIRED = {
    435996128: "Distribution Flutter regression",
    437274582: "ARC managed PostgreSQL TLS rehearsal",
    437280170: "ARC managed Redis TLS and queue",
    437286027: "ARC private Blob adapter",
    438019044: "ARC telephony connector recovery",
    438038912: "ARC Flutter telephony commands",
    438470153: "ARC real Asterisk loopback integration",
    438848669: "ARC private media edge package",
    442238899: "ARC Android FGS device rehearsal",
    442248545: "ARC TLS ingress rehearsal",
    442269347: "ARC staging web build qualification",
    443779283: "ARC dedicated PostgreSQL operator bootstrap",
}


def valid_sha(sha):
    return isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{40}", sha) is not None


def confirm_pr(pr, sha):
    if not valid_sha(sha) or pr.get("state") != "open":
        raise ValueError("Open PR and full source SHA required")
    head, base = pr["head"], pr["base"]
    if (head["sha"] != sha or head["ref"] != BRANCH or base["ref"] != BASE
            or head["repo"]["full_name"] != REPO or base["repo"]["full_name"] != REPO):
        raise ValueError("PR source or integration target changed")


OPERATOR_WORKFLOW_ID = 443779283
OPERATOR_INSPECT_STEP = "Inspect immutable seed without restoring or printing records"

# These workflows each have two required jobs (matrix or sequential).
EXPECTED_JOB_COUNTS = {435996128: 2, 438019044: 2}
SHA_STEP = "Verify exact release source SHA"

# Require the actual hybrid qualification steps, not just successful
# checkout or a green workflow containing a skipped rehearsal.
HYBRID_REQUIRED_STEPS = {
    437274582: (
        "Verify managed database settings",
        "Prepare dedicated read-only connector PostgreSQL TLS fixture",
        "Verify integrated media revocation with PostgreSQL and Redis TLS",
    ),
    437280170: (
        "Qualify self-hosted loopback Redis package",
        "Run Redis TLS and RQ tests on disposable separate instances",
    ),
    438848669: (
        "Qualify complete synthetic configuration without runtime network",
        "Verify isolated hybrid backend container",
    ),
    442248545: (
        "Qualify isolated hybrid HTTPS proxy",
        "Rehearse actual connector nonce client and API through TLS",
        "Validate actual reverse proxy and Chromium",
    ),
}


def successful_step(job, name):
    matches = [step for step in job.get("steps", []) if step.get("name") == name]
    return (len(matches) == 1 and matches[0].get("status") == "completed"
            and matches[0].get("conclusion") == "success")


def source_jobs_verified(run, jobs):
    if len(jobs) != EXPECTED_JOB_COUNTS.get(run["workflow_id"], 1):
        return False
    if len({j.get("id") for j in jobs}) != len(jobs):
        return False
    return all(
        j.get("run_id") == run["id"]
        and j.get("run_attempt") == run["run_attempt"]
        and j.get("head_sha") == run["head_sha"]
        and j.get("status") == "completed" and j.get("conclusion") == "success"
        and successful_step(j, SHA_STEP)
        for j in jobs
    ) and all(
        len([j for j in jobs if successful_step(j, name)]) == 1
        for name in HYBRID_REQUIRED_STEPS.get(run["workflow_id"], ())
    )


def operator_inspection_verified(run, jobs):
    """PR inspection is mandatory, but live bootstrap must remain skipped.

    The inspect job checks a separately pinned operator source, not the PR
    source checkout. Never interpret this as database schema readiness.
    """
    if len(jobs) != 2 or len({j.get("id") for j in jobs}) != 2:
        return False
    if any(j.get("run_id") != run["id"] or
           j.get("run_attempt") != run["run_attempt"] or
           j.get("head_sha") != run["head_sha"] or
           j.get("status") != "completed" for j in jobs):
        return False
    by_name = {j.get("name"): j for j in jobs}
    if set(by_name) != {"inspect", "bootstrap"}:
        return False
    inspect, bootstrap = by_name["inspect"], by_name["bootstrap"]
    return (inspect.get("conclusion") == "success"
            and bootstrap.get("conclusion") == "skipped"
            and all(s.get("conclusion") == "skipped" for s in bootstrap.get("steps", []))
            and len([s for s in inspect.get("steps", [])
                     if s.get("name") == OPERATOR_INSPECT_STEP
                     and s.get("status") == "completed"
                     and s.get("conclusion") == "success"]) == 1)


def qualify(sha, runs, jobs_for_run):
    if not valid_sha(sha):
        raise ValueError("Full source SHA required")
    latest = {}
    for run in runs:
        wid = run.get("workflow_id")
        if (wid not in REQUIRED or run.get("head_sha") != sha
                or run.get("event") != "pull_request"
                or (run.get("head_repository") or {}).get("full_name") != REPO):
            continue
        order = tuple(run[k] for k in ("run_number", "run_attempt", "id"))
        if any(type(v) is not int or v < 1 for v in order):
            raise ValueError("Invalid workflow identity")
        if wid not in latest or order > latest[wid][0]:
            latest[wid] = (order, run)
    checks = []
    for wid, name in REQUIRED.items():
        run = latest.get(wid, (None, {}))[1]
        passed = (run.get("name") == name and run.get("status") == "completed"
                  and run.get("conclusion") == "success")
        operator = wid == OPERATOR_WORKFLOW_ID
        verified = bool(passed and not operator and source_jobs_verified(run, jobs_for_run(run)))
        inspected = bool(passed and operator and operator_inspection_verified(run, jobs_for_run(run)))
        checks.append({"workflow": name, "workflow_id": wid,
                       "run_id": run.get("id"), "status": run.get("status", "missing"),
                       "conclusion": run.get("conclusion"), "source_checkout_verified": verified,
                       "operator_inspection_verified": inspected,
                       "passed": verified or inspected})
    return {"source_sha": sha, "ci_qualified": all(c["passed"] for c in checks),
            "production_ready": False, "checks": checks}


def api(path, *, pages=False):
    cmd = ["gh", "api", "--method", "GET"]
    if pages:
        cmd += ["--paginate", "--slurp"]
    cmd.append(path)
    # No token argument or raw API errors in the report.
    result = subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=60)
    return json.loads(result.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--pr", type=int, default=10)
    args = parser.parse_args()
    try:
        if args.pr < 1 or not valid_sha(args.sha):
            raise ValueError("Invalid release identity")
        path = f"repos/{REPO}/pulls/{args.pr}"
        confirm_pr(api(path), args.sha)
        pages = api(f"repos/{REPO}/actions/runs?head_sha={args.sha}&event=pull_request&per_page=100",
                    pages=True)
        def jobs_for_run(run):
            endpoint = (f"repos/{REPO}/actions/runs/{run['id']}/attempts/"
                        f"{run['run_attempt']}/jobs?per_page=100")
            pages = api(endpoint, pages=True)
            return [job for page in pages for job in page["jobs"]]
        report = qualify(args.sha, [run for page in pages for run in page["workflow_runs"]],
                         jobs_for_run)
        # Avoid reporting success if a new head arrived during inspection.
        confirm_pr(api(path), args.sha)
        print(json.dumps(report, indent=2))
        return 0 if report["ci_qualified"] else 2
    except Exception:
        print(json.dumps({"ci_qualified": False, "production_ready": False,
                          "error": "Unable to verify exact PR head and workflow evidence"}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
