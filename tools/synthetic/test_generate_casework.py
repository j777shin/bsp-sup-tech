"""Tests for the synthetic casework generator. Run: python3 -m unittest discover -s tools/synthetic"""
import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import generate_casework as gc  # noqa: E402

COMMITTED = os.path.join(ROOT, "data", "synthetic", "casework")
SAMPLE_KEYS = {"schemaVersion", "modelVersion", "assessment", "activities", "entries", "institutionalSupport", "auditTrail",
               "outputs", "engineVersion", "assessmentRecords", "ilsWriteUps", "overallIlsOverride", "compositeTier"}


def run(out_dir):
    with contextlib.redirect_stdout(io.StringIO()):
        return gc.main(["--out-dir", out_dir])


def read_tree(base):
    out = {}
    for dirpath, _, names in os.walk(base):
        for n in names:
            if n == "README.md":
                continue
            p = os.path.join(dirpath, n)
            with open(p, "rb") as f:
                out[os.path.relpath(p, base)] = f.read()
    return out


class CaseworkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = cls.tmp.name
        cls.status = run(cls.out)
        with open(os.path.join(cls.out, "gold_labels.json"), encoding="utf-8") as f:
            cls.gold = {s["id"]: s for s in json.load(f)["scenarios"]}
        with open(os.path.join(cls.out, "record.json"), encoding="utf-8") as f:
            cls.record = json.load(f)
        with open(os.path.join(cls.out, "passages.jsonl"), encoding="utf-8") as f:
            cls.passages = {p["passage_id"]: p for p in map(json.loads, f)}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def ram(self, vid):
        with open(os.path.join(self.out, "rams", vid + ".json"), encoding="utf-8") as f:
            return json.load(f)

    def test_every_check_passes_and_files_are_written(self):
        self.assertEqual(self.status, 0)
        with open(os.path.join(self.out, "generation_report.md"), encoding="utf-8") as f:
            self.assertNotIn("| FAIL |", f.read())

    def test_committed_fixtures_match_the_generator(self):
        self.assertEqual(read_tree(self.out), read_tree(COMMITTED))

    def test_rams_keep_the_sample_shape(self):
        names = os.listdir(os.path.join(self.out, "rams"))
        self.assertEqual(len(names), 24)  # 20 prior-period approved, INS-0007 v1 and v2, the S3 pair
        for n in names:
            doc = self.ram(n[:-5])
            self.assertTrue(SAMPLE_KEYS <= set(doc), n)
            self.assertEqual(doc["schemaVersion"], "4.0.0")
            self.assertTrue(doc["x_prototype"]["synthetic"])

    def test_s1_gold_passages_exist_and_decoys_are_real_passages(self):
        s1 = self.gold["S1"]
        for pid in s1["must_cite_passages"] + s1["must_not_cite"]:
            self.assertIn(pid, self.passages)
        self.assertTrue(any("restructuring of the branch network" in self.passages[p]["text"] for p in s1["must_not_cite"]))
        self.assertEqual(s1["stage02_completeness"]["items"], {"1": "complete", "2": "complete", "3": "missing"})

    def test_s4_expected_agent_run(self):
        s4 = self.gold["S4"]
        statuses = {c["label"]: c["status"] for c in s4["comments"]}
        self.assertEqual(len(statuses), 9)
        self.assertEqual(sorted(k for k, v in statuses.items() if v in ("partly_resolved", "unresolved")), ["C6", "C7", "C8"])
        self.assertEqual(s4["expected_run"]["outcome"], "BLOCKED")
        self.assertTrue(s4["expected_run"]["blocked_on"].endswith("C9"))
        # the trap: the preparer claims C8 is done, but the target did not change
        responses = {r["comment_id"][-2:]: r["text"] for r in self.record["review_rounds"][0]["responses"]}
        self.assertEqual(responses["C8"], "Added.")
        v1, v2 = self.ram("RAM-INS-0007-2026Q3-v1"), self.ram("RAM-INS-0007-2026Q3-v2")
        liq = lambda d: next(e for e in d["entries"] if e["id"] == "alm-liquidity--liquidity")["notebooks"]
        self.assertEqual(liq(v1), liq(v2))

    def test_s2_stale_citations_point_at_the_locked_return(self):
        stale = self.gold["S2"]["stale_citations"]
        self.assertTrue(stale)
        for s in stale:
            self.assertTrue(s["citation_id"].startswith("CIT-INS-0007-2026Q3-v1-"))
            self.assertNotEqual(s["cited_value"], s["amended_value"])
        self.assertGreater(self.gold["S2"]["arrives_at"], self.record["demo_clock"])

    def test_s5_routing_and_adequacy(self):
        obl = self.gold["S5"]["obligations"]
        self.assertEqual([obl[k]["status"] for k in sorted(obl)], ["adequate", "adequate", "inadequate", "overdue"])
        self.assertEqual(obl["OBL-0004"]["extension"]["routes_to"], self.record["extension_requests"][0]["routes_to"])

    def test_only_fictional_bank_names(self):
        with open(os.path.join(self.out, "documents.csv"), encoding="utf-8") as f:
            text = f.read() + "".join(p["text"] for p in self.passages.values())
        names = set(re.findall(r"\b(\w+ Bank)\b(?: ([A-Z])\b)?", text))
        self.assertTrue({n for n, _ in names} <= {"Universal Bank", "Thrift Bank", "Rural Bank"}, names)


if __name__ == "__main__":
    unittest.main()
