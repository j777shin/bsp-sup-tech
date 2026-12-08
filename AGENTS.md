# BSP implementation instructions

Publication update, 8 December 2026: the user explicitly authorizes fetch, a feature-branch push and one draft PR, with no merge. PR #2 is merged. The publication branch starts from verified current main `827adcbb8f8d72cc18d2e8387e3e1eb1dfec2ee5`; this supersedes the historical starting-point exception below for this publication lane. Preserve Jeongmin’s closure/deployment/HTTP changes and original `feat/solution2-delivery-20261215` checkpoint. Current lane: `tasks/PUBLISH_01.md`. No production/service publication or unrelated external action is authorized.

Read `CONTRIBUTING.md` and `docs/delivery-2026-12-15/brief.md`, then your assigned task packet. Keep the current Python standard-library/SQLite/native JavaScript stack and original prototype features. Synthetic data only; never stage credentials, local databases, or unrelated work.

For this sprint the verified prototype is PR #2's `c813f85`, not local `main`. The user explicitly authorizes feature branches from that reviewed prototype; this overrides CONTRIBUTING's generic main-first setup only. Its command, authority, transaction, migration, review, and preservation policies remain in force.

Shared records: `docs/delivery-2026-12-15/{brief,backlog,contracts,verification}.md`; packets and handoffs live in its `tasks/` and `handoffs/` directories. Start a lane by reporting brief version, task, base SHA, branch, folder and permitted paths. The base SHA is the commit that introduces these packets (resolve with `git log --diff-filter=A --format=%H -- docs/delivery-2026-12-15/tasks/CLAUDE_01.md`).

At most two product-code writers: Codex lead and Claude. Read-only specialists must not edit files. Only the lead owns shared schemas, contracts, routing, tokens, lockfiles and CI. Workers edit only packet paths and write their own handoff. Do not merge main, push, publish, provision capacity or contact others without authorization. Preserve exact-version approval, evidence, scoped access, revision/idempotency controls and honest execution labels.

Use distinct worktree-local databases, cookies, preview and browser-test ports. Never reset a colleague's data or overwrite pre-existing screenshots. Commit only task files. Record actual checks, limits and handoff commit; fixture tests never establish live AI access.
