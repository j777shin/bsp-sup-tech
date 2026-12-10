# CODEX_01 — explicit exact-version RAM application

Brief v1; source: supplied playbook Chapters B and Gate C, reconciled with current workflow. Start from shared packet checkpoint (parent prototype `c813f85a3ae205dedd84f09e47dbc86e52c51514`); branch `feat/solution2-delivery-20261215`, folder `/Users/omakhlouk/bsp-sup-tech-evidence-ai`. Read AGENTS.md, CONTRIBUTING and delivery contracts. All lead-owned backend/UI hooks/tests and shared docs permitted; CLAUDE_01 paths excluded.

Acceptance:

1. Approving a frozen assessment updates approved identity while preserving the previously applied RAM.
2. A separate reviewer command binds aggregate revision, current approved version/hash and exact review/evidence; it never applies unreviewed draft content.
3. Immutable application receipt records old/new versions and changed section values, evidence, actor, time and reason, atomically with audit/outbox/idempotency.
4. Server rejects unauthorized, wrong-version/hash, stale-revision and corrected-source application without partial writes; original retry creates one receipt.
5. UI exposes approved versus applied RAM, pending state, explicit confirmation and inspectable receipt; case brief distinguishes these identities. Refresh/service restart preserves them.
6. Existing DB baselines, immutable historical records, routes and useful calculations remain. No fabricated historical application or automatic risk rating.

Planning slice60–120min; if a shared blocker recurs after two materially different attempts, record it and continue independent work. No paid/remote resources or credentials. Verify focused server/HTTP paths, existing journey, visual desktop/narrow state and restart, then broader checks as warranted. Save task handoff in `../handoffs/CODEX_01.md` with exact commit, files, commands/results, limitations and next task. Product acceptance remains pending. Read Claude from branch `feat/solution2-claude-01` and its committed handoff; integrate task-only commit sequentially when available.
