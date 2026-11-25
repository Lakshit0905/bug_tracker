# Change Register

Status accounting for every change request (CR) and defect processed under
[CHANGE_CONTROL.md](CHANGE_CONTROL.md). Commit hashes are abbreviated; check any of them with
`git show <hash>`. Newest first within each table.

## Planned changes (CR)

| CR | Title | Class | Decision | Branch | Implementation → merge | Verification | Status |
|---|---|---|---|---|---|---|---|
| CR-010 | Formal change-control procedure, CR/PR templates, change register | Minor | Approved 2026-11-24 | `feature/cm-change-control` | merged into `develop` (`git log --merges develop`) | Docs only; lint/tests unaffected | Closed |
| CR-009 | v2.0 AI-assisted triage: categorisation, duplicate detection, priority/severity recommendation, summarisation, developer recommendation, decision logging, AI page | Major | Approved 2026-11-24 for v2.0 | `feature/p9-ai-features` | `6326883` → `02b9644` | Backend 1,079 · frontend 52 · E2E 228 + visual 6 (see Phase 9 report) | Merged to `develop`; ships in v2.0.0 |
| CR-008 | Release v1.0.0 (release-gate fixes P8-1…P8-3) | Major | Approved 2026-11-24 | `release/v1.0` | `8832888`, `6f5fc30` → `main` `a0dfa3b`, tag `v1.0.0`; back-merge `c986b63` | Release regression 1,218/1,218 | Released |
| CR-007 | v1.0 test campaign (API contract, a11y, visual, E2E) | Major | Approved | `feature/p7-v1-testing` | `bf9372a` → `50e7823` | `docs/test-reports/v1.0-test-report.md` | Closed |
| CR-006 | Frontend–backend–database integration | Major | Approved | `feature/p6-integration` | `323af05` → `f246925` | `docs/test-reports/phase6-integration.md` | Closed |
| CR-005 | React frontend and dashboard | Major | Approved | `feature/p5-frontend` | `0d7df8b` → `66eeeab` | `docs/test-reports/phase5-frontend.md` | Closed |
| CR-004 | Core bug management API and workflow engine | Major | Approved | `feature/p4-bug-management` | `56f8066` → `6266bdf` | `docs/test-reports/phase4-bug-management.md` | Closed |
| CR-003 | Authentication (JWT) and role-based access control | Major | Approved | `feature/p3-auth-rbac` | `d82a374` → `4b9c70c` | `docs/test-reports/phase3-auth-rbac.md` | Closed |
| CR-002 | Database schema, migrations, FastAPI foundation | Major | Approved | `feature/p2-db-backend-setup` | `f89c170` → `e4b9ee8` | `docs/test-reports/phase2-backend.md` | Closed |
| CR-001 | Requirements, architecture, project structure (functional baseline) | Major | Approved | `main` (initial baseline) | `2b6d345` | Review | Closed |

## Defects (raised during verification; each fixed under its parent CR)

| ID | Parent | Severity | Found by | Problem | Fix | Status |
|---|---|---|---|---|---|---|
| P9-6 | CR-009 | Low | axe-core (full suite) | Green "followed" chip 4.39:1, below WCAG AA 4.5:1 (also the v1 success alert) | `--success` token re-stepped to 5.1:1 | Closed |
| P9-5 | CR-009 | Low | axe-core (dark theme) | Inline bug link on AI page distinguished by colour only (2.16:1 vs body text) | Link underlined | Closed |
| P9-4 | CR-009 | Low | Playwright API suite | Key facts kept trailing full stop (`POST /api/v1/exports.`) | Trailing punctuation stripped; unit test | Closed |
| P9-3 | CR-009 | Medium | Contract review | `POST /bugs` could return 404/409 for `ai_analysis_id` but OpenAPI did not declare them | Responses documented; regression test | Closed |
| P9-2 | CR-009 | Medium | Live smoke test | `seed_demo --reset` failed once AI tables referenced bugs | AI tables added to reset; regression test | Closed |
| P9-1 | CR-009 | Medium | Unit test | Duplicate similarity depended on how many bugs existed (IDF) | Term-frequency similarity; regression test | Closed |
| P8-3 | CR-008 | Low | Playwright | Intermittent sort test read rows before re-sorted results arrived | Results panel reports the query it rendered | Closed |
| P8-2 | CR-008 | Low | Visual tests | Charts animated on load and ignored reduced-motion | Animation off | Closed |
| P8-1 | CR-008 | Infra | Playwright | E2E outcome depended on how many times the suite had run | Database rebuilt per run | Closed |
| P7-1…P7-6 | CR-007 | 3 Medium, 1 Low, 2 test/infra | Contract, axe, Playwright | API contract mismatch, logout treated as token theft, WCAG contrast, stale list cue, visual tolerance, test assumptions | See `docs/test-reports/v1.0-test-report.md` | Closed |
| P6-1…P6-4 | CR-006 | 2 Medium, 1 Low, 1 test | Playwright, review | Post-login redirect, cross-origin downloads, double refresh, test timing | See `phase6-integration.md` | Closed |
| P5-1…P5-6 | CR-005 | 1 High, 1 Medium, 4 Low | Browser run, review, lint | Refresh rate-limit signed users out (High), timezone date shift, guard order, layout, a11y, effects | See `phase5-frontend.md` | Closed |
| P4-1…P4-3 | CR-004 | 2 Low, 1 test | Pytest, ruff | Windows upload names, `assert` guard, JSON schemas | See `phase4-bug-management.md` | Closed |
| P3-1…P3-3 | CR-003 | 1 Medium, 1 Low, 1 test | Review, coverage | `.env` ignored by admin seed, `UserOut` aliasing, untested guard | See `phase3-auth-rbac.md` | Closed |
| P2-1…P2-3 | CR-002 | 1 Medium, 1 Low, 1 test | Pytest, ruff | Env leak in test, default JWT secret in production, deprecations | See `phase2-backend.md` | Closed |

**Totals:** 10 CRs · 34 defects found and fixed before merge (1 High, 11 Medium, 15 Low, 7 test/infra) · 0 open.
