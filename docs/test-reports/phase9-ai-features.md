# Phase 9 — AI Features: Test Report (CR-009)

**Branch:** `feature/p9-ai-features` · **Date:** 2026-11-24 · **Provider under test:** heuristic (deterministic; pinned in `e2e/data/env.ts`)

## Results (all executed on the final code of the branch)

| Suite | Command | Result | Evidence |
|---|---|---|---|
| Backend unit, PostgreSQL integration, API | `python -m pytest` | 1,079 passed, 0 failed | `phase9-backend-junit.xml` |
| Frontend unit | `npx vitest run` | 52 passed | — |
| Lint / types | ruff, oxlint, `tsc` | clean | — |
| E2E: API contract, functional, integration, production build, accessibility | `cd e2e && npm test` | 228 passed, 0 failed, 0 flaky | `phase9-e2e-junit.xml` |
| API operation coverage | (part of E2E) | 46/46 operations (100%) | `phase9-api-operation-coverage.md` |
| Visual regression | `npm run test:visual` | 6 passed (AI-intro baselines retired, report-form baselines approved) | `e2e/tests/visual/*-snapshots/` |

## New coverage

- 9 AI endpoints: role matrix (8 rows × 4 roles), contract validation, validation errors, ownership, single-use analyses, duplicate decisions.
- UI journeys: suggestions on request only; apply/override logged as accepted/overridden; stale suggestions; tester sees no priority suggestion; duplicate warning (open existing / report anyway); fallback on network failure, server timeout and AI switched off; summaries and key facts; PM assigns suggested developer; AI page scope per role.
- Accessibility scans of the report form with suggestions, the bug summary panel and the AI page, both themes.

## Defects found and fixed on this branch

| ID | Severity | Found by | Problem | Fix |
|---|---|---|---|---|
| P9-1 | Medium | Unit test | Duplicate similarity depended on database size (IDF) | Term-frequency similarity; regression test |
| P9-2 | Medium | Live smoke test | `seed_demo --reset` failed with AI tables present | Tables added to reset; regression test |
| P9-3 | Medium | Contract review | `POST /bugs` 404/409 for `ai_analysis_id` undeclared in OpenAPI | Documented; regression test |
| P9-4 | Low | Playwright API suite | Key facts kept trailing punctuation | Stripped; unit test |
| P9-5 | Low | axe-core, dark theme | Inline link distinguishable by colour only (2.16:1) | Underlined |
| P9-6 | Low | axe-core, full run | Success chip text 4.39:1 (< 4.5:1 AA) | `--success` token to 5.1:1 |

Three test defects were also fixed: a page-object wait on an aborted request; an order-dependent duplicate assertion; and (found on the verification rerun, 2026-11-25) a race in the integration test *a deactivated user is signed out on their next action* — a dashboard request still in flight could receive the 401 and sign the user out before the test's click, detaching the link it was clicking. The app behaved correctly; the test now waits for the dashboard to finish loading so the click really is the next request (8/8 repeated runs, then a clean full run).

## Verification rerun (2026-11-25)

After an interrupted session the suite was rerun on the committed code: visual 6/6, E2E 227/228 (the race above), then after the test fix 228/228 with 46/46 API operations covered. `phase9-e2e-junit.xml` is from that final run.

## Observation for Phase 10

On realistic demo data two true duplicates scored 0.41, just under the provisional 0.45 "likely duplicate" threshold. They are still listed as similar bugs with their score; calibrating the threshold on a labelled dataset is Phase 10's job.
