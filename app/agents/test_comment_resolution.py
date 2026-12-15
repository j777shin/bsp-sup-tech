"""Tests for the comment-resolution agent. Run: python3 -m unittest discover -s app/agents -t ."""
import contextlib
import io
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools", "eval"))
from app.agents import comment_resolution as cr  # noqa: E402
import eval_comment_resolution as ev  # noqa: E402


class EvaluationTests(unittest.TestCase):
    def test_every_expectation_passes(self):
        checks, _ = ev.evaluate(ev.load())
        self.assertEqual([c for c in checks if not c["passed"]], [])

    def test_committed_report_and_run_match(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ev.main(["--out-dir", tmp]), 0)
            for name in ("report.md", "run_S4.json"):
                with open(os.path.join(tmp, name), encoding="utf-8") as a, \
                        open(os.path.join(ROOT, "data", "eval", "comment_resolution", name), encoding="utf-8") as b:
                    self.assertEqual(a.read(), b.read(), name)


class AskExtractionTests(unittest.TestCase):
    """Wordings that are not in the gold set."""

    def setUp(self):
        self.p = cr.RulesProvider()

    def kinds(self, text):
        return [[a["kind"] for a in ask["alternatives"]] for ask in self.p.extract_asks(text)]

    def test_context_sentences_are_not_asks(self):
        self.assertEqual(self.kinds("Coverage is low for a thrift bank. Lower the QRM to Inadequate."), [["rating_change"]])
        self.assertEqual(self.p.extract_asks("Lower the QRM to Inadequate.")[0]["alternatives"][0]["level"], "inadequate")

    def test_lettered_parts_become_separate_asks(self):
        self.assertEqual(self.kinds("Two things: (a) cite the credit committee minutes, and (b) explain the trend in past-due loans."),
                         [["new_passage_citation"], ["narrative"]])
        self.assertEqual(self.p.extract_asks("(a) Cite the credit committee minutes.")[0]["alternatives"][0]["document_type"],
                         "credit_committee_minutes")

    def test_either_or(self):
        self.assertEqual(self.kinds("Revisit the rating or explain why the peer gap is acceptable."), [["rating_change", "narrative"]])

    def test_question_about_a_call_needs_the_record(self):
        asks = self.p.extract_asks("Did the bank tell us on the call that the policy changed? Reflect that.")
        self.assertEqual([a["alternatives"][0]["kind"] for a in asks], ["question", "depends_on_question"])

    def test_narrative_needs_most_of_the_topic(self):
        topic = cr.topic_words("say whether the provisioning policy changed for restructured accounts")
        self.assertFalse(self.p.judge_narrative(topic, "Provisioning for restructured loans is partly adequate.")[0])
        self.assertTrue(self.p.judge_narrative(topic, "The provisioning policy for restructured accounts has not changed.")[0])


if __name__ == "__main__":
    unittest.main()
