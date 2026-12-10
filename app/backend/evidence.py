"""Controlled text evidence ingestion. Documents are mutable; cited versions are not."""
import datetime as dt
from decimal import Decimal
import re

from .core import DomainError, digest, require, uid, utc_now

MAX_CONTENT_BYTES = 100_000
MAX_BATCH_ITEMS = 50
MAX_BATCH_BYTES = 256_000
QUALITY = {"verified", "unverified", "incomplete", "superseded"}
IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,99}$")
PERIOD = re.compile(r"^20\d{2}Q[1-4]$")


def _officer(actor):
    require(actor["role"] == "officer", 403, "FORBIDDEN", "Evidence import requires an officer.")


def _normalize(item, institution_id, index):
    require(isinstance(item, dict), 422, "INVALID_ITEM", "Each item must be an object.")
    permitted = {"documentId", "title", "sourceOwner", "scope", "period", "receivedDate", "version", "content", "qualityStatus", "contentType", "institutionId"}
    require(not (set(item) - permitted), 422, "UNSUPPORTED_FIELD", "Unsupported evidence field; storage paths and authority are server owned.")
    require(item.get("institutionId", institution_id) == institution_id, 422, "SCOPE_MISMATCH", "Evidence belongs to the selected institution.")
    out = {}
    for field in ("title", "sourceOwner", "period", "receivedDate", "version", "content"):
        require(isinstance(item.get(field), str) and item[field].strip(), 422, "MISSING_FIELD", f"{field} is required.")
        out[field] = item[field] if field == "content" else item[field].strip()
    require(len(out["title"]) <= 240 and len(out["sourceOwner"]) <= 120, 422, "FIELD_TOO_LONG", "Title or source owner is too long.")
    require(PERIOD.fullmatch(out["period"]) is not None, 422, "INVALID_PERIOD", "Use a reporting period such as 2026Q3.")
    require(len(out["content"].encode("utf-8")) <= MAX_CONTENT_BYTES, 422, "CONTENT_TOO_LARGE", "Evidence text exceeds 100 KB.")
    require("\x00" not in out["content"], 422, "INVALID_CONTENT", "Null bytes are unsupported.")
    require(IDENTIFIER.fullmatch(out["version"]) is not None, 422, "INVALID_VERSION", "Version must be a short identifier.")
    try:
        dt.date.fromisoformat(out["receivedDate"])
    except ValueError:
        raise DomainError(422, "INVALID_DATE", "receivedDate must be a calendar date.")
    out["qualityStatus"] = item.get("qualityStatus", "unverified")
    require(isinstance(out["qualityStatus"], str) and out["qualityStatus"] in QUALITY, 422, "INVALID_QUALITY", "Unsupported quality status.")
    require(item.get("contentType", "text/plain") == "text/plain", 422, "UNSUPPORTED_FORMAT", "Only UTF-8 plain text is supported. Convert the source to text and retain the original outside this demo.")
    out["contentType"] = "text/plain"
    require(item.get("scope", "institution") == "institution", 422, "INVALID_SCOPE", "Evidence imports support institution scope.")
    out["scope"] = "institution"
    if item.get("documentId"):
        require(isinstance(item["documentId"], str) and IDENTIFIER.fullmatch(item["documentId"]) is not None, 422, "INVALID_DOCUMENT_ID", "Invalid document identifier.")
    out["documentId"] = item.get("documentId") or "EVDOC-" + digest([institution_id, out["sourceOwner"], out["title"]])[:20]
    out["hash"] = digest(out["content"])
    return out


def preview(payload, institution_id):
    require(isinstance(payload, dict) and isinstance(payload.get("items"), list), 422, "INVALID_IMPORT", "Supply an items array.")
    require(0 < len(payload["items"]) <= MAX_BATCH_ITEMS, 422, "IMPORT_SIZE", "Import between 1 and 50 items.")
    require(len(str(payload).encode("utf-8")) <= MAX_BATCH_BYTES, 422, "IMPORT_SIZE", "Import exceeds 256 KB.")
    accepted, rejected = [], []
    for index, item in enumerate(payload["items"]):
        try:
            accepted.append({"row": index + 1, **_normalize(item, institution_id, index)})
        except DomainError as error:
            rejected.append({"row": index + 1, "code": error.code, "message": str(error)})
    return {"valid": len(accepted), "rejected": rejected, "items": accepted, "requiresCommit": True}


def _references(value, target):
    if isinstance(value, dict):
        return any(_references(v, target) for v in value.values())
    if isinstance(value, list):
        return any(_references(v, target) for v in value)
    return value == target


def assert_current_inputs(store, version, seen=None):
    """Validate server-owned derived-evidence dependencies without rewriting history."""
    seen = set() if seen is None else seen
    require(version and version['id'] not in seen and len(seen) < 20, 409, 'SOURCE_CORRECTED', 'Derived evidence has an unavailable or circular input manifest.')
    seen = seen | {version['id']}
    for frozen in version.get('provenance', {}).get('inputs', []):
        source = store.get('EvidenceVersion', frozen['versionId'])
        document = store.get('EvidenceDocument', frozen['documentId'])
        require(source and document and source['institutionId'] == version['institutionId'] == document['institutionId']
                and source['documentId'] == frozen['documentId'] and digest(source['content']) == frozen['contentHash']
                and document['currentVersionId'] == source['id'], 409, 'SOURCE_CORRECTED',
                'An analytical output input was corrected. Inspect the correction and run the analysis again; historical decisions remain preserved.')
        assert_current_inputs(store, source, seen)


def _write_version(store, actor, institution_id, item, version_id=None, correction=False, locator=None):
    document_id = item["documentId"]
    existing_document = store.get("EvidenceDocument", document_id)
    require(not existing_document or existing_document["institutionId"] == institution_id, 422, "SCOPE_MISMATCH", "Document belongs to another institution.")
    versions = [v for v in store.list("EvidenceVersion", institution_id) if v["documentId"] == document_id and v["version"] == item["version"]]
    if versions:
        require(versions[0]["hash"] == item["hash"], 409, "IMMUTABLE_VERSION_CONFLICT", "This evidence version already has different content. Supply a successor version.")
        return versions[0], False
    require(not existing_document or correction, 409, "CORRECTION_REQUIRED", "Create a successor through evidence.correct using the current document revision.")
    version_id = version_id or "EVDV-" + digest([document_id, item["version"]])[:24]
    lines = item["content"].splitlines()
    content = {k: v for k, v in item.items() if k != "row"}
    content.update({"contentHash": item["hash"], "locator": locator or {"section": "Full document", "startLine": 1, "endLine": max(1, len(lines))}, "createdAt": utc_now(), "createdBy": actor["id"]})
    version = store.create("EvidenceVersion", version_id, institution_id, content, immutable=True)
    metadata = {k: item[k] for k in ("title", "sourceOwner", "scope", "period", "receivedDate", "qualityStatus")}
    metadata.update({"currentVersionId": version_id, "recordsCustodian": "Local synthetic evidence repository", "contentType": "text/plain"})
    if existing_document:
        previous = existing_document["currentVersionId"]
        store.save("EvidenceDocument", document_id, metadata)
        notice_id = "CORR-" + digest([previous, version_id])[:24]
        affected = []
        refs = {previous}
        versions = store.list('EvidenceVersion', institution_id)
        for _ in range(len(versions)):
            derived = {v['id'] for v in versions if any(_references(v.get('provenance', {}), ref) for ref in refs)}
            if derived <= refs: break
            refs.update(derived)
        for kind in ("EvidenceVersion", "CapabilityRun", "AnalyticalCapture", "AnalyticalExplanation", "AnalyticalExplanationManifest", "AnalyticalExplanationVersion", "AnalyticalNote", "SupervisoryTaskNote", "ReplyReview", "ReplyResponseDraft", "ReplyResponseDecision", "NBFIFollowupDraft", "NBFIFollowupReview", "CommunicationArtifact", "AssessmentVersion", "AssessmentDraft", "FindingVersion", "Response", "ClosureDecision", "Commitment", "HandbackVersion", "AssistantManifest", "AssistantProposalVersion", "Action"):
            for resource in store.list(kind, institution_id):
                if kind == 'EvidenceVersion' and resource['id'] == previous:
                    continue  # The corrected source is the notice basis, not affected work.
                if any(_references(resource, ref) for ref in refs):
                    affected.append({"kind": kind, "id": resource["id"]})
        store.create("CorrectionNotice", notice_id, institution_id, {"documentId": document_id, "previousVersionId": previous, "successorVersionId": version_id, "affectedWork": affected, "status": "review_required", "reason": item.get("reason", "A corrected source version was imported."), "createdAt": utc_now()}, immutable=True)
        store.outbox("evidence.corrected", notice_id, institution_id, {"previousVersionId": previous, "successorVersionId": version_id, "affectedWork": affected})
    else:
        store.create("EvidenceDocument", document_id, institution_id, metadata)
    store.audit(actor, "evidence.import", "EvidenceVersion", version_id, institution_id, details={"documentId": document_id, "hash": item["hash"]})
    store.outbox("evidence.version_imported", version_id, institution_id, {"documentId": document_id, "versionId": version_id, "hash": item["hash"]})
    return version, True


def seed(store, fixture):
    actor = {"id": "synthetic-seed", "role": "officer"}
    for institution in fixture["tables"]["Institution"]:
        iid = institution["institution_id"]
        if store.get("EvidenceDocument", "EVDOC-" + iid):
            continue
        source_values = sorted([v for v in fixture["tables"].get("IndicatorValue", []) if v["institution_id"] == iid and "NPL_RATIO" in v["indicator_id"]], key=lambda v: v["reference_period"])[-2:]
        current = Decimal(str(source_values[-1]["value"])) if source_values else Decimal("0.068")
        prior = Decimal(str(source_values[-2]["value"])) if len(source_values) > 1 else Decimal("0.061")
        if iid == "INS-0007":
            current, prior = Decimal("0.068"), Decimal("0.061")
        current_text, prior_text = format(current * 100, ".1f"), format(prior * 100, ".1f")
        change_text = format((current - prior) * 100, "+.1f")
        item = _normalize({"documentId": "EVDOC-" + iid, "title": "Quarterly credit quality review — synthetic source", "sourceOwner": "Synthetic institution reporting team", "period": "2026Q3", "receivedDate": "2026-10-15", "version": "1", "qualityStatus": "verified", "content": "SYNTHETIC EVIDENCE — no real institution data\nInstitution: " + institution["name"] + "\nSection 1. Published indicator observations\nNPL ratio: " + current_text + "% for Q3 2026; previous period: " + prior_text + "%.\nChange: " + change_text + " percentage points. Values are demonstration fixtures.\nSection 2. Credit file review\nThree sampled files require updated collateral documentation.\nThe institution's completion claim requires supervisory verification.\nSection 3. Limits and ownership\nSource ownership: institution reporting team. Supervisory judgment remains with the officer.\nThresholds, authority and deadlines require BSP validation."}, iid, 0)
        _write_version(store, actor, iid, item, "EVDV-" + iid + "-1", locator={"section": "Published indicator observations", "startLine": 3, "endLine": 5})


def handle(store, actor, command, resource_id, institution_id, payload):
    if command not in {"evidence.preview", "evidence.import", "evidence.correct"}:
        return None
    _officer(actor)
    if command == "evidence.preview":
        return preview(payload, institution_id)
    if command == "evidence.correct":
        document = store.get("EvidenceDocument", resource_id)
        require(document is not None and document["institutionId"] == institution_id, 404, "NOT_FOUND", "Evidence document was not found.")
        require(isinstance(payload.get("reason"), str) and payload["reason"].strip(), 422, "REASON_REQUIRED", "Explain why the source is being corrected.")
        incoming = {k: v for k, v in payload.items() if k != "reason"}
        incoming = {"title": document["title"], "sourceOwner": document["sourceOwner"], "period": document["period"], "receivedDate": document["receivedDate"], **incoming, "documentId": resource_id}
        item = _normalize(incoming, institution_id, 0)
        item["reason"] = payload["reason"]
        require(item["version"] != store.get("EvidenceVersion", document["currentVersionId"])["version"], 409, "SUCCESSOR_REQUIRED", "A correction must create a successor version.")
        result, created = _write_version(store, actor, institution_id, item, correction=True)
        return {"version": result, "created": created}
    result = preview(payload, institution_id)
    require(not result["rejected"], 422, "IMPORT_REJECTED", "Correct rejected records before committing the import.")
    written, created = [], 0
    for item in result["items"]:
        version, is_new = _write_version(store, actor, institution_id, item)
        written.append(version["id"])
        created += int(is_new)
    batch = store.create("EvidenceImportBatch", resource_id, institution_id, {"versionIds": written, "createdCount": created, "importedBy": actor["id"], "importedAt": utc_now(), "rejected": []}, immutable=True)
    store.audit(actor, "evidence.import.commit", "EvidenceImportBatch", resource_id, institution_id, details={"createdCount": created, "versionIds": written})
    store.outbox("evidence.import_committed", resource_id, institution_id, {"batchId": resource_id, "versionIds": written, "createdCount": created})
    return batch
