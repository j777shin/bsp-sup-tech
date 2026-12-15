"""Tests for the core FRP slice. Run: python3 -m unittest discover -s tools/frp_core"""
import json
import os
import random
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
from frp_core import Slice, SpecError, load_dictionary, load_indicators, parse_expr, quarter_shift, read_json  # noqa: E402
from build_core_slice import example_return  # noqa: E402

SPEC = os.path.join(ROOT, "config/frp/core_slice_v1.json")
INDICATORS = os.path.join(ROOT, "config/indicators/frp_core_indicators_v1.json")
DICTIONARY = load_dictionary(os.path.join(ROOT, "data/schema/frp/frp_accounts.csv"))


def spec():
    return read_json(SPEC)


class SliceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.core = Slice(spec(), DICTIONARY)

    def test_shape(self):
        self.assertEqual(len(self.core.lines), 166)
        self.assertEqual(len(self.core.rules), 39)
        self.assertEqual(len(self.core.ties), 6)
        self.assertEqual(len(self.core.bounds), 35)

    def test_no_rule_conflicts_with_outline(self):
        states = {self.core.outline_comparison(t)[0] for t in self.core.rules}
        self.assertNotIn("differs", states)

    def test_worked_example_passes_and_tampering_fails(self):
        values = example_return(self.core, random.Random(1), 10_000_000_000, "2026Q2")
        self.assertEqual(self.core.check(values), [])
        broken = dict(values)
        broken["BS.105050000000000000"] += 1  # cash without its rule recomputed
        failures = self.core.check(broken)
        self.assertTrue(any("does not add up" in f for f in failures))
        inputs = {k: v for k, v in values.items() if k in self.core.inputs}
        inputs["BS.105050000000000000"] += 1  # recomputed, but assets no longer equal liabilities plus equity
        failures = self.core.check(self.core.evaluate(inputs))
        self.assertTrue(any(f.startswith("tie BS.100000000000000000") for f in failures))

    def test_unknown_code_is_rejected(self):
        s = spec()
        s["sections"][0]["lines"].append("199999999999999999")
        with self.assertRaises(SpecError):
            Slice(s, DICTIONARY)

    def test_cycle_is_rejected(self):
        s = spec()
        s["rules"].append({"target": "BS.140150000000000000", "expr": "BS.140150500000000000", "basis": "test"})
        with self.assertRaises(SpecError):
            Slice(s, DICTIONARY)

    def test_derived_line_cannot_be_an_input(self):
        with self.assertRaises(SpecError):
            self.core.evaluate({"BS.100000000000000000": 1})

    def test_indicators_load_and_reject_unannualised_flow(self):
        _, defs = load_indicators(INDICATORS, self.core)
        self.assertEqual(len(defs), 15)
        bad = read_json(INDICATORS)
        roa = next(i for i in bad["indicators"] if i["id"] == "roa")
        roa["calc"].pop("annualise")
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(bad, f)
        try:
            with self.assertRaises(SpecError):
                load_indicators(f.name, self.core)
        finally:
            os.unlink(f.name)

    def test_expressions_and_quarters(self):
        self.assertEqual(parse_expr("BS.105050000000000000 - BS.105100000000000000"),
                         [(1, "BS.105050000000000000"), (-1, "BS.105100000000000000")])
        with self.assertRaises(SpecError):
            parse_expr("BS.105050000000000000 BS.105100000000000000")
        self.assertEqual(quarter_shift("2026Q1", -1), "2025Q4")
        self.assertEqual(quarter_shift("2025Q3", 4), "2026Q3")


if __name__ == "__main__":
    unittest.main()
