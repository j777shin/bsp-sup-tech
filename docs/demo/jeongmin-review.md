# Jeongmin review: one supervisory case, 5–8 minutes

This is a fictional case for **Sample Thrift Bank 07 / INS-0007, Q3 2026**. The app's scenario clock is **14 December 2026**, the response deadline is **18 December**, and actual save timestamps are labelled separately. No real institution data, official rating formula, external communication or live model inference is involved.

## What is new in this pass

The delta `128364c..49465e0` already added the action-preparation backend/form, persisted action provenance, navigation recovery, institution/returned-section links and previous screenshots/Azure diagnosis. Earlier PR #2 work supplied the underlying evidence, assessment/reviewer/RAM/action controls, bounded assistant, analytical views and container packaging.

This pass improves those existing capabilities: a readable action comparison with approved section/finding; exact analytical observation selection; named evidence gaps and checks; an unsaved-edit adoption guard; rejection, cancellation and navigable saved run history; explicit unavailable-run recovery; and a downloadable HTML case brief. It adds no parallel assessment, approval or case system. Existing JSON export remains available.

## Start, resume and reset safely

From `/Users/omakhlouk/bsp-sup-tech-evidence-ai`:

```sh
python3 scripts/start-review-demo.py --fresh
```

Open **http://127.0.0.1:8784/app/#/home?workInstitution=INS-0007&workScope=all**. The command prints its database path. Stop the current preview with Ctrl-C first; it preserves the file. `--fresh` creates a timestamped database and resets the review by starting a new session; it never deletes, rewrites or migrates away an earlier review. Keep the old file to inspect previous decisions. No unrelated process is killed automatically.

Resume an exact earlier session with its printed path:

```sh
python3 app/serve.py 8784 --demo --assistant-mode demo --database .local/PRINTED-REVIEW-FILE.sqlite3 --session-cookie-name bsp_jeongmin_8784
```

Without `--fresh`, the launcher resumes `.local/jeongmin-review.sqlite3`. Do not run two servers against one review database. Demo identity changes are in the top-right **Demo settings** menu: Lara Santos is officer; Teresa Villanueva is reviewer. These are fictional identities.

The reviewed completed session is `.local/jeongmin-review-20261207T152355284490Z.sqlite3`. It contains one approved assessment, one evidence-linked action and recovered partial response. The concern remains open and action closure remains a separate reviewer decision. To inspect its final state, open `#/w2?institution=INS-0007&period=2026Q3&assessment=ASM-INS-0007&view=approved`, or the action register with the same case selected.

## Seven-minute walkthrough

| Time | Do | Supervisory point to inspect |
|---|---|---|
| 0:00–0:45 | My work → Schedule → selected assessment; inspect the institution's current assessment | Same assignment and owner as the queue; scheduled work authorizes preparation, not a signal alone |
| 0:45–1:30 | Risk-area dashboard → Credit → deliberately choose the Q3 NPL observation; inspect exact quarterly credit source | Source reports **6.8% vs 6.1%, +0.7 percentage points**. This is a synthetic source comparison, not an official rating rule |
| 1:30–2:30 | RAM working paper → Retail lending / credit → Propose update from evidence; select exact source and NPL observation; request a proposal | Compare current/proposed wording, open the cited line destination, inspect gaps, numbers and visible deterministic mode |
| 2:30–3:15 | Edit and save proposed wording, review sources, then Use in draft | Adoption applies to this one section; it does not approve an assessment. State why independent verification is needed and preserve ratings deliberately |
| 3:15–4:15 | Explicitly review eligible carried sections and submit. Reviewer returns with a reason. Officer opens the returned section, records the response and sets section progress to **Updated**, then resubmits. Reviewer approves the exact version | Rationale example: “The source reports NPL ratio 6.8% versus 6.1% previously. Lara Santos will obtain reconciliation and approval records before independent review. The formal rating remains unchanged pending supported supervisory judgment.” Inspect approved RAM and its exact version |
| 4:15–5:15 | Decisions and CAPs → Propose action → Prepare action wording. Select approved Retail lending / credit, approved finding, exact source and NPL observation. Inspect comparison and gaps; edit/save, then use/copy reviewed wording | A proposal can be rejected with a reason and revisited in history. Edited wording cannot be adopted before saving. Copying it supplies no deadline, commitments, authorization or issuance |
| 5:15–6:15 | Officer proposes items: NPL reconciliation, updated approval records, remediation plan; commitment: verify reconciled credit monitoring records; deadline18 Dec. Reviewer authorizes, officer records **simulated** issuance. Import the partial-response fixtures below, attach them to the first two received items; reviewer accepts only reconciliation | Exception: **2/3 received, 1/3 accepted, 0/1 verified**. An institution completion claim does not close work. Owner and missing/unchecked items remain visible |
| 6:15–7:00 | Import the complete follow-up packet below, receive replacement approval records plus the missing plan, and assess that new response as adequate. Independently verify against the new packet. Download case brief from selected assessment | **3/3 received, 3/3 accepted, 1/1 verified**. Closure still requires reviewer action; concern review remains separate. Brief shows saved versions/modes, current coverage, next step, exact source lines, action wording and historical preparation gaps |

A reviewer can instead reject assistant wording or return an assessment. Neither decision overwrites an earlier approved record. Unknown/unavailable action-run URLs show a recovery message rather than substituting another proposal. Navigation/reload retains saved proposal history and copied local action terms/provenance. Unsaved form edits are excluded from the downloadable brief until saved.

## Actual browser evidence and repeatability

[Full screenshot gallery](jeongmin-screenshots.md) contains full-size 1366×900 and1440×900 captures of the same case, plus before screenshots. [Downloaded verified-case brief](../screenshots/jeongmin-review/case-brief-verified.html) is an actual saved case export, not independent narratives. The HTML opens offline, has source anchors and can be printed; the original JSON export remains the machine-readable alternative.

The executable replay uses the full browser and normal UI commands, including identity changes, exact officer adoption, reviewer return/resubmission/approval, action authorization and partial-response recovery. Use only a fresh server/session:

```sh
npm ci --ignore-scripts
npx playwright install chromium
# In another terminal, start the fresh demo first, then:
node scripts/review-jeongmin.mjs
```

On macOS the replay uses installed Chrome when available, otherwise Playwright Chromium. It refuses nonlocal URLs and an already exercised case. It writes the current gallery; existing databases are retained. It is a synthetic behavioral demonstration, not an expert evaluation of generated advice or a claim that a human review takes seven minutes.

## Questions for Jeongmin

1. Is the boundary between analytical movement, working rationale and formal approved rating clear and consistent with your supervisory practice?
2. Are the cited passages, comparison and missing-evidence list sufficient to challenge the proposed assessment/action? What evidence would you still require?
3. Does the return/resubmit interaction show the right accountability, authority and context? Which product-specific route differs?
4. Does partial receipt versus adequacy versus independent verification match how you would follow this case? What would justify closure of the action and, separately, the concern?
5. Is the downloaded brief useful for review? Which information should be included or excluded for official custody/retention?

## Unchanged dependencies

No relevant Azure configuration was present and no access change was reported. Discovery/inference was not retried in this pass. Reuse the [verified discovery, dependency table and unsent administrator request](../azure-connectivity-2026-12-07.md): only unrelated embedding deployments were visible; the documented lab scope returned `AuthorizationFailed`; an approved BSP text deployment, supported interface, identity scope and network route remain necessary. All model output in this walkthrough is visibly deterministic simulation. Institutional connectors, enterprise identity, official methodology/authority, custody and expert usefulness remain unverified.

## Follow-up evidence for the exception

Use the existing **Evidence → Import evidence → Advanced JSON** controls. At partial receipt, paste [this two-document fictional batch](jeongmin-partial-response.json), preview and commit it. Attach the NPL reconciliation to item1 and the incomplete approval packet to item2; item3 is absent. Accept only reconciliation. The original quarterly gap document remains unchanged.

For recovery, import [this completed fictional packet](jeongmin-complete-response.json) through the same controls. Record a new response for items2and3 using that packet, leaving the older incomplete response history intact. Assess the new packet as adequate and select it explicitly for independent verification. Its contents support documentation completion while retaining NPL6.8% and the open risk concern. The completed case brief includes these response sources and their exact versions. Fixture source-quality labels are demonstration data; official source authority and verification policy still require BSP validation.
