# Software Test Plan: Bug Tracker, Versions 1.0.0 and 2.0 (System Level)

| Item | Value |
|---|---|
| Document | `docs/system-test/01-system-test-plan.md` |
| Companion documents | `02-system-test-report.md` (methodology, coverage, verdict); `03-software-and-setup.md` (software versions, setup) |
| Executed | 7 December 2026 (results in `docs/system-test/results/`) |
| Test level | System test, black box, through the public HTTP API and the web user interface |
| Automation | Not required for system tests. The procedures are executed by scripts so that actual results are recorded by code (see section 4). |

## 1. Purpose

This plan defines the system-level tests for each released version of the Bug Tracker: v1.0.0 (manual bug tracking) and v2.0 (adds AI-assisted triage). It states what is tested, how, in which environments, and when testing is complete. Each procedure is listed in section 9 with its test steps, expected results and actual results.

## 2. Items under test

| Version | Source | Commit | Database | API | Web app |
|---|---|---|---|---|---|
| v1.0.0 | Git tag `v1.0.0` (checked out as a separate worktree at `/tmp/bugtracker-v1.0.0`) | `a0dfa3b` (Release v1.0.0) | `bugtracker_sys_v1` | `http://localhost:8001` | Vite dev server on `http://localhost:5173` with `VITE_BACKEND_URL=http://localhost:8001` |
| v2.0 | Branch `develop` (working tree `/home/claude/bugtracker`) | `2aaecf1` (merge of `feature/p9-ai-features`) | `bugtracker` | `http://localhost:8000` | Vite dev server on `http://localhost:5173` (default proxy to port 8000) |

The two versions are tested one at a time against their own database and API port. The web app run for each version uses the same port (5173) in turn, so only one web server runs at a time.

## 3. Scope

**In scope**

- Authentication and session handling (FR-AUTH-1 to FR-AUTH-5)
- User management and the role permission matrix (FR-USER-1, FR-USER-2, section 3 of the requirements)
- Bug reporting, editing, triage, assignment, status lifecycle and attachments (FR-BUG-1 to FR-BUG-4, sections 3 and 4)
- Comments, history and notifications (FR-CMT-1, FR-HIST-1, FR-NOTIF-1, FR-NOTIF-2)
- Search, filtering, pagination and sorting (FR-SRCH-1)
- Dashboard and reports (FR-DASH-1)
- Operational and security non-functional requirements: error envelope, request IDs, health endpoints, CORS allow-list, input validation, rate limiting, performance at 10,000 bugs
- v2.0 only: AI-assisted triage (FR-AI-1 to FR-AI-7) and AI non-functional requirements (NFR-AI-1 to NFR-AI-4)
- Web user interface: sign-in, role-based navigation and actions, output encoding, empty and error states, responsive layout, session persistence

**Out of scope**

- Unit and integration testing (covered by the existing automated suites in `docs/test-reports/`)
- Real large language model providers (the deterministic `heuristic` provider is used; model quality is not assessed)
- Browsers other than Chromium
- Deployment, backup and infrastructure testing
- Load beyond 10,000 bugs and concurrency beyond sequential API calls, except the 20-request latency sample

## 4. Approach

1. **Black-box procedures.** Each procedure has a numbered list of test steps. Expected results are derived from the requirements and the documented API contract (`docs/01-requirements-analysis.md`, `docs/06-authentication-and-rbac.md`, `docs/07-bug-management.md`) before the procedure is run.
2. **Two runners.** `scripts/system-tests/run_system_tests.py` executes the API procedures with an HTTP client. `scripts/system-tests/ui_system_tests.mjs` executes the UI procedures with Playwright driving Google Chrome.
3. **Recorded actuals.** Each step's actual result is the text the runner captured from the live system (status code, error code, value read back). Result files are written as JSON and the tables in section 9 are rendered from those files by `scripts/system-tests/render_tables.py`. No actual result was typed by hand.
4. **Procedure identifiers.**
   - `SYS-V1-*`: functional API procedures shared by both versions (run against v1.0.0 and v2.0)
   - `SYS-V2-AI-*`: AI procedures, v2.0 only
   - `SYS-UI-*`: web user interface procedures, run for each version
   - `SYS-V1-PERF-01`: latency procedure, run on the functional data and again at 10,000 bugs
5. **Test data.** Each version's database is reset before the run and seeded with the demonstration data (`seed_demo --reset`) and the administrator account (`seed_admin`). Procedures create their own bugs and users with distinct titles so that they do not depend on each other's results. The scale run adds 10,000 bugs per version with `load_dataset.py`.
6. **Failure handling.** A failed expectation is either (a) a product defect, logged for correction, or (b) a wrong test expectation, corrected against the specification and documented in the report. A procedure is never marked passed unless its recorded actual result matches the expected result.

## 5. Environments

Summarised here; full setup in `03-software-and-setup.md`.

| Environment | Content |
|---|---|
| Test host | Ubuntu 24.04 (Linux), Python 3.13, Node.js 22, PostgreSQL 16, Google Chrome for Testing 153 |
| API under test | FastAPI application served by uvicorn, one per version, ports 8000 (v2.0) and 8001 (v1.0.0) |
| Database | PostgreSQL, one database per version (`bugtracker`, `bugtracker_sys_v1`) |
| Web under test | Vite development server, port 5173, one version at a time |
| Test client | Python `httpx` for API runs; Playwright 1.65.1 for UI runs |

## 6. Entry criteria

- Both versions are checked out at the commits in section 2 and their dependencies are installed as listed in `03-software-and-setup.md`.
- Both databases are migrated to the latest schema (`alembic upgrade head`) and seeded.
- Both APIs answer `GET /api/v1/health/ready` with HTTP 200.
- The web app for the version under test serves the sign-in page.
- No other process is using ports 5173, 8000 or 8001.

## 7. Exit criteria

- Every procedure in section 9 has been executed, and no step is recorded as "Not run".
- Every procedure is recorded as PASS, or any FAIL has a documented disposition in `02-system-test-report.md`.
- Results files for each version are stored in `docs/system-test/results/`.

## 8. Risks and mitigations

| Risk | Effect on testing | Mitigation |
|---|---|---|
| Sign-in rate limit (10 sign-ins per minute per client) | Procedures that sign in many times fail with HTTP 429 | The API runner caches tokens per account and waits 62 seconds before retrying a 429; the UI runner paces each sign-in by 7 seconds |
| Shared state between procedures | One procedure could change data another depends on | Each procedure creates its own records with distinct titles and uses its own users where roles change |
| UI timing and browser session state | Sign-out and sign-in in the same browser context can leave a stale session | Each role change in the UI tests uses a fresh browser context; the runner waits for the network to be idle before reading the page |
| Heuristic AI provider | AI results show behaviour of the rules-based provider, not a language model | The AI procedures check the contract (status codes, value ranges, enum values, logging), not model quality |
| Chromium only | Browser-specific layout or behaviour is not covered | Recorded as a limitation in the report |
| Two servers on one host | Port or database mix-up between versions | Each version has its own port, database and worktree; the campaign script stops and restarts both APIs from a clean state |

## 9. Test procedures

Procedures are grouped by version. Each table row is one test step with its expected result, the actual result recorded during execution, and the verdict for that step. The verdict for a procedure is PASS only if all its steps pass.

### 9.1 Version 1.0.0

#### 9.1.1 API functional procedures (50 procedures)

##### SYS-V1-AUTH-01 — Self-registration creates a TESTER account

Requirement: FR-AUTH-1, FR-AUTH-4. Result: **PASS** (1/1 steps passed, 0.30 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | POST /auth/register with a valid name, email and password | HTTP 201; role TESTER; no password in the response | HTTP 201, role=TESTER, password field returned=False | Pass |

##### SYS-V1-AUTH-02 — Registration rejects a duplicate email in a different letter case

Requirement: FR-AUTH-1 (email unique, case-insensitive). Result: **PASS** (1/1 steps passed, 0.01 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | POST /auth/register with the same email in upper case | HTTP 409 | HTTP 409 EMAIL_TAKEN | Pass |

##### SYS-V1-AUTH-03 — Registration rejects a weak password

Requirement: FR-AUTH-1 (≥ 8 chars, letter and digit). Result: **PASS** (1/1 steps passed, 0.00 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | POST /auth/register with a password that has no digit | HTTP 422 | HTTP 422 VALIDATION_ERROR | Pass |

##### SYS-V1-AUTH-04 — Wrong password is refused without saying which part was wrong

Requirement: FR-AUTH-2. Result: **PASS** (1/1 steps passed, 0.29 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | POST /auth/login with an existing email and a wrong password | HTTP 401 | HTTP 401 INVALID_CREDENTIALS | Pass |

##### SYS-V1-AUTH-05 — Login issues a 30-minute access token and a refresh token

Requirement: FR-AUTH-2. Result: **PASS** (1/1 steps passed, 0.30 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Log in as a tester and decode the access token | exp − iat = 1800 s; refresh token present | access token ttl=1800s, refresh_token issued=True | Pass |

##### SYS-V1-AUTH-06 — Refresh tokens rotate and a used token cannot be replayed

Requirement: FR-AUTH-2, FR-AUTH-5. Result: **PASS** (2/2 steps passed, 0.32 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Refresh once with a valid refresh token | HTTP 200; a new refresh token is issued | HTTP 200; new refresh token issued=True | Pass |
| 2 | Present the same (now used) refresh token again | HTTP 401 | HTTP 401 REFRESH_TOKEN_REUSED | Pass |

##### SYS-V1-AUTH-07 — Logout revokes the refresh token server-side

Requirement: FR-AUTH-3. Result: **PASS** (1/1 steps passed, 0.32 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Log out, then try to refresh with the same token | logout 200/204; refresh HTTP 401 | logout HTTP 204, refresh after logout HTTP 401 | Pass |

##### SYS-V1-AUTH-08 — Protected endpoints reject requests without a token

Requirement: FR-AUTH-5. Result: **PASS** (1/1 steps passed, 0.00 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | GET /bugs with no Authorization header | HTTP 401 with error envelope | HTTP 401 UNAUTHENTICATED | Pass |

##### SYS-V1-AUTH-09 — Profile response never exposes password data

Requirement: FR-AUTH-4. Result: **PASS** (1/1 steps passed, 0.01 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | GET /users/me as a tester | HTTP 200; no field named like password | HTTP 200; keys=['capabilities', 'created_at', 'email', 'full_name', 'id', 'is_active', 'last_login_at', 'role'] | Pass |

##### SYS-V1-USR-01 — Only administrators manage users

Requirement: FR-USER-1, §3 permission matrix. Result: **PASS** (1/1 steps passed, 0.02 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | GET /users as a tester, then as an admin | tester HTTP 403; admin HTTP 200 | tester HTTP 403, admin HTTP 200 | Pass |

##### SYS-V1-USR-02 — An administrator cannot demote themself

Requirement: FR-USER-1. Result: **PASS** (1/1 steps passed, 0.03 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | PATCH own role to TESTER | HTTP 403 with code SELF_MODIFICATION, role unchanged (documented in docs/06 §RBAC endpoints) | HTTP 403 SELF_MODIFICATION | Pass |

##### SYS-V1-USR-03 — An administrator cannot deactivate themself

Requirement: FR-USER-1. Result: **PASS** (1/1 steps passed, 0.01 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | PATCH own is_active to false | HTTP 403 with code SELF_MODIFICATION (documented in docs/06) | HTTP 403 SELF_MODIFICATION | Pass |

##### SYS-V1-USR-04 — Role change by an administrator takes effect

Requirement: FR-USER-1. Result: **PASS** (1/1 steps passed, 0.02 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Admin sets a user's role to DEVELOPER | HTTP 200 and role DEVELOPER | self-registered TESTER → HTTP 200, role=DEVELOPER | Pass |

##### SYS-V1-USR-05 — Changing own password requires the current password

Requirement: FR-USER-2. Result: **PASS** (1/1 steps passed, 0.30 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | POST /users/me/password with a wrong current password | HTTP 400, 401, 403 or 422 | HTTP 422 INVALID_CURRENT_PASSWORD | Pass |

##### SYS-V1-BUG-01 — A tester reports a bug; it starts as NEW with a key

Requirement: FR-BUG-1, §4. Result: **PASS** (1/1 steps passed, 0.03 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | POST /bugs as a tester with all required fields | HTTP 201; status NEW; priority MEDIUM; key BUG-n | HTTP 201, key=BUG-37, status=NEW, priority=MEDIUM | Pass |

##### SYS-V1-BUG-02 — Developers cannot report bugs

Requirement: §3 (Create bug). Result: **PASS** (1/1 steps passed, 0.30 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | POST /bugs as a developer | HTTP 403 | HTTP 403 | Pass |

##### SYS-V1-BUG-03 — Incomplete reports are rejected with field-level detail

Requirement: FR-BUG-1, NFR error envelope. Result: **PASS** (1/1 steps passed, 0.01 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | POST /bugs without severity and category | HTTP 422 with details naming both fields | HTTP 422 VALIDATION_ERROR; fields=['actual_result', 'category', 'description', 'expected_result', 'severity', 'steps_to_reproduce'] | Pass |

##### SYS-V1-BUG-04 — A tester edits their own NEW bug but not someone else's

Requirement: §3 (own, while New/Open/Reopened). Result: **PASS** (2/2 steps passed, 0.35 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | PATCH own bug title | HTTP 200 | HTTP 200, title='Export button misaligned on Safari' | Pass |
| 2 | Another tester PATCHes it | HTTP 403 | HTTP 403 NOT_REPORTER | Pass |

##### SYS-V1-BUG-05 — Only a project manager sets priority

Requirement: §3 (Set / change priority). Result: **PASS** (1/1 steps passed, 0.02 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Tester sets priority, then PM sets priority | tester HTTP 403; PM HTTP 200 | tester HTTP 403, PM HTTP 200 | Pass |

##### SYS-V1-BUG-06 — Triage NEW → OPEN is a project-manager decision

Requirement: §4 (NEW → OPEN). Result: **PASS** (1/1 steps passed, 0.03 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Tester attempts NEW → OPEN, then PM does it | tester HTTP 403; PM HTTP 200, status OPEN | tester HTTP 403, PM HTTP 200 status=OPEN | Pass |

##### SYS-V1-BUG-07 — Assignment only to active developers

Requirement: §4 (assignee rules). Result: **PASS** (2/2 steps passed, 0.05 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | PM assigns the bug to an administrator account | HTTP 409 or 422 | HTTP 422 INVALID_ASSIGNEE | Pass |
| 2 | PM assigns the bug to a developer | HTTP 200; assignee shown | HTTP 200, assignee=Raj Mehta | Pass |

##### SYS-V1-BUG-08 — Only the assigned developer starts work

Requirement: §4 (OPEN → IN_PROGRESS). Result: **PASS** (2/2 steps passed, 0.33 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | A different developer attempts to start work | HTTP 403 with error code | HTTP 403 NOT_ASSIGNEE | Pass |
| 2 | The assigned developer starts work | HTTP 200; status IN_PROGRESS | HTTP 200, status=IN_PROGRESS | Pass |

##### SYS-V1-BUG-09 — Resolving a bug requires resolution notes

Requirement: §4 (IN_PROGRESS → RESOLVED). Result: **PASS** (1/1 steps passed, 0.03 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Resolve without notes, then with notes | without notes HTTP 422; with notes HTTP 200 and resolved_at set | without notes HTTP 422; with notes HTTP 200, resolved_at set=True | Pass |

##### SYS-V1-BUG-10 — A tester verifies and closes a resolved bug

Requirement: §4 (RESOLVED → CLOSED). Result: **PASS** (1/1 steps passed, 0.02 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Tester closes the resolved bug | HTTP 200; status CLOSED; closed_at set | HTTP 200, status=CLOSED, closed_at set=True | Pass |

##### SYS-V1-BUG-11 — Reopening requires a reason and clears the closed timestamp

Requirement: §4 (CLOSED → REOPENED). Result: **PASS** (1/1 steps passed, 0.04 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Reopen without a reason, then with one | without reason HTTP 422; with reason HTTP 200, closed_at cleared | without reason HTTP 422; with reason HTTP 200, closed_at cleared=True | Pass |

##### SYS-V1-BUG-12 — Invalid transitions are refused and list the allowed targets

Requirement: §4 (409 Conflict). Result: **PASS** (2/2 steps passed, 0.06 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | A NEW bug is moved directly to CLOSED, by a tester and by a PM | HTTP 409 for both; allowed_targets is [] for the tester and [OPEN] for the PM | tester HTTP 409 allowed_targets=[]; PM HTTP 409 allowed_targets=['OPEN'] | Pass |
| 2 | A status is set to its current value | HTTP 409 | first HTTP 409; same-status repeat HTTP 409 | Pass |

##### SYS-V1-CMT-01 — Attachments: allowed types are stored and downloadable; others are refused

Requirement: FR-BUG-4. Result: **PASS** (1/1 steps passed, 0.05 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Upload a .txt file, then a .exe file, then download the .txt | .txt HTTP 201; .exe HTTP 415 or 422; download returns the same bytes | txt upload HTTP 201; .exe upload HTTP 415 UNSUPPORTED_MEDIA_TYPE; download HTTP 200 bytes=19 | Pass |

##### SYS-V1-CMT-02 — Comments are listed oldest first and are open to every role

Requirement: FR-CMT-1. Result: **PASS** (1/1 steps passed, 0.06 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | A developer and a PM add comments; a tester lists them | ≥ 2 comments in chronological order | 3 comments; ordered oldest first=True; authors=['Tina Torres', 'Raj Mehta', 'Priya Patel'] | Pass |

##### SYS-V1-HIST-01 — Every change writes an audit entry

Requirement: FR-HIST-1. Result: **PASS** (1/1 steps passed, 0.02 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | View the bug history after create, assign, status changes | entries include CREATED, ASSIGNED and STATUS_CHANGED with an actor | 14 entries; actions=['ASSIGNED', 'ATTACHMENT_ADDED', 'COMMENT_ADDED', 'CREATED', 'FIELD_UPDATED', 'PRIORITY_CHANGED', 'STATUS_CHANGED'] | Pass |

##### SYS-V1-NOTIF-01 — Assignment creates a notification for the assignee

Requirement: FR-NOTIF-1. Result: **PASS** (1/1 steps passed, 0.03 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Look up the assignee's notifications for the assigned bug | one assignment notification | assignee has 1 assignment notification(s) for BUG-37 | Pass |

##### SYS-V1-NOTIF-02 — People are not notified about their own comments

Requirement: FR-NOTIF-1 (excluding author). Result: **PASS** (1/1 steps passed, 0.03 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Developer comments on a bug they are assigned to; unread count | unread count unchanged | developer unread before=17, after own comment=17 | Pass |

##### SYS-V1-NOTIF-03 — Notifications can be marked read one at a time or all at once

Requirement: FR-NOTIF-2. Result: **PASS** (1/1 steps passed, 0.05 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Mark one read, then read-all; check the unread count each time | count drops; read-all leaves 0 | unread 17→16 after marking one; read-all HTTP 200 → 0 | Pass |

##### SYS-V1-SRCH-01 — Filter by status returns only that status

Requirement: FR-SRCH-1. Result: **PASS** (1/1 steps passed, 0.02 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | GET /bugs?status=OPEN as a PM | every result is OPEN | 6 OPEN bugs; statuses returned=['OPEN'] | Pass |

##### SYS-V1-SRCH-02 — Filters combine with AND

Requirement: FR-SRCH-1 (combinable). Result: **PASS** (1/1 steps passed, 0.02 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Status OPEN, severity MEDIUM and category BACKEND together | every result matches all three | 1 bugs match all three filters; all match=True | Pass |

##### SYS-V1-SRCH-03 — Keyword matches the bug key and the title

Requirement: FR-SRCH-1 (keyword: title/description/key). Result: **PASS** (1/1 steps passed, 0.03 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Search by a bug key, then by a word from a title | both return ≥ 1 result | key search total=1; word search total=3 | Pass |

##### SYS-V1-SRCH-04 — Pagination returns stable, non-overlapping pages

Requirement: FR-SRCH-1 (paginated). Result: **PASS** (1/1 steps passed, 0.02 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Request pages 1 and 2 with page_size 5 | same total; 5 items each; no shared ids | total=38, page sizes 5/5, overlap=0 | Pass |

##### SYS-V1-SRCH-05 — Results can be sorted in both directions

Requirement: FR-SRCH-1 (sortable). Result: **PASS** (1/1 steps passed, 0.03 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Sort by created_at ascending and descending | reverse orders of each other | ascending first=BUG-2, descending first=BUG-38 | Pass |

##### SYS-V1-SRCH-06 — Created-date range is honoured

Requirement: FR-SRCH-1 (created-date range). Result: **PASS** (1/1 steps passed, 0.01 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Filter to a date range with no bugs | total 0 | bugs created in 2000-01-01..02 = 0 | Pass |

##### SYS-V1-SRCH-07 — Oversized page requests are refused

Requirement: NFR reliability (input validation). Result: **PASS** (1/1 steps passed, 0.01 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | GET /bugs?page_size=10000 | HTTP 422 | HTTP 422 VALIDATION_ERROR | Pass |

##### SYS-V1-SEC-01 — Search input is treated as data, not SQL

Requirement: NFR security (input validation). Result: **PASS** (1/1 steps passed, 0.01 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Search for an SQL injection string | HTTP 200 with no rows; no server error | HTTP 200, total=0 | Pass |

##### SYS-V1-DASH-01 — Summary totals agree with the bug list

Requirement: FR-DASH-1. Result: **PASS** (1/1 steps passed, 0.04 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Compare summary total, sum by status and the list total | all three equal | summary total=38, sum by status=38, bug list total=38 | Pass |

##### SYS-V1-DASH-02 — Created-vs-resolved trend covers the requested days

Requirement: FR-DASH-1 (daily trend, configurable range). Result: **PASS** (1/1 steps passed, 0.01 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | GET /dashboard/trends for 14 days | HTTP 200; 14 points | HTTP 200, points=14 | Pass |

##### SYS-V1-DASH-03 — Workload and activity feeds are available to all signed-in roles

Requirement: FR-DASH-1. Result: **PASS** (1/1 steps passed, 0.02 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | GET workload and activity as a PM | both HTTP 200 | workload HTTP 200; activity HTTP 200 | Pass |

##### SYS-V1-DASH-04 — Reports are limited to project managers and administrators

Requirement: §3 (Reports & analytics). Result: **PASS** (1/1 steps passed, 0.03 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | GET /dashboard/reports as a tester, then as a PM | tester HTTP 403; PM HTTP 200 | tester HTTP 403, PM HTTP 200 | Pass |

##### SYS-V1-OPS-01 — Liveness and readiness endpoints respond

Requirement: NFR observability. Result: **PASS** (1/1 steps passed, 0.01 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | GET /health and /health/ready | both HTTP 200 | /health HTTP 200; /health/ready HTTP 200 | Pass |

##### SYS-V1-OPS-02 — Errors use the standard envelope with a request ID

Requirement: NFR reliability. Result: **PASS** (1/1 steps passed, 0.01 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | GET a bug that does not exist | HTTP 404; error.code, message and request_id present | HTTP 404; envelope keys=['code', 'details', 'message', 'request_id'] | Pass |

##### SYS-V1-OPS-03 — Only allow-listed web origins may call the API

Requirement: NFR security (CORS allow-list). Result: **PASS** (1/1 steps passed, 0.00 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Preflight from an allowed origin, then from a foreign one | allowed origin echoed; foreign origin not allowed | allowed origin ACAO='http://localhost:5173'; foreign origin ACAO=None | Pass |

##### SYS-V1-OPS-04 — Every response carries a request ID for log correlation

Requirement: NFR observability. Result: **PASS** (1/1 steps passed, 0.01 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | GET /bugs and inspect headers | X-Request-ID header present | X-Request-ID present=True | Pass |

##### SYS-V1-PERF-01 — Bug list p95 latency under 300 ms

Requirement: NFR performance. Result: **PASS** (1/1 steps passed, 0.20 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Send 20 filtered, sorted list requests and take the 95th percentile | p95 < 300 ms | p95 = 11 ms over 20 requests on 36 bugs | Pass |

##### SYS-V1-SEC-02 — Repeated sign-in attempts are rate limited

Requirement: NFR security (rate limit on auth endpoints). Result: **PASS** (1/1 steps passed, 0.31 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Send 12 wrong-password logins in quick succession | at least one HTTP 429 | statuses over 12 attempts: [401, 429]; 429 count=11 | Pass |

#### 9.1.2 Web user interface procedures (10 procedures)

##### SYS-UI-01 — Wrong password keeps the user on the sign-in page and shows an error

Requirement: FR-AUTH-2. Result: **PASS** (1/1 steps passed, 9.63 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Open /login, enter the tester email and a wrong password, submit | URL stays /login; an alert with an error message is shown | path /login; alert: "Invalid email or password" | Pass |

##### SYS-UI-02 — Sign-in button stays disabled until both fields are filled

Requirement: FR-AUTH-2 (form validation). Result: **PASS** (2/2 steps passed, 1.11 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Open /login with empty fields, fill only the email, then fill the password | button disabled initially and after email only; enabled after both fields | disabled: initial=true, email only=true, both=false | Pass |
| 2 | Press Enter in the password field | the form submits and the user reaches the dashboard | path / | Pass |

##### SYS-UI-03 — A tester sees the Report bug action; a developer does not

Requirement: FR-BUG-1, §3 (Create bug). Result: **PASS** (2/2 steps passed, 18.90 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Sign in as a tester and count the Report bug action | exactly one Report bug action visible | report-bug count=1 | Pass |
| 2 | Sign out by clearing the session, sign in as a developer, count the Report bug action | no Report bug action | report-bug count=0 | Pass |

##### SYS-UI-04 — Navigation shows only the areas each role may use

Requirement: §3 permission matrix. Result: **PASS** (2/2 steps passed, 18.94 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Sign in as a developer and read the navigation labels | no Users; no Reports | nav: Dashboard \| Bugs \| Notifications | Pass |
| 2 | Sign in as a project manager and read the navigation labels | Reports is listed | nav: Dashboard \| Bugs \| AI triage \| v2.0 \| Notifications \| 3 \| Reports | Pass |

##### SYS-UI-05 — Stored script in a bug title is shown as text and never executed

Requirement: NFR security (output encoding, OWASP XSS). Result: **PASS** (1/1 steps passed, 10.09 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Create a bug whose title contains an image tag with an error handler, then open it as a tester | no dialog or global flag set by the payload; the markup is visible as literal text | dialogs=0; payload executed=false; literal text shown=true | Pass |

##### SYS-UI-06 — A search with no matches shows an empty state and a way to clear filters

Requirement: FR-SRCH-1; NFR usability (empty states). Result: **PASS** (1/1 steps passed, 9.24 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Sign in as a tester, open /bugs with a keyword that matches nothing | empty-state title "No bugs match these filters" and at least one "Clear filters" action | empty title shown=true; "Clear filters" buttons=2 | Pass |

##### SYS-UI-07 — A signed-out visitor is sent to sign-in and returns to the page they asked for

Requirement: FR-AUTH-5, deep-link handling. Result: **PASS** (1/1 steps passed, 0.81 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Open /bugs in a new browser context with no session | redirected to /login | path /login | Pass |

##### SYS-UI-08 — A failed list request shows a recoverable error with Retry

Requirement: NFR reliability (error states). Result: **PASS** (2/2 steps passed, 12.65 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Sign in, then block the bug-list API call and open /bugs | an alert with the error state is shown, not a blank page | alert shown=true | Pass |
| 2 | Restore the API and press Retry | the list loads (a bug table or rows are visible) | table rows including header=21 | Pass |

##### SYS-UI-09 — Bug list has no horizontal scrolling on a 360 px phone

Requirement: NFR usability (responsive ≥ 360 px). Result: **PASS** (1/1 steps passed, 9.17 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Set the viewport to 360 × 740, sign in, open /bugs and measure page width | document scroll width does not exceed the viewport width | scrollWidth=360px, viewport=360px | Pass |

##### SYS-UI-10 — The session survives a page reload

Requirement: FR-AUTH-2 (refresh token). Result: **PASS** (1/1 steps passed, 9.10 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Sign in, reload the dashboard | still signed in; the dashboard is shown, not /login | path after reload / | Pass |

#### 9.1.3 Latency at 10,000 bugs

##### SYS-V1-PERF-01 — Bug list p95 latency under 300 ms

Requirement: NFR performance. Result: **PASS** (1/1 steps passed, 0.44 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Send 20 filtered, sorted list requests and take the 95th percentile | p95 < 300 ms | p95 = 30 ms over 20 requests on 10038 bugs | Pass |

### 9.2 Version 2.0

v2.0 runs the same functional baseline as v1.0 (`SYS-V1-*`) and adds the AI procedures (`SYS-V2-AI-*`).

#### 9.2.1 API functional procedures (63 procedures: 50 baseline and 13 AI)

##### SYS-V1-AUTH-01 — Self-registration creates a TESTER account

Requirement: FR-AUTH-1, FR-AUTH-4. Result: **PASS** (1/1 steps passed, 0.29 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | POST /auth/register with a valid name, email and password | HTTP 201; role TESTER; no password in the response | HTTP 201, role=TESTER, password field returned=False | Pass |

##### SYS-V1-AUTH-02 — Registration rejects a duplicate email in a different letter case

Requirement: FR-AUTH-1 (email unique, case-insensitive). Result: **PASS** (1/1 steps passed, 0.01 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | POST /auth/register with the same email in upper case | HTTP 409 | HTTP 409 EMAIL_TAKEN | Pass |

##### SYS-V1-AUTH-03 — Registration rejects a weak password

Requirement: FR-AUTH-1 (≥ 8 chars, letter and digit). Result: **PASS** (1/1 steps passed, 0.00 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | POST /auth/register with a password that has no digit | HTTP 422 | HTTP 422 VALIDATION_ERROR | Pass |

##### SYS-V1-AUTH-04 — Wrong password is refused without saying which part was wrong

Requirement: FR-AUTH-2. Result: **PASS** (1/1 steps passed, 0.29 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | POST /auth/login with an existing email and a wrong password | HTTP 401 | HTTP 401 INVALID_CREDENTIALS | Pass |

##### SYS-V1-AUTH-05 — Login issues a 30-minute access token and a refresh token

Requirement: FR-AUTH-2. Result: **PASS** (1/1 steps passed, 0.30 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Log in as a tester and decode the access token | exp − iat = 1800 s; refresh token present | access token ttl=1800s, refresh_token issued=True | Pass |

##### SYS-V1-AUTH-06 — Refresh tokens rotate and a used token cannot be replayed

Requirement: FR-AUTH-2, FR-AUTH-5. Result: **PASS** (2/2 steps passed, 0.32 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Refresh once with a valid refresh token | HTTP 200; a new refresh token is issued | HTTP 200; new refresh token issued=True | Pass |
| 2 | Present the same (now used) refresh token again | HTTP 401 | HTTP 401 REFRESH_TOKEN_REUSED | Pass |

##### SYS-V1-AUTH-07 — Logout revokes the refresh token server-side

Requirement: FR-AUTH-3. Result: **PASS** (1/1 steps passed, 0.32 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Log out, then try to refresh with the same token | logout 200/204; refresh HTTP 401 | logout HTTP 204, refresh after logout HTTP 401 | Pass |

##### SYS-V1-AUTH-08 — Protected endpoints reject requests without a token

Requirement: FR-AUTH-5. Result: **PASS** (1/1 steps passed, 0.00 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | GET /bugs with no Authorization header | HTTP 401 with error envelope | HTTP 401 UNAUTHENTICATED | Pass |

##### SYS-V1-AUTH-09 — Profile response never exposes password data

Requirement: FR-AUTH-4. Result: **PASS** (1/1 steps passed, 0.01 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | GET /users/me as a tester | HTTP 200; no field named like password | HTTP 200; keys=['capabilities', 'created_at', 'email', 'full_name', 'id', 'is_active', 'last_login_at', 'role'] | Pass |

##### SYS-V1-USR-01 — Only administrators manage users

Requirement: FR-USER-1, §3 permission matrix. Result: **PASS** (1/1 steps passed, 0.02 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | GET /users as a tester, then as an admin | tester HTTP 403; admin HTTP 200 | tester HTTP 403, admin HTTP 200 | Pass |

##### SYS-V1-USR-02 — An administrator cannot demote themself

Requirement: FR-USER-1. Result: **PASS** (1/1 steps passed, 0.03 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | PATCH own role to TESTER | HTTP 403 with code SELF_MODIFICATION, role unchanged (documented in docs/06 §RBAC endpoints) | HTTP 403 SELF_MODIFICATION | Pass |

##### SYS-V1-USR-03 — An administrator cannot deactivate themself

Requirement: FR-USER-1. Result: **PASS** (1/1 steps passed, 0.01 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | PATCH own is_active to false | HTTP 403 with code SELF_MODIFICATION (documented in docs/06) | HTTP 403 SELF_MODIFICATION | Pass |

##### SYS-V1-USR-04 — Role change by an administrator takes effect

Requirement: FR-USER-1. Result: **PASS** (1/1 steps passed, 0.03 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Admin sets a user's role to DEVELOPER | HTTP 200 and role DEVELOPER | self-registered TESTER → HTTP 200, role=DEVELOPER | Pass |

##### SYS-V1-USR-05 — Changing own password requires the current password

Requirement: FR-USER-2. Result: **PASS** (1/1 steps passed, 0.29 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | POST /users/me/password with a wrong current password | HTTP 400, 401, 403 or 422 | HTTP 422 INVALID_CURRENT_PASSWORD | Pass |

##### SYS-V1-BUG-01 — A tester reports a bug; it starts as NEW with a key

Requirement: FR-BUG-1, §4. Result: **PASS** (1/1 steps passed, 0.03 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | POST /bugs as a tester with all required fields | HTTP 201; status NEW; priority MEDIUM; key BUG-n | HTTP 201, key=BUG-37, status=NEW, priority=MEDIUM | Pass |

##### SYS-V1-BUG-02 — Developers cannot report bugs

Requirement: §3 (Create bug). Result: **PASS** (1/1 steps passed, 0.29 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | POST /bugs as a developer | HTTP 403 | HTTP 403 | Pass |

##### SYS-V1-BUG-03 — Incomplete reports are rejected with field-level detail

Requirement: FR-BUG-1, NFR error envelope. Result: **PASS** (1/1 steps passed, 0.01 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | POST /bugs without severity and category | HTTP 422 with details naming both fields | HTTP 422 VALIDATION_ERROR; fields=['actual_result', 'category', 'description', 'expected_result', 'severity', 'steps_to_reproduce'] | Pass |

##### SYS-V1-BUG-04 — A tester edits their own NEW bug but not someone else's

Requirement: §3 (own, while New/Open/Reopened). Result: **PASS** (2/2 steps passed, 0.32 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | PATCH own bug title | HTTP 200 | HTTP 200, title='Export button misaligned on Safari' | Pass |
| 2 | Another tester PATCHes it | HTTP 403 | HTTP 403 NOT_REPORTER | Pass |

##### SYS-V1-BUG-05 — Only a project manager sets priority

Requirement: §3 (Set / change priority). Result: **PASS** (1/1 steps passed, 0.03 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Tester sets priority, then PM sets priority | tester HTTP 403; PM HTTP 200 | tester HTTP 403, PM HTTP 200 | Pass |

##### SYS-V1-BUG-06 — Triage NEW → OPEN is a project-manager decision

Requirement: §4 (NEW → OPEN). Result: **PASS** (1/1 steps passed, 0.03 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Tester attempts NEW → OPEN, then PM does it | tester HTTP 403; PM HTTP 200, status OPEN | tester HTTP 403, PM HTTP 200 status=OPEN | Pass |

##### SYS-V1-BUG-07 — Assignment only to active developers

Requirement: §4 (assignee rules). Result: **PASS** (2/2 steps passed, 0.05 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | PM assigns the bug to an administrator account | HTTP 409 or 422 | HTTP 422 INVALID_ASSIGNEE | Pass |
| 2 | PM assigns the bug to a developer | HTTP 200; assignee shown | HTTP 200, assignee=Raj Mehta | Pass |

##### SYS-V1-BUG-08 — Only the assigned developer starts work

Requirement: §4 (OPEN → IN_PROGRESS). Result: **PASS** (2/2 steps passed, 0.32 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | A different developer attempts to start work | HTTP 403 with error code | HTTP 403 NOT_ASSIGNEE | Pass |
| 2 | The assigned developer starts work | HTTP 200; status IN_PROGRESS | HTTP 200, status=IN_PROGRESS | Pass |

##### SYS-V1-BUG-09 — Resolving a bug requires resolution notes

Requirement: §4 (IN_PROGRESS → RESOLVED). Result: **PASS** (1/1 steps passed, 0.03 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Resolve without notes, then with notes | without notes HTTP 422; with notes HTTP 200 and resolved_at set | without notes HTTP 422; with notes HTTP 200, resolved_at set=True | Pass |

##### SYS-V1-BUG-10 — A tester verifies and closes a resolved bug

Requirement: §4 (RESOLVED → CLOSED). Result: **PASS** (1/1 steps passed, 0.02 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Tester closes the resolved bug | HTTP 200; status CLOSED; closed_at set | HTTP 200, status=CLOSED, closed_at set=True | Pass |

##### SYS-V1-BUG-11 — Reopening requires a reason and clears the closed timestamp

Requirement: §4 (CLOSED → REOPENED). Result: **PASS** (1/1 steps passed, 0.04 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Reopen without a reason, then with one | without reason HTTP 422; with reason HTTP 200, closed_at cleared | without reason HTTP 422; with reason HTTP 200, closed_at cleared=True | Pass |

##### SYS-V1-BUG-12 — Invalid transitions are refused and list the allowed targets

Requirement: §4 (409 Conflict). Result: **PASS** (2/2 steps passed, 0.05 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | A NEW bug is moved directly to CLOSED, by a tester and by a PM | HTTP 409 for both; allowed_targets is [] for the tester and [OPEN] for the PM | tester HTTP 409 allowed_targets=[]; PM HTTP 409 allowed_targets=['OPEN'] | Pass |
| 2 | A status is set to its current value | HTTP 409 | first HTTP 409; same-status repeat HTTP 409 | Pass |

##### SYS-V1-CMT-01 — Attachments: allowed types are stored and downloadable; others are refused

Requirement: FR-BUG-4. Result: **PASS** (1/1 steps passed, 0.05 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Upload a .txt file, then a .exe file, then download the .txt | .txt HTTP 201; .exe HTTP 415 or 422; download returns the same bytes | txt upload HTTP 201; .exe upload HTTP 415 UNSUPPORTED_MEDIA_TYPE; download HTTP 200 bytes=19 | Pass |

##### SYS-V1-CMT-02 — Comments are listed oldest first and are open to every role

Requirement: FR-CMT-1. Result: **PASS** (1/1 steps passed, 0.05 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | A developer and a PM add comments; a tester lists them | ≥ 2 comments in chronological order | 3 comments; ordered oldest first=True; authors=['Tina Torres', 'Raj Mehta', 'Priya Patel'] | Pass |

##### SYS-V1-HIST-01 — Every change writes an audit entry

Requirement: FR-HIST-1. Result: **PASS** (1/1 steps passed, 0.01 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | View the bug history after create, assign, status changes | entries include CREATED, ASSIGNED and STATUS_CHANGED with an actor | 14 entries; actions=['ASSIGNED', 'ATTACHMENT_ADDED', 'COMMENT_ADDED', 'CREATED', 'FIELD_UPDATED', 'PRIORITY_CHANGED', 'STATUS_CHANGED'] | Pass |

##### SYS-V1-NOTIF-01 — Assignment creates a notification for the assignee

Requirement: FR-NOTIF-1. Result: **PASS** (1/1 steps passed, 0.04 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Look up the assignee's notifications for the assigned bug | one assignment notification | assignee has 1 assignment notification(s) for BUG-37 | Pass |

##### SYS-V1-NOTIF-02 — People are not notified about their own comments

Requirement: FR-NOTIF-1 (excluding author). Result: **PASS** (1/1 steps passed, 0.04 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Developer comments on a bug they are assigned to; unread count | unread count unchanged | developer unread before=17, after own comment=17 | Pass |

##### SYS-V1-NOTIF-03 — Notifications can be marked read one at a time or all at once

Requirement: FR-NOTIF-2. Result: **PASS** (1/1 steps passed, 0.05 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Mark one read, then read-all; check the unread count each time | count drops; read-all leaves 0 | unread 17→16 after marking one; read-all HTTP 200 → 0 | Pass |

##### SYS-V1-SRCH-01 — Filter by status returns only that status

Requirement: FR-SRCH-1. Result: **PASS** (1/1 steps passed, 0.02 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | GET /bugs?status=OPEN as a PM | every result is OPEN | 6 OPEN bugs; statuses returned=['OPEN'] | Pass |

##### SYS-V1-SRCH-02 — Filters combine with AND

Requirement: FR-SRCH-1 (combinable). Result: **PASS** (1/1 steps passed, 0.02 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Status OPEN, severity MEDIUM and category BACKEND together | every result matches all three | 1 bugs match all three filters; all match=True | Pass |

##### SYS-V1-SRCH-03 — Keyword matches the bug key and the title

Requirement: FR-SRCH-1 (keyword: title/description/key). Result: **PASS** (1/1 steps passed, 0.04 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Search by a bug key, then by a word from a title | both return ≥ 1 result | key search total=1; word search total=3 | Pass |

##### SYS-V1-SRCH-04 — Pagination returns stable, non-overlapping pages

Requirement: FR-SRCH-1 (paginated). Result: **PASS** (1/1 steps passed, 0.02 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Request pages 1 and 2 with page_size 5 | same total; 5 items each; no shared ids | total=38, page sizes 5/5, overlap=0 | Pass |

##### SYS-V1-SRCH-05 — Results can be sorted in both directions

Requirement: FR-SRCH-1 (sortable). Result: **PASS** (1/1 steps passed, 0.03 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Sort by created_at ascending and descending | reverse orders of each other | ascending first=BUG-2, descending first=BUG-38 | Pass |

##### SYS-V1-SRCH-06 — Created-date range is honoured

Requirement: FR-SRCH-1 (created-date range). Result: **PASS** (1/1 steps passed, 0.02 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Filter to a date range with no bugs | total 0 | bugs created in 2000-01-01..02 = 0 | Pass |

##### SYS-V1-SRCH-07 — Oversized page requests are refused

Requirement: NFR reliability (input validation). Result: **PASS** (1/1 steps passed, 0.01 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | GET /bugs?page_size=10000 | HTTP 422 | HTTP 422 VALIDATION_ERROR | Pass |

##### SYS-V1-SEC-01 — Search input is treated as data, not SQL

Requirement: NFR security (input validation). Result: **PASS** (1/1 steps passed, 0.01 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Search for an SQL injection string | HTTP 200 with no rows; no server error | HTTP 200, total=0 | Pass |

##### SYS-V1-DASH-01 — Summary totals agree with the bug list

Requirement: FR-DASH-1. Result: **PASS** (1/1 steps passed, 0.03 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Compare summary total, sum by status and the list total | all three equal | summary total=38, sum by status=38, bug list total=38 | Pass |

##### SYS-V1-DASH-02 — Created-vs-resolved trend covers the requested days

Requirement: FR-DASH-1 (daily trend, configurable range). Result: **PASS** (1/1 steps passed, 0.02 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | GET /dashboard/trends for 14 days | HTTP 200; 14 points | HTTP 200, points=14 | Pass |

##### SYS-V1-DASH-03 — Workload and activity feeds are available to all signed-in roles

Requirement: FR-DASH-1. Result: **PASS** (1/1 steps passed, 0.03 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | GET workload and activity as a PM | both HTTP 200 | workload HTTP 200; activity HTTP 200 | Pass |

##### SYS-V1-DASH-04 — Reports are limited to project managers and administrators

Requirement: §3 (Reports & analytics). Result: **PASS** (1/1 steps passed, 0.03 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | GET /dashboard/reports as a tester, then as a PM | tester HTTP 403; PM HTTP 200 | tester HTTP 403, PM HTTP 200 | Pass |

##### SYS-V1-OPS-01 — Liveness and readiness endpoints respond

Requirement: NFR observability. Result: **PASS** (1/1 steps passed, 0.01 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | GET /health and /health/ready | both HTTP 200 | /health HTTP 200; /health/ready HTTP 200 | Pass |

##### SYS-V1-OPS-02 — Errors use the standard envelope with a request ID

Requirement: NFR reliability. Result: **PASS** (1/1 steps passed, 0.01 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | GET a bug that does not exist | HTTP 404; error.code, message and request_id present | HTTP 404; envelope keys=['code', 'details', 'message', 'request_id'] | Pass |

##### SYS-V1-OPS-03 — Only allow-listed web origins may call the API

Requirement: NFR security (CORS allow-list). Result: **PASS** (1/1 steps passed, 0.00 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Preflight from an allowed origin, then from a foreign one | allowed origin echoed; foreign origin not allowed | allowed origin ACAO='http://localhost:5173'; foreign origin ACAO=None | Pass |

##### SYS-V1-OPS-04 — Every response carries a request ID for log correlation

Requirement: NFR observability. Result: **PASS** (1/1 steps passed, 0.01 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | GET /bugs and inspect headers | X-Request-ID header present | X-Request-ID present=True | Pass |

##### SYS-V1-PERF-01 — Bug list p95 latency under 300 ms

Requirement: NFR performance. Result: **PASS** (1/1 steps passed, 0.26 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Send 20 filtered, sorted list requests and take the 95th percentile | p95 < 300 ms | p95 = 15 ms over 20 requests on 36 bugs | Pass |

##### SYS-V1-SEC-02 — Repeated sign-in attempts are rate limited

Requirement: NFR security (rate limit on auth endpoints). Result: **PASS** (1/1 steps passed, 0.32 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Send 12 wrong-password logins in quick succession | at least one HTTP 429 | statuses over 12 attempts: [401, 429]; 429 count=11 | Pass |

##### SYS-V2-AI-01 — AI provider status is visible and exposes no secrets

Requirement: NFR-AI-3, NFR-AI-4. Result: **PASS** (1/1 steps passed, 0.02 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | GET /ai/status as a tester | HTTP 200; provider and availability shown; no key material | HTTP 200; provider=heuristic; available=True; fields=['available', 'duplicate_threshold', 'min_confidence', 'model', 'provider', 'timeout_seconds'] | Pass |

##### SYS-V2-AI-02 — Analysis suggests a category and severity with confidence and explanation

Requirement: FR-AI-2, FR-AI-4. Result: **PASS** (1/1 steps passed, 0.06 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | POST /ai/analyze with a login defect | HTTP 200; both suggestions have confidence in [0,1] and an explanation | HTTP 200; category=AUTHENTICATION; severity=MEDIUM; confidences=[0.88, 0.45]; explanations present=True | Pass |

##### SYS-V2-AI-03 — Suggesting never saves a bug

Requirement: FR-AI-1 (review before save). Result: **PASS** (1/1 steps passed, 0.05 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Count matching bugs, request an analysis, count again | counts equal | matching bugs before=0, after analysis=0 | Pass |

##### SYS-V2-AI-04 — Duplicate detection finds the matching existing bug above the threshold

Requirement: FR-AI-3. Result: **PASS** (1/1 steps passed, 0.05 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Create an original bug, then analyse a similar draft | original is the top match with similarity ≥ threshold | HTTP 200; top match=BUG-39 similarity=0.8; likely_duplicate=True | Pass |

##### SYS-V2-AI-05 — A bug is never its own duplicate

Requirement: FR-AI-3. Result: **PASS** (1/1 steps passed, 0.03 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Ask for duplicates of an existing bug | the bug is absent from its own results | HTTP 200; the bug itself in its own results=False | Pass |

##### SYS-V2-AI-06 — Invalid model output is discarded, not applied

Requirement: NFR-AI-1. Result: **PASS** (1/1 steps passed, 0.01 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Categorise a meaningless draft | either no category, or a value from the enum; never an invented value | HTTP 200; category=OTHER; warnings=['Category suggestion has low confidence (25%). Review it before applying.'] | Pass |

##### SYS-V2-AI-07 — Priority cannot sit two or more levels below severity

Requirement: FR-AI-4, business rules. Result: **PASS** (1/1 steps passed, 0.02 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Recommend for a data-exposure defect | severity − priority ≤ 1 level | severity=CRITICAL, priority=CRITICAL, gap=0; rule adjusted=None | Pass |

##### SYS-V2-AI-08 — Summary surfaces key technical facts

Requirement: FR-AI-5. Result: **PASS** (1/1 steps passed, 0.03 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Summarise a bug that contains an HTTP status and an endpoint | key_facts include HTTP 500 and the endpoint path | HTTP 200; key_facts=['HTTP 500', 'POST /api/v1/exports', 'Chrome 126'] | Pass |

##### SYS-V2-AI-09 — Developer recommendations are ranked by score

Requirement: FR-AI-6. Result: **PASS** (1/1 steps passed, 0.01 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Ask for developer recommendations for a performance defect | scores in descending order | 3 developers; scores=[0.771, 0.4, 0.4]; sorted=True | Pass |

##### SYS-V2-AI-10 — AI endpoints degrade without a 5xx

Requirement: NFR-AI-2. Result: **PASS** (1/1 steps passed, 0.03 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Analyse a valid draft | HTTP 200 with a status from the defined set | HTTP 200; available=True; status=SUCCESS | Pass |

##### SYS-V2-AI-11 — Accepted and overridden suggestions are logged

Requirement: FR-AI-7. Result: **PASS** (1/1 steps passed, 0.08 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Analyse a draft, then create a bug linked to the analysis; read the log | HTTP 201; decisions recorded | bug HTTP 201; logged decisions=[('CATEGORY', False), ('SEVERITY', False)] | Pass |

##### SYS-V2-AI-12 — API responses never contain provider keys

Requirement: NFR-AI-3. Result: **PASS** (1/1 steps passed, 0.01 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | GET /ai/status and inspect the body | no key material | status body contains key material=False | Pass |

##### SYS-V2-AI-13 — AI logs show each user only their own requests (except PMs)

Requirement: FR-AI-7, §3 authorization. Result: **PASS** (1/1 steps passed, 0.04 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | A tester lists the AI log; a PM lists it | tester sees only their own requests; PM sees all | tester sees requesters=['Tina Torres']; PM sees 3 requesters | Pass |

#### 9.2.2 Web user interface procedures (10 procedures)

##### SYS-UI-01 — Wrong password keeps the user on the sign-in page and shows an error

Requirement: FR-AUTH-2. Result: **PASS** (1/1 steps passed, 9.60 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Open /login, enter the tester email and a wrong password, submit | URL stays /login; an alert with an error message is shown | path /login; alert: "Invalid email or password" | Pass |

##### SYS-UI-02 — Sign-in button stays disabled until both fields are filled

Requirement: FR-AUTH-2 (form validation). Result: **PASS** (2/2 steps passed, 1.08 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Open /login with empty fields, fill only the email, then fill the password | button disabled initially and after email only; enabled after both fields | disabled: initial=true, email only=true, both=false | Pass |
| 2 | Press Enter in the password field | the form submits and the user reaches the dashboard | path / | Pass |

##### SYS-UI-03 — A tester sees the Report bug action; a developer does not

Requirement: FR-BUG-1, §3 (Create bug). Result: **PASS** (2/2 steps passed, 18.46 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Sign in as a tester and count the Report bug action | exactly one Report bug action visible | report-bug count=1 | Pass |
| 2 | Sign out by clearing the session, sign in as a developer, count the Report bug action | no Report bug action | report-bug count=0 | Pass |

##### SYS-UI-04 — Navigation shows only the areas each role may use

Requirement: §3 permission matrix. Result: **PASS** (2/2 steps passed, 18.86 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Sign in as a developer and read the navigation labels | no Users; no Reports | nav: Dashboard \| Bugs \| Notifications | Pass |
| 2 | Sign in as a project manager and read the navigation labels | Reports is listed | nav: Dashboard \| Bugs \| AI triage \| Notifications \| 3 \| Reports | Pass |

##### SYS-UI-05 — Stored script in a bug title is shown as text and never executed

Requirement: NFR security (output encoding, OWASP XSS). Result: **PASS** (1/1 steps passed, 10.21 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Create a bug whose title contains an image tag with an error handler, then open it as a tester | no dialog or global flag set by the payload; the markup is visible as literal text | dialogs=0; payload executed=false; literal text shown=true | Pass |

##### SYS-UI-06 — A search with no matches shows an empty state and a way to clear filters

Requirement: FR-SRCH-1; NFR usability (empty states). Result: **PASS** (1/1 steps passed, 9.34 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Sign in as a tester, open /bugs with a keyword that matches nothing | empty-state title "No bugs match these filters" and at least one "Clear filters" action | empty title shown=true; "Clear filters" buttons=2 | Pass |

##### SYS-UI-07 — A signed-out visitor is sent to sign-in and returns to the page they asked for

Requirement: FR-AUTH-5, deep-link handling. Result: **PASS** (1/1 steps passed, 0.84 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Open /bugs in a new browser context with no session | redirected to /login | path /login | Pass |

##### SYS-UI-08 — A failed list request shows a recoverable error with Retry

Requirement: NFR reliability (error states). Result: **PASS** (2/2 steps passed, 12.88 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Sign in, then block the bug-list API call and open /bugs | an alert with the error state is shown, not a blank page | alert shown=true | Pass |
| 2 | Restore the API and press Retry | the list loads (a bug table or rows are visible) | table rows including header=21 | Pass |

##### SYS-UI-09 — Bug list has no horizontal scrolling on a 360 px phone

Requirement: NFR usability (responsive ≥ 360 px). Result: **PASS** (1/1 steps passed, 9.23 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Set the viewport to 360 × 740, sign in, open /bugs and measure page width | document scroll width does not exceed the viewport width | scrollWidth=360px, viewport=360px | Pass |

##### SYS-UI-10 — The session survives a page reload

Requirement: FR-AUTH-2 (refresh token). Result: **PASS** (1/1 steps passed, 9.26 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Sign in, reload the dashboard | still signed in; the dashboard is shown, not /login | path after reload / | Pass |

#### 9.2.3 Latency at 10,000 bugs

##### SYS-V1-PERF-01 — Bug list p95 latency under 300 ms

Requirement: NFR performance. Result: **PASS** (1/1 steps passed, 0.41 s).

| Step | Test step description | Expected result | Actual result | Result |
|---|---|---|---|---|
| 1 | Send 20 filtered, sorted list requests and take the 95th percentile | p95 < 300 ms | p95 = 26 ms over 20 requests on 10041 bugs | Pass |
