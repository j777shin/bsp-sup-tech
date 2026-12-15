"""Tests for the RAM rules port and the Sample RAM JSON adapter. Run: python3 -m unittest discover -s tools/ram"""
import copy
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ram_engine as r  # noqa: E402

SAMPLE = os.path.join(r.ROOT, "refs", "BSP-provided", "Sample RAM JSON.json")


def tiny():
    return {
        "activities": [{"id": "g", "parentId": None, "nodeKind": "group", "importance": 3},
                       {"id": "a", "parentId": "g", "nodeKind": "subprocess", "importance": 4,
                        "functions": {"compliance": None, "internalAudit": None}}],
        "entries": [{"id": "a--credit", "activityId": "a", "riskAreaId": "credit", "applicable": True,
                     "inherentRisk": 1, "qrm": 3, "netRisk": 2}],
        "institutionalSupport": {"Earnings": 3, "Capital": 3, "Liquidity": 3, "Governance": 3},
        "overallIlsOverride": None,
    }


class EngineTests(unittest.TestCase):
    def test_heat_map_and_composite(self):
        out, net, issues = r.calculate_outputs(tiny())
        self.assertEqual(net["a"], 2)  # High inherent risk, Acceptable QRM -> Above average
        self.assertEqual(out["overallNetRisk"], 2)
        self.assertEqual(out["compositeRating"], "Stable")  # Above average x Acceptable, upper tier
        self.assertEqual(issues, [])

    def test_recorded_net_risk_that_differs_needs_a_reason(self):
        doc = tiny()
        doc["entries"][0]["netRisk"] = 3
        self.assertIn("NET_RISK_DIFFERS_WITHOUT_REASON", [i["code"] for i in r.calculate_outputs(doc)[2]])
        doc["entries"][0]["x_netRiskReason"] = "Mitigated by collateral."
        self.assertEqual(r.calculate_outputs(doc)[2], [])

    def test_override_needs_a_reason_and_drives_the_composite(self):
        doc = tiny()
        doc["overallIlsOverride"] = {"rating": 2, "reason": ""}
        out, _, issues = r.calculate_outputs(doc)
        self.assertIn("OVERRIDE_WITHOUT_REASON", [i["code"] for i in issues])
        self.assertEqual((out["calculatedOverallSupport"], out["overallSupport"]), (3, 2))
        self.assertEqual(out["compositeRating"], "Vulnerable")

    @unittest.skipUnless(os.path.exists(SAMPLE), "refs/ is not in this checkout")
    def test_reproduces_the_sample_parent_aggregates(self):
        with open(SAMPLE, encoding="utf-8") as f:
            doc = json.load(f)
        out, _, _ = r.calculate_outputs(copy.deepcopy(doc))
        self.assertEqual(out["parentAggregates"], doc["outputs"]["parentAggregates"])
        self.assertEqual(out["overallNetRisk"], doc["outputs"]["overallNetRisk"])
        # Known difference: support averages 2.5; the interim methodology breaks ties toward the worse level (2),
        # the sample's tool showed 3. Recorded as an open question, not a defect of this port.
        self.assertEqual((out["calculatedOverallSupport"], doc["outputs"]["calculatedOverallSupport"]), (2, 3))


if __name__ == "__main__":
    unittest.main()
