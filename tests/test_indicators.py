import json
import pathlib
import tempfile
import unittest

from app.backend.core import DomainError, Store
from app.backend import indicators


INSTITUTION = {"institution_id": "INS-0007", "name": "Sample Thrift Bank — Review Fixture", "sub_sector": "II", "group_id": None, "peer_group_id": "PGR-THRIFT"}
ACTOR = {"id": "officer", "role": "officer", "institutions": ["INS-0007"]}


def fixture():
    data = json.loads((pathlib.Path(__file__).resolve().parents[1] / "synthetic/output/dsp_synthetic_data.json").read_text())
    return {"tables": {"Institution": [INSTITUTION], "IndicatorDefinition": [r for r in data["tables"]["IndicatorDefinition"] if r["code"] == "NPL_RATIO"], "ThresholdRule": [r for r in data["tables"]["ThresholdRule"] if "NPL_RATIO" in r["indicator_id"]], "IndicatorValue": [r for r in data["tables"]["IndicatorValue"] if r["institution_id"] == "INS-0007" and "NPL_RATIO" in r["indicator_id"]]}}


def item(**changes):
    return {"indicatorCode": "NPL_RATIO", "period": "2026Q4", "value": "0.07", "source": "Synthetic manual source", "qualityStatus": "published", **changes}


class IndicatorTests(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        indicators.seed(self.store, fixture())

    def tearDown(self):
        self.store.close()

    def command(self, command, resource_id, payload):
        with self.store.transaction():
            return indicators.handle(self.store, ACTOR, command, resource_id, "INS-0007", payload)

    def test_exact_decimal_fixture_and_percentage_points(self):
        result = indicators.change("0.068", "0.061")
        self.assertEqual(result["change"], "0.007")
        self.assertEqual(result["percentagePointChange"], "0.7")
        self.assertEqual(indicators.ratio("68", "1000")["value"], "0.068")
        current = self.store.get("Observation", "OBS-INS-0007-NPL_RATIO-2026Q3")
        self.assertEqual(current["value"], "0.068")
        result = [e for e in self.store.list("Evaluation") if e["observationId"] == current["id"]][0]
        self.assertEqual(result["percentagePointChange"], "0.7")
        self.assertEqual(result["ruleVersionId"], "THR-NPL_RATIO-SS2-v1")

    def test_zero_and_missing_denominator_are_unavailable(self):
        self.assertEqual(indicators.ratio("2", "0")["qualityReason"], "ZERO_DENOMINATOR")
        self.assertIsNone(indicators.ratio("2", "0")["value"])
        self.assertEqual(indicators.ratio(None, "10")["qualityReason"], "MISSING_INPUT")
        result = self.command("indicators.import", "IMP-1", {"items": [item(value=None, numerator="0", denominator="0")]})
        obs = self.store.get("Observation", result["observationIds"][0])
        evaluation = [e for e in self.store.list("Evaluation") if e["observationId"] == obs["id"]][0]
        self.assertEqual(evaluation["status"], "DATA_UNAVAILABLE")
        self.assertEqual(evaluation["qualityReason"], "ZERO_DENOMINATOR")

    def test_published_source_value_preferred_over_derived_inputs(self):
        result = self.command("indicators.import", "IMP-1", {"items": [item(value="0.068", numerator="1", denominator="0")]})
        obs = self.store.get("Observation", result["observationIds"][0])
        self.assertEqual(obs["value"], "0.068")
        self.assertEqual(obs["qualityStatus"], "published")

    def test_scope_precedence_and_ambiguity(self):
        observation = self.store.get("Observation", "OBS-INS-0007-NPL_RATIO-2026Q3")
        rules = self.store.list("RuleVersion")
        rule, error = indicators.select_rule(rules, observation, INSTITUTION)
        self.assertEqual(rule["scope"], "sub_sector")
        self.assertIsNone(error)
        duplicate = {**rule, "id": "OTHER-SAME-SCOPE"}
        self.assertEqual(indicators.select_rule(rules + [duplicate], observation, INSTITUTION)[1], "AMBIGUOUS_RULE")
        peer = {**rule, "id": "PEER-SCOPE", "scope": "peer_group", "scopeValue": "PGR-THRIFT"}
        self.assertEqual(indicators.select_rule(rules + [peer], observation, INSTITUTION)[1], "AMBIGUOUS_RULE")
        specific = {**rule, "id": "INSTITUTION-SCOPE", "scope": "institution", "scopeValue": "INS-0007"}
        self.assertEqual(indicators.select_rule(rules + [peer, specific], observation, INSTITUTION)[0]["id"], "INSTITUTION-SCOPE")

    def test_effective_dates_and_period_are_half_open(self):
        self.assertEqual(indicators.period_bounds("2026Q3"), ("2026-07-01", "2026-10-01"))
        result = self.command("indicators.preview", "PREVIEW", {"items": [item(period="2026Q3", observationDate="2026-10-01")]})
        self.assertEqual(result["rejected"][0]["code"], "PERIOD_MISMATCH")
        observation = self.store.get("Observation", "OBS-INS-0007-NPL_RATIO-2026Q3")
        rule = {**self.store.get("RuleVersion", "THR-NPL_RATIO-SS2-v1"), "effectiveTo": "2026-09-30"}
        self.assertEqual(indicators.select_rule([rule], observation, INSTITUTION)[1], "NO_RULE")

    def test_preview_reports_binary_float_units_scope_and_bad_period(self):
        result = self.command("indicators.preview", "PREVIEW", {"items": [item(value=0.068), item(unit="PHP"), item(institutionId="INS-0001"), item(period="2026Q0")]})
        self.assertEqual(result["valid"], 0)
        self.assertEqual([r["code"] for r in result["rejected"]], ["DECIMAL_STRING_REQUIRED", "UNIT_MISMATCH", "SCOPE_MISMATCH", "INVALID_PERIOD"])

    def test_same_observation_is_idempotent_and_conflicting_hash_is_rejected(self):
        first = self.command("indicators.import", "IMP-1", {"items": [item(id="OBS-MANUAL")]})
        second = self.command("indicators.import", "IMP-2", {"items": [item(id="OBS-MANUAL")]})
        self.assertEqual((first["createdCount"], second["createdCount"]), (1, 0))
        with self.assertRaises(DomainError) as failure:
            self.command("indicators.import", "IMP-3", {"items": [item(id="OBS-MANUAL", value="0.09")]})
        self.assertEqual(failure.exception.code, "IMMUTABLE_VERSION_CONFLICT")
        self.assertIsNone(self.store.get("IndicatorImportBatch", "IMP-3"))

    def test_import_failure_rolls_back_observation_evaluation_audit_and_outbox(self):
        self.command("indicators.import", "IMP-1", {"items": [item(id="OBS-EXISTING")]})
        audit_before = self.store.conn.execute("SELECT COUNT(*) FROM audit").fetchone()[0]
        outbox_before = self.store.conn.execute("SELECT COUNT(*) FROM outbox").fetchone()[0]
        evaluations_before = len(self.store.list("Evaluation"))
        with self.assertRaises(DomainError):
            self.command("indicators.import", "IMP-2", {"items": [item(id="OBS-ROLLBACK"), item(id="OBS-EXISTING", value="0.099")]})
        self.assertIsNone(self.store.get("Observation", "OBS-ROLLBACK"))
        self.assertEqual(len(self.store.list("Evaluation")), evaluations_before)
        self.assertEqual(self.store.conn.execute("SELECT COUNT(*) FROM audit").fetchone()[0], audit_before)
        self.assertEqual(self.store.conn.execute("SELECT COUNT(*) FROM outbox").fetchone()[0], outbox_before)

    def test_immutable_observation_survives_backend_reopen(self):
        with tempfile.TemporaryDirectory() as directory:
            path = str(pathlib.Path(directory) / "test.sqlite3")
            store = Store(path)
            indicators.seed(store, fixture())
            obs = store.get("Observation", "OBS-INS-0007-NPL_RATIO-2026Q3")
            with self.assertRaises(DomainError):
                store.save("Observation", obs["id"], {"value": "0"})
            store.close()
            reopened = Store(path)
            self.assertEqual(reopened.get("Observation", obs["id"]), obs)
            reopened.close()

    def test_rule_publication_preserves_history_and_is_institution_scoped(self):
        policy = next(p for p in self.store.list("RulePolicy", "INS-0007") if p["scope"] == "sub_sector")
        original_rule = self.store.get("RuleVersion", policy["currentVersionId"])
        old_evaluations = self.store.list("Evaluation")
        with self.store.transaction():
            result = indicators.handle(self.store, {"id": "reviewer", "role": "reviewer"}, "rule.publish", policy["id"], "INS-0007", {"watchValue": "0.075", "breachValue": "0.08", "effectiveFrom": "2026-12-14", "reason": "Illustrative changed appetite pending BSP validation"})
        self.assertEqual(self.store.get("RuleVersion", original_rule["id"]), original_rule)
        self.assertEqual(self.store.list("Evaluation"), old_evaluations)
        self.assertEqual(result["policy"]["revision"], policy["revision"] + 1)
        self.assertTrue(result["version"]["awaitingBspValidation"])
        imported = self.command("indicators.import", "IMP-NEW", {"items": [item()]})
        evaluation = next(e for e in self.store.list("Evaluation") if e["observationId"] == imported["observationIds"][0])
        self.assertEqual(evaluation["status"], "within_range")
        self.assertEqual(evaluation["ruleVersionId"], result["version"]["id"])
        observation = self.store.get("Observation", imported["observationIds"][0])
        other_institution = {**INSTITUTION, "institution_id": "INS-OTHER"}
        selected, error = indicators.select_rule(self.store.list("RuleVersion"), observation, other_institution)
        self.assertEqual(selected["id"], original_rule["id"])
        self.assertIsNone(error)

    def test_same_day_rule_successors_resolve_by_explicit_chain(self):
        policy = next(p for p in self.store.list("RulePolicy", "INS-0007") if p["scope"] == "sub_sector")
        reviewer = {"id": "reviewer", "role": "reviewer"}
        for threshold in ("0.07", "0.08"):
            with self.store.transaction():
                result = indicators.handle(self.store, reviewer, "rule.publish", policy["id"], "INS-0007", {"watchValue": threshold, "breachValue": "0.09", "effectiveFrom": "2026-09-30", "reason": "Reviewed demonstration change"})
        observation = self.store.get("Observation", "OBS-INS-0007-NPL_RATIO-2026Q3")
        selected, error = indicators.select_rule(self.store.list("RuleVersion"), observation, INSTITUTION)
        self.assertIsNone(error)
        self.assertEqual(selected["id"], result["version"]["id"])
        self.assertEqual(selected["watchValue"], "0.08")
        before_effective = {**observation, "observationDate": "2026-09-29"}
        selected, error = indicators.select_rule(self.store.list("RuleVersion"), before_effective, INSTITUTION)
        self.assertEqual(selected["id"], "THR-NPL_RATIO-SS2-v1")

    def test_rule_publication_requires_reviewer_and_valid_direction(self):
        policy = next(p for p in self.store.list("RulePolicy", "INS-0007") if p["scope"] == "sub_sector")
        payload = {"watchValue": "0.08", "breachValue": "0.07", "effectiveFrom": "2026-12-14", "reason": "Invalid threshold ordering"}
        with self.assertRaises(DomainError) as failure:
            self.command("rule.publish", policy["id"], payload)
        self.assertEqual(failure.exception.status, 403)
        with self.assertRaises(DomainError) as failure:
            with self.store.transaction():
                indicators.handle(self.store, {"id": "reviewer", "role": "reviewer"}, "rule.publish", policy["id"], "INS-0007", payload)
        self.assertEqual(failure.exception.code, "INVALID_THRESHOLDS")
        self.assertEqual(self.store.get("RulePolicy", policy["id"]), policy)

    def test_draft_future_definition_does_not_replace_active_published_definition(self):
        current = self.store.get("Observation", "OBS-INS-0007-NPL_RATIO-2026Q3")
        self.assertEqual(current["definitionId"], "IND-NPL_RATIO-v1")
        self.assertEqual(indicators._definition(self.store, "NPL_RATIO", "2027-01-01")["id"], "IND-NPL_RATIO-v1")
        future = self.store.get("IndicatorDefinition", "IND-NPL_RATIO-v2")
        self.assertEqual(future["sourceStatus"], "draft")
        self.assertIn("overlap", future["businessValidation"])

    def test_rule_variants_and_formula_question_remain_distinct(self):
        ids = {r["id"] for r in self.store.list("RuleVersion")}
        self.assertTrue({"THR-NPL_RATIO-ALL-v1", "THR-NPL_RATIO-SS1-v1", "THR-NPL_RATIO-SS2-v1", "THR-NPL_RATIO-SS3-v1"} <= ids)
        definition = self.store.list("IndicatorDefinition")[0]
        self.assertIn("overlap", definition["businessValidation"])
        self.assertIn("BSP confirmation", definition["businessValidation"])


if __name__ == "__main__":
    unittest.main()
