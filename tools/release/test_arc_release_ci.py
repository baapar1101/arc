import unittest
from arc_release_ci import REQUIRED, REPO, BASE, BRANCH, qualify, confirm_pr

SHA = "a" * 40
OLD = "b" * 40


def fixture():
    return [dict(workflow_id=wid, name=name, head_sha=SHA, event="pull_request",
                 head_repository={"full_name": REPO}, run_number=1, run_attempt=1,
                 id=i+100, status="completed", conclusion="success")
            for i,(wid,name) in enumerate(REQUIRED.items())]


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
