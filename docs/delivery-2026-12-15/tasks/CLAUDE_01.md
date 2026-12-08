# CLAUDE_01 — inspect exact evidence before action preparation

Brief v1. Source: playbook Chapter A and workflow AI actions, applied to existing action-preparation seam. Start from the shared packet checkpoint: resolve `git log --diff-filter=A --format=%H -- docs/delivery-2026-12-15/tasks/CLAUDE_01.md` (parent prototype `c813f85a3ae205dedd84f09e47dbc86e52c51514`). Folder `/Users/omakhlouk/bsp-sup-tech-claude-20261215`; branch `feat/solution2-claude-01`. State exact base/branch/folder/paths before editing. Read AGENTS.md, CONTRIBUTING, brief and contracts.

Permitted paths only: `app/js/workspace/action-assistant.js`; `tests/ui/action-assistant.spec.js`; `docs/delivery-2026-12-15/handoffs/CLAUDE_01.md`; new `docs/screenshots/delivery-2026-12-15/claude-01-*`. Lead owns every shared API, schema, evidence component, routing, CSS, lockfile, CI and other task. Report a dependency instead of editing outside this list.

Reuse shared `evidenceChoice` from `app/js/evidence.js`; its existing binding provides exact-version preview/filter/count. Keep the current actionAssistant.request/edit/accept/copy contract. No fixture runtime substitution and no backend work.

Acceptance:

1. Only selected institution/period sources appear; source context/version/current-versus-earlier is understandable.
2. Officer opens exact source content before requesting assistance; preview makes no generation request or approval/update.
3. Search/count preserve selected immutable version IDs; no source is silently preselected.
4. Zero or more than12 selected sources gives actionable form feedback with instructions/selections preserved and no command. Valid selection sends existing exact IDs.
5. Existing request, edit, accept, copy, manual draft and provider-failure paths remain working. Adding Preview buttons requires named submit-button locators in the existing test.
6. Keyboard preview and683px layout are usable; save focused screenshots and actual browser evidence.

Setup: `npm ci --ignore-scripts`. Preview: `python3 app/serve.py 8793 --demo --assistant-mode demo --database .local/solution2-claude.sqlite3 --session-cookie-name bsp_solution2_claude`, URL `http://127.0.0.1:8793/app/`. Tests: `npm run check`; `BSP_UI_PORT=8794 BSP_ASSISTANT_UI_PORT=8795 npm run test:ui -- tests/ui/action-assistant.spec.js`. Test-only provider is explicitly simulated. Do not copy .env/database/configuration or touch another preview. Install uses existing lockfile unchanged.

Planning slice60–120min; stop after two materially different failed attempts at the same issue and report exact blocker. No actual runner/billing limit is implied. Do not broaden scope, spawn code writers, merge, push, deploy or buy capacity.

Commit only permitted task files. Handoff must name task/base/branch/commit, changed paths, checks actually run, screenshots, execution mode, limitations and integration notes. Put commit identity in handoff using the implementation commit or explain that handoff's own commit is the final HEAD. The lead reads this branch and committed file, not your private chat. Next: lead integrates onto CODEX_01 and runs combined gates.
