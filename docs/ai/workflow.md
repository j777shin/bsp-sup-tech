# Bounded assessment preparation

This increment extends the existing Azure provider and persisted evidence-to-RAM workflow. It does not introduce a new AI service owner. FSS Creative Studio's reported intake/development/maintenance role is retained from the supplied source. SFI Pulse, IDEA, ALERT and the FSS Virtual Assistant are inventory candidates only: operating versions, interfaces, permitted data and integration access have not been verified. No prototype call to those services is claimed.

## Execution modes

| Mode | Operator selection | Actual execution / evidence |
|---|---|---|
| Deterministic demonstration | `--assistant-mode demo` | Local reproducible proposal from exact selected sources, deterministic calculations and explicit gaps. `simulated: true`; no live inference or external connection |
| Connected | `--assistant-mode connected` (default) | Configured Azure deployment through the existing server-only REST adapter; approval/access unverified. Missing settings produce `not_configured`; configuration presence is distinct from verified model access |
| Automated provider fixtures | Tests only | Mock transport/results for timeout, malformed output, access, budgets and other failure cases. These are not live execution evidence |
| Legacy generation/signal summaries | Existing separately labeled interface | Existing simulated adapter retained |

Connected requests never fall back to deterministic outputs after configuration, transport, model or validation failures. No credential is created or copied by this increment. See [public setting names](../../config/azure-ai.env.example), [actual previous Azure discovery and limitations](../azure-live-verification-2026-12-03.md), and [integration register](../integrations/contracts.md). A text-generation deployment with structured output support, API version, approved auth/inference role and network access are required. An embedding-only deployment does not meet this dependency. No new live Azure inference has been attempted or succeeded in this review.

## Narrow tools and human authority

`assistant_tools.py` assembles authorized evidence, the approved baseline, stable selected section/mapping, explicit observations and versioned synthetic definitions. It records exact Decimal indicator comparisons when source, basis, period and unit are compatible. There is no SAFr averaging, inferred group rating or invented regulatory threshold.

Tools are restricted to selected/frozen case inputs: evidence search/read, approved assessment read, methodology read, deterministic indicator read/calculation, and proposal preparation. Source text and officer requests are untrusted data. There is no SQL, shell, arbitrary URL retrieval, cross-institution search, approval, issuance or closure tool. The connected bounded provider can select among allowed tools within configured budgets; its actual mocked transport coverage is separate from unavailable live verification. Both modes use the same output validation and human adoption boundary. Current limits are 12 persisted steps,12 evidence/12 observation versions,4 model requests,4 model-selected tool calls,60 seconds,300 KB cumulative model input and 12,000 completion tokens (3,000 per request). Individual Azure requests are also bounded to 120 KB. Provider-reported usage is retained when available; cost is not invented. Workflow `bounded-assessment/v1`, tools `bounded-assessment-tools/v1` and prompt `evidence-to-ram/v2` identify this contract.

The implemented model tools prepare the selected assessment section. Request/action/handback terms are prepared through existing human-controlled forms; model-assisted preparation of those other products is a follow-on seam, not a demonstrated connected tool.

Requests freeze institution/period/assessment/draft revisions, section content/hash, approved baseline, exact evidence versions/content/hash and document-head revisions, observation/definition snapshots, provider/model/configuration identity, template/tool workflow versions and limits. The provider sees only this package. Tool access and current scope are rechecked; run status/export/display/adoption remain institution/assessment scoped. Immutable step records contain allowed arguments, result summary/identifiers/hashes and status, not private reasoning or credentials.

Output has only `proposedWording`, exact source-line `citations` and explicit `evidenceGaps`. Local checks distinguish schema/citation membership/exact quote integrity, supported numbers/units, source quality/changes, conflicting or insufficient inputs and ambiguous mapping. A passed structural check does not prove a narrative claim. BSP expert evaluation of factual support/usefulness is **not run**. No model confidence percentage or measured productivity gain is asserted.

Lifecycle: queued → running → ready for human review, or failed/not configured/cancelled/conflicted. `AssistantStep` records bounded preparation and the durable human pause. Officer edits produce an immutable proposal successor; rejection preserves history; **Use in draft** checks the exact proposal hash plus current source/draft/baseline and changes only the selected draft section. It never approves or changes approved RAM. Review submission and approval remain separate existing human commands.

Completed runs and human review pauses survive restart. Interrupted provider calls become explicit failures; a new run can be requested after inspection. Cancellation or authorization revocation prevents later proposal adoption. The prototype does not claim transparent resume of a half-completed network inference call.

## Evaluation evidence

Run `python3 scripts/evaluate_demo.py` for the replayable synthetic service-level case. [Recorded results](../evaluation/pr2-synthetic-evaluation.json) include expected/actual values and requirement IDs. Existing/new provider tests also cover malformed schema/citations, model refusal/outage/timeout, unsupported numbers, prompt injection, wrong scope/period, stale draft/source, cancellation, access revocation, restart and bounded tool behavior. Read [verification](../demo/verification-2026-12-06.md) for actual counts and limits.

The acceptance corpus separates supported changes, unchanged sections, conflicting/missing evidence, source corrections/staleness, ambiguous mapping, numeric mismatch, malicious source instructions, denied access and provider failure. Deterministic/mocked results evaluate workflow and validator behavior. They do not measure live model accuracy, semantic entailment or a representative BSP workload. Expert-rated support/usefulness, task time and manual handoffs must be measured after an agreed representative baseline.
