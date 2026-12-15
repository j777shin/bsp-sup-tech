"""Tests for the synthetic FRP generator. Run: python3 -m unittest discover -s tools/synthetic"""
import datetime as dt
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools", "frp_core"))
import generate_frp as g  # noqa: E402
from frp_core import load_indicators, load_slice  # noqa: E402


class GeneratorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.core = load_slice(os.path.join(ROOT, "config/frp/core_slice_v1.json"),
                              os.path.join(ROOT, "data/schema/frp/frp_accounts.csv"))
        cls.ind_spec, cls.defs = load_indicators(os.path.join(ROOT, "config/indicators/frp_core_indicators_v1.json"), cls.core)
        cls.insts, cls.period_rows, cls.subs, cls.values = g.generate(cls.core)
        cls.results, cls.panels, cls.signals, cls.changed = g.check_gold(
            cls.core, cls.defs, cls.ind_spec, cls.insts, cls.subs, cls.values)

    def test_every_gold_expectation_passes(self):
        failed = [r for r in self.results if not r["passed"]]
        self.assertEqual(failed, [])

    def test_shape(self):
        self.assertEqual(len(self.insts), 20)
        self.assertEqual(len(self.subs), 20 * 8 + 2)  # one amendment, one rejected return
        self.assertEqual({r["period"] for r in self.period_rows}, set(g.periods("2024Q4", "2026Q3")))

    def test_due_dates_follow_the_offsite_calendar(self):
        due = {r["period"]: r["due_date"] for r in self.period_rows}
        self.assertEqual(due["2026Q3"], "2026-11-16")  # 15 November 2026 is a Sunday
        self.assertEqual(due["2026Q1"], "2026-05-15")
        for r in self.period_rows:
            self.assertLess(dt.date.fromisoformat(r["due_date"]).weekday(), 5)

    def test_amendment_touches_only_what_reclassification_moves(self):
        v1, v2 = self.values[(g.FEATURED, "2026Q3", 1)], self.values[(g.FEATURED, "2026Q3", 2)]
        moved_memo = {"S11A.140150018512600000", "S11A.140150019000600000"}  # gross NPL and allowance memo lines
        unchanged = [lid for lid in self.core.lines
                     if lid.startswith("BS.2")  # every liability line
                     or (lid.startswith("S11A.") and lid not in moved_memo)  # gross loans by counterparty
                     or lid.startswith("S11B.")]  # restructured loans stay restructured
        for lid in unchanged:
            self.assertEqual(v1[lid], v2[lid], lid)
        self.assertGreater(v2["S11A.140150018512600000"], v1["S11A.140150018512600000"])
        self.assertEqual(v1["BS.215000000000000000"], v2["BS.215000000000000000"])

    def test_accepted_returns_are_locked_on_or_after_submission(self):
        for s in self.subs:
            if s["status"] == "accepted":
                self.assertGreater(s["locked_at"], s["submitted_at"], s["submission_id"])

    def test_same_seed_gives_identical_files(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            for d in (a, b):
                with open(os.devnull, "w") as null:
                    old, sys.stdout = sys.stdout, null
                    try:
                        self.assertEqual(g.main(["--out-dir", d]), 0)
                    finally:
                        sys.stdout = old
            for name in sorted(os.listdir(a)):
                with open(os.path.join(a, name), "rb") as fa, open(os.path.join(b, name), "rb") as fb:
                    self.assertEqual(fa.read(), fb.read(), name)

    def test_committed_fixtures_match_the_generator(self):
        target = os.path.join(ROOT, "data/synthetic/frp")
        if not os.path.isdir(target):
            self.skipTest("fixtures not generated")
        with tempfile.TemporaryDirectory() as d:
            with open(os.devnull, "w") as null:
                old, sys.stdout = sys.stdout, null
                try:
                    g.main(["--out-dir", d])
                finally:
                    sys.stdout = old
            for name in sorted(os.listdir(d)):
                with open(os.path.join(d, name), "rb") as fa, open(os.path.join(target, name), "rb") as fb:
                    self.assertEqual(fa.read(), fb.read(), f"{name} is stale: rerun tools/synthetic/generate_frp.py")


if __name__ == "__main__":
    unittest.main()
