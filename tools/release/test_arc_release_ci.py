import unittest
from arc_release_ci import (REQUIRED, REPO, BASE, BRANCH, qualify as qualify_runs,
                            confirm_pr, EXPECTED_JOB_COUNTS, SHA_STEP)

SHA = "a" * 40
OLD = "b" * 40


def fixture():
    return [dict(workflow_id=wid, name=name, head_sha=SHA, event="pull_request",
                 head_repository={"full_name": REPO}, run_number=1, run_attempt=1,
                 id=i+100, status="completed", conclusion="success")
            for i,(wid,name) in enumerate(REQUIRED.items())]


def jobs(run):
    return [dict(id=1000+i, run_id=run["id"], run_attempt=run["run_attempt"],
                 head_sha=run["head_sha"], status="completed", conclusion="success",
                 steps=[dict(name=SHA_STEP, status="completed", conclusion="success")])
            for i in range(EXPECTED_JOB_COUNTS.get(run["workflow_id"], 1))]


def qualify(sha, runs):
    return qualify_runs(sha, runs, jobs)


class ReleaseGateTest(unittest.TestCase):
    def test_all_exact_workflows(self):
        report = qualify(SHA, fixture())
        self.assertTrue(report["ci_qualified"])
        self.assertFalse(report["production_ready"])

    def test_old_sha_missing_skipped_or_pending(self):
        for patch in ({"head_sha": OLD}, {"status":"in_progress", "conclusion":None},
                      {"conclusion":"skipped"}, {"conclusion":"failure"},
                      {"event":"workflow_dispatch"},
                      {"head_repository":{"full_name":"different/repo"}},
                      {"name":"Unexpected workflow"}):
            runs = fixture()
            runs[0].update(patch)
            self.assertFalse(qualify(SHA, runs)["ci_qualified"], patch)
        self.assertFalse(qualify(SHA, fixture()[1:])["ci_qualified"])

    def test_latest_run_or_attempt_wins(self):
        runs = fixture()
        for patch in ({"run_number":2}, {"run_attempt":2}):
            fail = dict(runs[0], **patch)
            fail["conclusion"] = "failure"
            self.assertFalse(qualify(SHA, runs+[fail])["ci_qualified"])
            self.assertFalse(qualify(SHA, [fail]+runs)["ci_qualified"])

    def test_checkout_evidence_required(self):
        for patch in ({"steps": []}, {"head_sha": OLD}, {"run_attempt": 2},
                      {"conclusion": "skipped"}, {"run_id": 999}):
            def bad(run):
                result = jobs(run)
                result[0].update(patch)
                return result
            self.assertFalse(qualify_runs(SHA, fixture(), bad)["ci_qualified"], patch)
        self.assertFalse(qualify_runs(SHA, fixture(), lambda run: [])["ci_qualified"])
        self.assertFalse(qualify_runs(SHA, fixture(), lambda run: jobs(run)[:1])["ci_qualified"])

    def test_pr_pinned(self):
        pr = {"state":"open","head":{"sha":SHA,"ref":BRANCH,"repo":{"full_name":REPO}},
              "base":{"ref":BASE,"repo":{"full_name":REPO}}}
        confirm_pr(pr,SHA)
        with self.assertRaises(ValueError):
            confirm_pr(pr,OLD)
        with self.assertRaises(ValueError):
            confirm_pr(dict(pr,state="closed"),SHA)


if __name__ == "__main__":
    unittest.main()
