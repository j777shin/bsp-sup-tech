"""Decimal observations, versioned scoped rules, and reproducible evaluations.

This module does not calculate supervisory ratings or approve institutional actions.
"""
import datetime as dt
from decimal import Decimal, InvalidOperation, localcontext
import re

from .core import DomainError, digest, require, utc_now
from .indicator_views import compare_observation

PERIOD = re.compile(r"^(20\d{2})Q([1-4])$")
MAX_ITEMS = 100
SCOPE_RANK = {"all": 0, "sub_sector": 1, "group": 1, "peer_group": 1, "institution": 2}


def decimal(value, field="value"):
    require(isinstance(value, str), 422, "DECIMAL_STRING_REQUIRED", f"{field} must be a decimal string, not a binary floating point number.")
    require(len(value) <= 60, 422, "INVALID_DECIMAL", f"{field} is too long.")
    try:
        result = Decimal(value)
    except InvalidOperation:
        raise DomainError(422, "INVALID_DECIMAL", f"{field} is not a decimal.")
    require(result.is_finite() and result.adjusted() <= 24 and result.as_tuple().exponent >= -24, 422, "INVALID_DECIMAL", f"{field} is outside the supported decimal precision.")
    return result


def decimal_text(value):
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def ratio(numerator, denominator):
    if numerator is None or denominator is None:
        return {"value": None, "qualityStatus": "missing", "qualityReason": "MISSING_INPUT"}
    n, d = decimal(numerator, "numerator"), decimal(denominator, "denominator")
    if d == 0:
        return {"value": None, "qualityStatus": "missing", "qualityReason": "ZERO_DENOMINATOR"}
    with localcontext() as context:
        context.prec = 40
        result = n / d
        # Derived repeating ratios have a declared 18-decimal calculation precision.
        if result.as_tuple().exponent < -18:
            result = result.quantize(Decimal("0.000000000000000001"))
    return {"value": decimal_text(result), "qualityStatus": "derived", "qualityReason": None}


def change(current, previous):
    if current is None or previous is None:
        return {"change": None, "percentagePointChange": None, "qualityReason": "MISSING_COMPARISON"}
    difference = decimal(current) - decimal(previous)
    return {"change": decimal_text(difference), "percentagePointChange": decimal_text(difference * 100), "qualityReason": None}


def period_bounds(period):
    match = PERIOD.fullmatch(period) if isinstance(period, str) else None
    require(match is not None, 422, "INVALID_PERIOD", "Use a quarter such as 2026Q3.")
    year, quarter = map(int, match.groups())
    start = dt.date(year, 1 + (quarter - 1) * 3, 1)
    end = dt.date(year + 1, 1, 1) if quarter == 4 else dt.date(year, 1 + quarter * 3, 1)
    return start.isoformat(), end.isoformat()


def date_period(date):
    parsed = dt.date.fromisoformat(date[:10])
    return f"{parsed.year}Q{(parsed.month - 1) // 3 + 1}"


def select_rule(rules, observation, institution):
    """All < sub-sector/group/peer-group < institution. Equal maxima are ambiguous."""
    applicable = []
    as_of = observation.get("observationDate") or (dt.date.fromisoformat(observation["periodEnd"]) - dt.timedelta(days=1)).isoformat()
    # Local successor rules shadow their predecessor from their effective date.
    # Immutable evaluations keep their original ruleVersionId even after publication.
    scoped_rules = [r for r in rules if r.get("institutionId") in (None, institution["institution_id"])]
    superseded = {r["supersedesRuleVersionId"] for r in scoped_rules if r.get("supersedesRuleVersionId") and r.get("effectiveFrom", "0001-01-01") <= as_of}
    for rule in scoped_rules:
        if rule["id"] in superseded:
            continue
        if rule["indicatorCode"] != observation["indicatorCode"] or rule.get("status") not in {"approved", "demonstration"}:
            continue
        if rule.get("effectiveFrom", "0001-01-01") > as_of or (rule.get("effectiveTo") and as_of >= rule["effectiveTo"]):
            continue
        scope, value = rule.get("scope", "all"), rule.get("scopeValue")
        match = scope == "all" or (scope == "institution" and value == institution["institution_id"]) or (scope == "sub_sector" and value == institution.get("sub_sector")) or (scope == "group" and value == institution.get("group_id")) or (scope == "peer_group" and value == institution.get("peer_group_id"))
        if match:
            applicable.append(rule)
    if not applicable:
        return None, "NO_RULE"
    rank = max(SCOPE_RANK.get(r["scope"], -1) for r in applicable)
    highest = [r for r in applicable if SCOPE_RANK.get(r["scope"], -1) == rank]
    if len(highest) != 1:
        return None, "AMBIGUOUS_RULE"
    return highest[0], None


def evaluate(observation, definition, rules, institution, previous=None):
    rule, rule_error = select_rule(rules, observation, institution)
    result = {"observationId": observation["id"], "indicatorCode": observation["indicatorCode"], "period": observation["period"], "value": observation["value"], "unit": observation["unit"], "ruleVersionId": rule["id"] if rule else None, "qualityStatus": observation["qualityStatus"], "qualityReason": observation.get("qualityReason"), "evaluatedAt": utc_now(), "ruleSelectionDate": observation["observationDate"], "definitionId": definition["id"], "demonstrationPolicy": True}
    if observation["value"] is None or observation["qualityStatus"] in {"missing", "invalid"}:
        result["status"] = "DATA_UNAVAILABLE"
        result["qualityReason"] = observation.get("qualityReason") or "MISSING_VALUE"
    elif rule_error:
        result["status"] = rule_error
        result["qualityReason"] = rule_error
    else:
        value, watch, breach = decimal(observation["value"]), decimal(rule["watchValue"]), decimal(rule["breachValue"])
        lower = definition["direction"] == "lower_is_worse"
        result["status"] = "breach" if (value <= breach if lower else value >= breach) else "watch" if (value <= watch if lower else value >= watch) else "within_range"
        result.update({"watchValue": rule["watchValue"], "breachValue": rule["breachValue"]})
    comparison = change(observation["value"], previous["value"] if previous else None)
    result.update({"change": comparison["change"], "percentagePointChange": comparison["percentagePointChange"] if observation["unit"] in {"%", "pp"} else None, "changeUnit": "pp" if observation["unit"] in {"%", "pp"} else observation["unit"], "comparisonQualityReason": comparison["qualityReason"]})
    return result


def _definition(store, code, as_of="9999-12-31"):
    candidates = [r for r in store.list("IndicatorDefinition") if r["code"] == code and r.get("sourceStatus", "approved") == "approved" and r.get("effectiveFrom", "0001-01-01") <= as_of and (not r.get("effectiveTo") or as_of < r["effectiveTo"])]
    require(bool(candidates), 422, "UNKNOWN_INDICATOR", "Unknown indicator definition.")
    # Observation and evaluation bind to this exact version, independently of later definitions.
    return max(candidates, key=lambda r: r.get("version", 1))


def _normalize(store, item, institution_id, institutions):
    require(isinstance(item, dict), 422, "INVALID_ITEM", "Each observation must be an object.")
    allowed = {"id", "indicatorCode", "institutionId", "groupId", "period", "value", "unit", "source", "qualityStatus", "qualityReason", "numerator", "denominator", "aggregation", "observationDate"}
    require(not (set(item) - allowed), 422, "UNSUPPORTED_FIELD", "Unsupported observation field.")
    require(item.get("institutionId", institution_id) == institution_id, 422, "SCOPE_MISMATCH", "Observation belongs to another institution.")
    require(institution_id in institutions, 422, "UNKNOWN_INSTITUTION", "Unknown institution.")
    start, end = period_bounds(item.get("period"))
    definition_date = item.get("observationDate") or (dt.date.fromisoformat(end) - dt.timedelta(days=1)).isoformat()
    require(isinstance(definition_date, str), 422, "INVALID_DATE", "observationDate must be a calendar date.")
    definition = _definition(store, item.get("indicatorCode"), definition_date)
    require(item.get("unit", definition["unit"]) == definition["unit"], 422, "UNIT_MISMATCH", "Observation units must match the indicator definition.")
    source = item.get("source")
    require(isinstance(source, str) and 0 < len(source.strip()) <= 160, 422, "SOURCE_REQUIRED", "A source owner/system is required.")
    quality = item.get("qualityStatus", "unverified")
    require(isinstance(quality, str) and quality in {"published", "verified", "unverified", "derived", "missing", "invalid", "incomplete"}, 422, "INVALID_QUALITY", "Unsupported quality status.")
    value, reason = item.get("value"), item.get("qualityReason")
    if value is not None:
        value = decimal_text(decimal(value))
    elif "numerator" in item or "denominator" in item:
        computed = ratio(item.get("numerator"), item.get("denominator"))
        value, quality, reason = computed["value"], computed["qualityStatus"], computed["qualityReason"]
    else:
        quality, reason = "missing", reason or "MISSING_VALUE"
    if quality in {"missing", "invalid"}:
        value, reason = None, reason or "MISSING_VALUE"
    observation_date = item.get("observationDate") or (dt.date.fromisoformat(end) - dt.timedelta(days=1)).isoformat()
    require(isinstance(observation_date, str) and start <= observation_date < end, 422, "PERIOD_MISMATCH", "Observation date must fall inside its half-open reporting period.")
    try:
        dt.date.fromisoformat(observation_date)
    except ValueError:
        raise DomainError(422, "INVALID_DATE", "observationDate must be a calendar date.")
    aggregation = item.get("aggregation", "individual")
    require(isinstance(aggregation, str) and aggregation in {"individual", "consolidated"}, 422, "INVALID_AGGREGATION", "Use individual or consolidated aggregation.")
    group_id = item.get("groupId")
    require(not group_id or group_id == institutions[institution_id].get("group_id"), 422, "SCOPE_MISMATCH", "Group must be the institution's recorded financial group.")
    normalized = {"indicatorCode": definition["code"], "definitionId": definition["id"], "period": item["period"], "periodStart": start, "periodEnd": end, "observationDate": observation_date, "value": value, "unit": definition["unit"], "source": source.strip(), "sourceOwner": definition.get("sourceOwner", "DSA"), "qualityStatus": quality, "qualityReason": reason, "aggregation": aggregation, "groupId": group_id, "calculationPrecision": "18 decimal places for derived repeating ratios", "sourcePreference": "Published source values take precedence over derived inputs."}
    normalized["hash"] = digest(normalized)
    resource_id = item.get("id") or "OBS-" + digest([institution_id, normalized])[:24]
    require(isinstance(resource_id, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,99}", resource_id) is not None, 422, "INVALID_ID", "Invalid observation identifier.")
    return resource_id, normalized


def preview(store, payload, institution_id):
    require(isinstance(payload, dict) and isinstance(payload.get("items"), list), 422, "INVALID_IMPORT", "Supply an items array.")
    require(0 < len(payload["items"]) <= MAX_ITEMS and len(str(payload).encode()) <= 256_000, 422, "IMPORT_SIZE", "Import 1–100 observations, at most 256 KB.")
    institutions = store.setting("institutions", {})
    if isinstance(institutions, list):
        institutions = {r["institution_id"]: r for r in institutions}
    accepted, rejected = [], []
    for index, item in enumerate(payload["items"]):
        try:
            resource_id, normalized = _normalize(store, item, institution_id, institutions)
            accepted.append({"row": index + 1, "id": resource_id, **normalized})
        except DomainError as error:
            rejected.append({"row": index + 1, "code": error.code, "message": error.message})
    return {"valid": len(accepted), "rejected": rejected, "items": accepted, "requiresCommit": True}


def _persist_observation(store, actor, institution_id, resource_id, normalized, institution):
    existing = store.get("Observation", resource_id)
    if existing:
        require(existing["institutionId"] == institution_id and existing["hash"] == normalized["hash"], 409, "IMMUTABLE_VERSION_CONFLICT", "This observation identifier already has different content.")
        return existing, False
    definition = store.get("IndicatorDefinition", normalized["definitionId"])
    obs = store.create("Observation", resource_id, institution_id, {**normalized, "recordedAt": utc_now(), "recordedBy": actor["id"]}, immutable=True)
    result = evaluate(obs, definition, store.list("RuleVersion"), institution)
    comparison = compare_observation(obs, store.list("Observation", institution_id))
    result.update({"change": comparison["sourceChange"], "percentagePointChange": comparison["value"] if normalized["unit"] in {"%", "pp"} else None,
                   "changeUnit": comparison["unit"], "comparisonQualityReason": comparison["qualityReason"], "comparisonObservationId": comparison["previousObservationId"]})
    evaluation_id = "EVAL-" + digest([resource_id, result["ruleVersionId"]])[:24]
    store.create("Evaluation", evaluation_id, institution_id, result, immutable=True)
    store.audit(actor, "indicator.import", "Observation", resource_id, institution_id, details={"value": normalized["value"], "period": normalized["period"], "evaluationStatus": result["status"]})
    store.audit(actor, "indicator.evaluate", "Evaluation", evaluation_id, institution_id, details={"observationId": resource_id, "ruleVersionId": result["ruleVersionId"], "status": result["status"]})
    store.outbox("indicator.observation_imported", resource_id, institution_id, {"observationId": resource_id, "hash": normalized["hash"]})
    store.outbox("indicator.evaluated", evaluation_id, institution_id, {"evaluationId": evaluation_id, "observationId": resource_id, "ruleVersionId": result["ruleVersionId"], "status": result["status"]})
    return obs, True


def seed(store, fixture):
    institutions = {r["institution_id"]: r for r in fixture["tables"]["Institution"]}
    store.set_setting("institutions", institutions)
    definitions = {r["indicator_id"]: r for r in fixture["tables"]["IndicatorDefinition"]}
    for row in definitions.values():
        if store.get("IndicatorDefinition", row["indicator_id"]):
            continue
        store.create("IndicatorDefinition", row["indicator_id"], None, {"code": row["code"], "name": row["name"], "unit": row["unit"], "direction": row["direction"], "definition": row["definition"], "formula": row["formula"], "version": row["version"], "sourceOwner": row.get("data_owner", "DSA"), "riskArea": row["risk_area"], "status": "demonstration", "sourceStatus": row["status"], "effectiveFrom": row["effective_from"], "effectiveTo": row["effective_to"], "businessValidation": "NPL formula overlap between npl_amount and restructured_past_due requires BSP confirmation; prefer published NPL source value." if row["code"] == "NPL_RATIO" else "Demonstration definition awaiting BSP validation."}, immutable=True)
    for row in fixture["tables"]["ThresholdRule"]:
        if store.get("RuleVersion", row["threshold_id"]):
            continue
        store.create("RuleVersion", row["threshold_id"], None, {"indicatorCode": definitions[row["indicator_id"]]["code"], "family": definitions[row["indicator_id"]]["code"], "scope": row["scope"], "scopeValue": row["scope_value"], "watchValue": str(row["watch_value"]), "breachValue": str(row["breach_value"]), "version": row["version"], "effectiveFrom": row["effective_from"], "effectiveTo": row["effective_to"], "status": "demonstration", "rationale": row["rationale"], "precedence": "institution > sub_sector/group/peer_group > all; tied or incomparable maxima are AMBIGUOUS_RULE", "awaitingBspValidation": True}, immutable=True)
    for institution_id, institution in institutions.items():
        for rule in store.list("RuleVersion"):
            scope, value = rule["scope"], rule.get("scopeValue")
            matches = scope == "all" or (scope == "sub_sector" and value == institution.get("sub_sector")) or (scope == "group" and value == institution.get("group_id")) or (scope == "peer_group" and value == institution.get("peer_group_id")) or (scope == "institution" and value == institution_id)
            if not matches or rule.get("institutionId") is not None:
                continue
            policy_id = "RULEPOL-" + digest([institution_id, rule["indicatorCode"], scope, value])[:24]
            if not store.get("RulePolicy", policy_id):
                store.create("RulePolicy", policy_id, institution_id, {"indicatorCode": rule["indicatorCode"], "scope": scope, "scopeValue": value, "currentVersionId": rule["id"], "awaitingBspValidation": True, "mode": "Institution-scoped demonstration policy", "evaluationPolicy": "New evaluations use the effective successor; existing evaluation records retain their exact original rule version."})
    groups = {}
    for row in fixture["tables"]["IndicatorValue"]:
        groups.setdefault((row["institution_id"], row["indicator_id"]), []).append(row)
    actor = {"id": "synthetic-seed", "role": "officer"}
    for (iid, definition_id), values in groups.items():
        for row in sorted(values, key=lambda r: r["reference_period"])[-2:]:
            period, definition = date_period(row["reference_period"]), definitions[definition_id]
            observation_id = "OBS-" + iid + "-" + definition["code"] + "-" + period
            if store.get("Observation", observation_id):
                continue
            fixture_value = str(row["value"]) if row["value"] is not None else None
            if iid == "INS-0007" and definition["code"] == "NPL_RATIO":
                fixture_value = "0.068" if period == "2026Q3" else "0.061"
            item = {"id": observation_id, "indicatorCode": definition["code"], "period": period, "observationDate": row["reference_period"], "value": fixture_value, "source": row["source_system"], "qualityStatus": "published"}
            resource_id, normalized = _normalize(store, item, iid, institutions)
            _persist_observation(store, actor, iid, resource_id, normalized, institutions[iid])


def publish_rule(store, actor, resource_id, institution_id, payload):
    require(actor["role"] == "reviewer", 403, "FORBIDDEN", "Publishing a demonstration rule requires a reviewer.")
    require(not (set(payload) - {"watchValue", "breachValue", "effectiveFrom", "reason"}), 422, "UNSUPPORTED_FIELD", "Scope and rule family are inherited from the reviewed policy.")
    policy = store.get("RulePolicy", resource_id)
    require(policy and policy["institutionId"] == institution_id, 404, "NOT_FOUND", "Rule policy was not found in this institution.")
    current = store.get("RuleVersion", policy["currentVersionId"])
    reason, effective = payload.get("reason"), payload.get("effectiveFrom")
    require(isinstance(reason, str) and bool(reason.strip()), 422, "REASON_REQUIRED", "Explain the demonstration threshold change.")
    require(isinstance(effective, str), 422, "INVALID_DATE", "An explicit effectiveFrom calendar date is required.")
    try:
        parsed = dt.date.fromisoformat(effective)
    except ValueError:
        raise DomainError(422, "INVALID_DATE", "effectiveFrom must be a calendar date.")
    require(parsed.isoformat() == effective and effective >= current["effectiveFrom"], 422, "INVALID_EFFECTIVE_DATE", "Successors cannot predate the current rule version.")
    watch, breach = decimal(payload.get("watchValue"), "watchValue"), decimal(payload.get("breachValue"), "breachValue")
    definition = _definition(store, policy["indicatorCode"], effective)
    valid_order = watch >= breach if definition["direction"] == "lower_is_worse" else watch <= breach
    require(valid_order, 422, "INVALID_THRESHOLDS", "Watch and breach thresholds must follow the indicator's direction.")
    data = {k: v for k, v in current.items() if k not in {"id", "revision", "institutionId"}}
    data.update({"version": current["version"] + 1, "watchValue": decimal_text(watch), "breachValue": decimal_text(breach), "effectiveFrom": effective, "effectiveTo": None, "supersedesRuleVersionId": current["id"], "policyId": resource_id, "rationale": reason.strip(), "publishedBy": actor["id"], "publishedAt": utc_now(), "awaitingBspValidation": True})
    version_id = "RULEV-" + digest([resource_id, policy["revision"], data])[:24]
    version = store.create("RuleVersion", version_id, institution_id, data, immutable=True)
    policy = store.save("RulePolicy", resource_id, {**policy, "currentVersionId": version_id, "updatedAt": utc_now()})
    store.audit(actor, "rule.publish", "RulePolicy", resource_id, institution_id, reason=reason.strip(), details={"previousVersionId": current["id"], "successorVersionId": version_id, "effectiveFrom": effective, "demonstrationPolicy": True})
    store.outbox("rule.published", version_id, institution_id, {"policyId": resource_id, "versionId": version_id})
    return {"policy": policy, "version": version, "existingEvaluationsRetained": True}


def handle(store, actor, command, resource_id, institution_id, payload):
    if command == "rule.publish":
        return publish_rule(store, actor, resource_id, institution_id, payload)
    if command not in {"indicators.preview", "indicators.import"}:
        return None
    require(actor["role"] == "officer", 403, "FORBIDDEN", "Observation import requires an officer.")
    result = preview(store, payload, institution_id)
    if command == "indicators.preview":
        return result
    require(not result["rejected"], 422, "IMPORT_REJECTED", "Correct rejected rows before committing observations.")
    institution = store.setting("institutions")[institution_id]
    observation_ids, created = [], 0
    for row in result["items"]:
        normalized = {k: v for k, v in row.items() if k not in {"row", "id"}}
        observation, is_new = _persist_observation(store, actor, institution_id, row["id"], normalized, institution)
        observation_ids.append(observation["id"])
        created += int(is_new)
    batch = store.create("IndicatorImportBatch", resource_id, institution_id, {"observationIds": observation_ids, "createdCount": created, "recordedAt": utc_now(), "recordedBy": actor["id"]}, immutable=True)
    store.audit(actor, "indicator.import.commit", "IndicatorImportBatch", resource_id, institution_id, details={"observationIds": observation_ids, "createdCount": created})
    store.outbox("indicator.import_committed", resource_id, institution_id, {"batchId": resource_id, "observationIds": observation_ids, "createdCount": created})
    return batch
