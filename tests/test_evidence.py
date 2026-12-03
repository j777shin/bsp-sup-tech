import unittest

from app.backend.core import DomainError, Store, digest
from app.backend import evidence


INSTITUTION = {"institution_id": "INS-0007", "name": "Sample Thrift Bank — Review Fixture"}
ACTOR = {"id": "officer", "role": "officer", "institutions": ["INS-0007"]}


def item(**changes):
    return {"documentId": "DOC-TEST", "title": "Synthetic report", "sourceOwner": "Institution reporting", "period": "2026Q3", "receivedDate": "2026-10-15", "version": "1", "content": "Section 1\nPublished NPL 6.8%\nReview required.", **changes}


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        evidence.seed(self.store, {"tables": {"Institution": [INSTITUTION]}})

    def tearDown(self):
        self.store.close()

    def command(self, command, resource_id, payload, actor=None):
        with self.store.transaction():
            return evidence.handle(self.store, actor or ACTOR, command, resource_id, "INS-0007", payload)

    def test_synthetic_document_has_inspectable_lines_and_hash(self):
        document = self.store.get("EvidenceDocument", "EVDOC-INS-0007")
        version = self.store.get("EvidenceVersion", document["currentVersionId"])
        self.assertIn("6.8%", version["content"])
        self.assertIn("+0.7 percentage points", version["content"])
        self.assertEqual(version["hash"], digest(version["content"]))
        self.assertEqual(version["locator"], {"section": "Published indicator observations", "startLine": 3, "endLine": 5})
        cited = "\n".join(version["content"].splitlines()[2:5])
        self.assertIn("NPL ratio", cited)
        self.assertIn("+0.7 percentage points", cited)

    def test_preview_has_row_feedback_and_does_not_write(self):
        before = len(self.store.list("EvidenceDocument"))
        preview = self.command("evidence.preview", "PREVIEW", {"items": [item(), item(contentType="application/pdf")]})
        self.assertEqual(preview["valid"], 1)
        self.assertEqual(preview["rejected"][0]["row"], 2)
        self.assertEqual(preview["rejected"][0]["code"], "UNSUPPORTED_FORMAT")
        self.assertEqual(len(self.store.list("EvidenceDocument")), before)

    def test_commit_rejects_partial_batch(self):
        with self.assertRaises(DomainError) as failure:
            self.command("evidence.import", "IMP-1", {"items": [item(), item(period="2026Q5")]})
        self.assertEqual(failure.exception.code, "IMPORT_REJECTED")
        self.assertIsNone(self.store.get("EvidenceDocument", "DOC-TEST"))

    def test_identical_version_is_idempotent_across_import_batches(self):
        first = self.command("evidence.import", "IMP-1", {"items": [item()]})
        second = self.command("evidence.import", "IMP-2", {"items": [item()]})
        self.assertEqual(first["createdCount"], 1)
        self.assertEqual(second["createdCount"], 0)
        self.assertEqual(first["versionIds"], second["versionIds"])

    def test_conflicting_hash_under_same_version_rolls_back(self):
        self.command("evidence.import", "IMP-1", {"items": [item()]})
        audit_count = self.store.conn.execute("SELECT COUNT(*) FROM audit").fetchone()[0]
        outbox_count = self.store.conn.execute("SELECT COUNT(*) FROM outbox").fetchone()[0]
        with self.assertRaises(DomainError) as failure:
            self.command("evidence.import", "IMP-2", {"items": [item(documentId="DOC-NEW"), item(content="different immutable content")]})
        self.assertEqual(failure.exception.code, "IMMUTABLE_VERSION_CONFLICT")
        self.assertIsNone(self.store.get("EvidenceDocument", "DOC-NEW"))
        self.assertIsNone(self.store.get("EvidenceImportBatch", "IMP-2"))
        self.assertEqual(self.store.conn.execute("SELECT COUNT(*) FROM audit").fetchone()[0], audit_count)
        self.assertEqual(self.store.conn.execute("SELECT COUNT(*) FROM outbox").fetchone()[0], outbox_count)

    def test_correction_preserves_original_and_flags_affected_work(self):
        self.store.create("AssessmentVersion", "APPROVED-1", "INS-0007", {"evidenceVersionIds": ["EVDV-INS-0007-1"]}, immutable=True)
        original = self.store.get("EvidenceVersion", "EVDV-INS-0007-1")
        result = self.command("evidence.correct", "EVDOC-INS-0007", {"version": "2", "content": "Corrected source text", "reason": "Reporting team corrected the source."})
        self.assertEqual(self.store.get("EvidenceVersion", original["id"]), original)
        self.assertNotEqual(result["version"]["id"], original["id"])
        self.assertEqual(self.store.list("CorrectionNotice")[0]["affectedWork"], [{"kind": "AssessmentVersion", "id": "APPROVED-1"}])
        self.assertEqual(self.store.conn.execute("SELECT COUNT(*) FROM outbox WHERE kind='evidence.corrected'").fetchone()[0], 1)
        with self.assertRaises(DomainError) as failure:
            self.store.save("EvidenceVersion", original["id"], {"content": "tampered"})
        self.assertEqual(failure.exception.code, "IMMUTABLE_RESOURCE")

    def test_unsupported_paths_and_authority_are_rejected(self):
        for bad in (item(filePath="/etc/passwd"), item(documentId="../../etc/passwd"), item(actor="reviewer"), item(scope="group")):
            result = self.command("evidence.preview", "PREVIEW", {"items": [bad]})
            self.assertEqual(result["valid"], 0)
            self.assertEqual(len(result["rejected"]), 1)

    def test_size_limits_apply_before_content_storage(self):
        result = self.command("evidence.preview", "PREVIEW", {"items": [item(content="x" * 100_001)]})
        self.assertEqual(result["rejected"][0]["code"], "CONTENT_TOO_LARGE")
        with self.assertRaises(DomainError):
            self.command("evidence.preview", "PREVIEW", {"items": [item()] * 51})

    def test_reviewer_cannot_import_or_preview(self):
        for command in ("evidence.preview", "evidence.import"):
            with self.assertRaises(DomainError) as failure:
                self.command(command, "IMP-1", {"items": [item()]}, {"id": "reviewer", "role": "reviewer"})
            self.assertEqual(failure.exception.status, 403)

    def test_new_version_requires_document_concurrency_contract(self):
        self.command("evidence.import", "IMP-1", {"items": [item()]})
        with self.assertRaises(DomainError) as failure:
            self.command("evidence.import", "IMP-2", {"items": [item(version="2", content="Corrected content")]})
        self.assertEqual(failure.exception.code, "CORRECTION_REQUIRED")
        self.assertEqual(len([v for v in self.store.list("EvidenceVersion") if v["documentId"] == "DOC-TEST"]), 1)

    def test_script_text_remains_plain_evidence(self):
        source = '<script>alert("untrusted source")</script>'
        result = self.command("evidence.import", "IMP-1", {"items": [item(content=source)]})
        version = self.store.get("EvidenceVersion", result["versionIds"][0])
        self.assertEqual(version["contentType"], "text/plain")
        self.assertEqual(version["content"], source)


if __name__ == "__main__":
    unittest.main()
