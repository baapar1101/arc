import unittest
from arc_release_ci import (REQUIRED, REPO, BASE, BRANCH, qualify as qualify_runs,
                            confirm_pr, EXPECTED_JOB_COUNTS, SHA_STEP,
                            OPERATOR_WORKFLOW_ID, OPERATOR_INSPECT_STEP, HYBRID_REQUIRED_STEPS)

SHA = "a" * 40
OLD = "b" * 40


def fixture():
    return [dict(workflow_id=wid, name=name, head_sha=SHA, event="pull_request",
                 head_repository={"full_name": REPO}, run_number=1, run_attempt=1,
                 id=i+100, status="completed", conclusion="success")
            for i,(wid,name) in enumerate(REQUIRED.items())]


def jobs(run):
    if run["workflow_id"] == OPERATOR_WORKFLOW_ID:
        common = dict(run_id=run["id"], run_attempt=run["run_attempt"],
                      head_sha=run["head_sha"], status="completed")
        return [dict(common, id=1000, name="inspect", conclusion="success",
                     steps=[dict(name=OPERATOR_INSPECT_STEP, status="completed",
                                 conclusion="success")]),
                dict(common, id=1001, name="bootstrap", conclusion="skipped", steps=[])]
    return [dict(id=1000+i, run_id=run["id"], run_attempt=run["run_attempt"],
                 head_sha=run["head_sha"], status="completed", conclusion="success",
                 steps=[dict(name=name, status="completed", conclusion="success")
                        for name in (SHA_STEP, *HYBRID_REQUIRED_STEPS.get(run["workflow_id"], ()))])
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

    def test_hybrid_required_steps_cannot_be_missing_skipped_or_duplicated(self):
        for wid, names in HYBRID_REQUIRED_STEPS.items():
            for name in names:
                for mode in ("missing", "skipped", "failure", "duplicate"):
                    def bad(run):
                        result = jobs(run)
                        if run["workflow_id"] == wid:
                            steps = result[0]["steps"]
                            step = next(s for s in steps if s["name"] == name)
                            if mode == "missing":
                                steps.remove(step)
                            elif mode == "duplicate":
                                steps.append(dict(step))
                            else:
                                step["conclusion"] = mode
                        return result
                    with self.subTest(workflow=wid, step=name, mode=mode):
                        self.assertFalse(qualify_runs(SHA, fixture(), bad)["ci_qualified"])

    def test_operator_is_required_but_not_checkout_or_live_database_proof(self):
        result = qualify(SHA, fixture())
        operator = next(c for c in result["checks"] if c["workflow_id"] == OPERATOR_WORKFLOW_ID)
        self.assertEqual(len(result["checks"]), 12)
        self.assertTrue(operator["passed"])
        self.assertTrue(operator["operator_inspection_verified"])
        self.assertFalse(operator["source_checkout_verified"])
        self.assertFalse(result["production_ready"])
        self.assertFalse(qualify(SHA, [r for r in fixture()
                                      if r["workflow_id"] != OPERATOR_WORKFLOW_ID])["ci_qualified"])

    def test_operator_requires_successful_inspection_and_no_bootstrap_execution(self):
        for index, change in (
            (0, {"steps": []}),
            (0, {"conclusion": "failure"}),
            (0, {"name": "unexpected"}),
            (0, {"head_sha": OLD}),
            (1, {"conclusion": "success"}),
            (1, {"conclusion": "failure"}),
            (1, {"steps": [{"name": "executed", "conclusion": "success"}]}),
            (1, {"run_attempt": 2}),
        ):
            def bad(run):
                result = jobs(run)
                if run["workflow_id"] == OPERATOR_WORKFLOW_ID:
                    result[index].update(change)
                return result
            self.assertFalse(qualify_runs(SHA, fixture(), bad)["ci_qualified"], change)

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
