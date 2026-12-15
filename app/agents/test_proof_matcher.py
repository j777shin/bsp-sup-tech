"""Tests for the proof matcher. Run: python3 -m unittest discover -s app/agents -t ."""
import contextlib
import io
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools", "eval"))
from app.agents import proof_matcher as pm  # noqa: E402
import eval_proof_matcher as ev  # noqa: E402


class EvaluationTests(unittest.TestCase):
    def test_every_expectation_passes(self):
        checks, _ = ev.evaluate(ev.load())
        self.assertEqual([c for c in checks if not c["passed"]], [])

    def test_committed_report_and_run_match(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ev.main(["--out-dir", tmp]), 0)
            for name in ("report.md", "run_S5.json"):
                with open(os.path.join(tmp, name), encoding="utf-8") as a, \
                        open(os.path.join(ROOT, "data", "eval", "proof_matcher", name), encoding="utf-8") as b:
                    self.assertEqual(a.read(), b.read(), name)


class NeedsTests(unittest.TestCase):
    """What the rules provider reads from a requirement, in wordings the fixtures don't use."""

    def needs(self, text, rtype="policy_update"):
        return [n["kind"] for n in pm.RulesProvider().requirement_needs(text, rtype)]

    def test_board_in_the_text_or_the_type_needs_board_approval(self):
        self.assertEqual(self.needs("Send the liquidity policy as approved by the Board."), ["board_approval", "topic"])
        self.assertEqual(self.needs("Set a single-borrower limit.", "board_resolution"), ["board_approval", "topic"])

    def test_independence_comes_from_the_type_or_the_text(self):
        self.assertIn("independent", self.needs("Validate the new model.", "independent_validation"))
        self.assertIn("independent", self.needs("Have the external auditor confirm the reconciliation."))

    def test_the_topic_decides_only_when_nothing_formal_is_asked(self):
        topic = pm.RulesProvider().requirement_needs("Submit the quarterly arrears report.", "monitoring_report")[-1]
        self.assertTrue(topic["formal"])
        topic = pm.RulesProvider().requirement_needs("Submit the arrears policy, approved by the Board.", "policy_update")[-1]
        self.assertFalse(topic["formal"])


class RunTests(unittest.TestCase):
    def setUp(self):
        self.data = ev.load()
        self.obligations, self.proofs, self.extensions = ev.s5_inputs(self.data)

    def test_the_same_inputs_give_the_same_run(self):
        a = ev.match(self.data, self.obligations, self.proofs, self.extensions, "2026-12-16T09:00:00+08:00")
        b = ev.match(self.data, self.obligations, self.proofs, self.extensions, "2026-12-16T09:00:00+08:00")
        self.assertEqual(a["run_id"], b["run_id"])
        self.assertEqual(a["decides_nothing"], "The verifier decides each obligation; this run only reports.")

    def test_every_step_is_traced_and_the_owner_hears_of_gaps(self):
        run = ev.match(self.data, self.obligations, self.proofs, self.extensions, "2026-12-16T09:00:00+08:00")
        self.assertEqual(run["trace"][0]["action"], "load_inputs")
        self.assertEqual(run["trace"][-1], {"step": len(run["trace"]), "action": "finish", "outcome": "GAPS"})
        self.assertEqual(run["notifications"], [{"to": "U-LARA", "outcome": "GAPS", "obligations": ["OBL-0003", "OBL-0004"]}])


if __name__ == "__main__":
    unittest.main()
