# Software Test Report: Bug Tracker, Versions 1.0.0 and 2.0 (System Level)

| Item | Value |
|---|---|
| Document | `docs/system-test/02-system-test-report.md` |
| Plan | `01-system-test-plan.md` (procedures, environments, entry and exit criteria) |
| Setup and versions | `03-software-and-setup.md` |
| Executed | 7 December 2026 |
| Raw results | `docs/system-test/results/*.json` (step-level actual results) |

## 1. Summary

| Version | API procedures | API steps | Web UI procedures | Latency at 10,000 bugs | Verdict |
|---|---|---|---|---|---|
| v1.0.0 | 50 of 50 pass | 55 of 55 pass | 10 of 10 pass | p95 30 ms (limit 300 ms) | Pass for the procedures executed. Coverage gaps in section 6. |
| v2.0 | 63 of 63 pass (50 baseline, 13 AI) | 68 of 68 pass | 10 of 10 pass | p95 26 ms (limit 300 ms) | Pass for the procedures executed. Coverage gaps and two weak AI checks in section 6. |

Every procedure in the plan was executed and recorded. No procedure failed on the final run. Earlier runs failed for test-harness reasons (section 5) and were corrected and rerun. No product defect was confirmed in this test cycle.

This is a pass for the scripted system procedures. It is not a claim that the product is fully tested; section 6 lists what the procedures do not cover.

## 2. Methodology for selecting test cases

Test cases were selected in six steps. Each step is tied to a source in the project documents, so a reviewer can check the selection against them.

1. **Requirement decomposition.** Every requirement identifier in `docs/01-requirements-analysis.md` (FR-AUTH, FR-USER, FR-BUG, FR-CMT, FR-HIST, FR-NOTIF, FR-SRCH, FR-DASH, FR-AI, NFR-AI and the non-functional requirements) was listed. Each procedure cites the identifiers it exercises, so coverage can be traced in both directions (section 3).
2. **Permission matrix.** Section 3 of the requirements defines what each role may do. Each role was checked against the actions that matter most: create, edit, triage, assign, start, resolve, close, reopen, manage users, view reports and see AI logs. Allowed and denied cells were both tested, because a permission defect usually shows up as an unexpected allow or deny.
3. **State-transition coverage.** Section 4 defines the bug lifecycle as eight allowed transitions plus the rule that any other transition is refused with HTTP 409. Procedures cover the forward path, the reopen path, the role and assignee restrictions, the notes and reason requirements, and invalid and same-status transitions. Section 6 lists the three transitions not exercised.
4. **Boundary and negative cases.** Each input rule was tested at its boundary where one exists: passwords that lack a digit, a page size above the limit, missing mandatory fields, a file type outside the allowed list, a wrong current password and a wrong sign-in password.
5. **Error guessing for risk areas.** Known risk patterns were tested directly: a refresh token replayed after rotation, a logout followed by refresh, a user demoting or deactivating themselves, a stored script in a bug title, an SQL-style search string, sign-in brute force, a foreign CORS origin, and AI output that is invalid or that would produce an inconsistent priority.
6. **Non-functional and scale checks.** Error envelope and request IDs, health endpoints, the allow-listed CORS origins, and the bug list p95 latency measured on 10,000 bugs. The scale figure is the one that matters for the requirement, because the functional run uses only 36 bugs.

Prioritisation followed risk. Authentication, permissions, state transitions and security were tested first and most thoroughly. Presentation details were tested where they carried a requirement (for example, the 360 px layout and the empty state).

### 2.1 Why the coverage is judged adequate

Adequacy is judged by two tests. First, every requirement that changes behaviour a user relies on has at least one procedure that would fail if the behaviour broke. Second, most of the highest-risk areas have more than one procedure, with a positive and a negative case each. The coverage matrix in section 3 shows where the first test is met in full and where it is met only in part. Where it is met only in part, section 6 records the gap instead of treating the requirement as covered.

## 3. Coverage matrix

Coverage ratings: **Full** means the requirement's stated rules are each exercised by at least one procedure with an expected result. **Partial** means some rules are exercised and others are not. **Weak** means a procedure exists but its check would pass even if the behaviour were wrong (see section 6).

| Requirement | Summary | Procedures | v1.0.0 | v2.0 |
|---|---|---|---|---|
| FR-AUTH-1 | Registration, unique email, password rules | AUTH-01, AUTH-02, AUTH-03 | Full | Full |
| FR-AUTH-2 | Sign-in, token lifetime, refresh | AUTH-04, AUTH-05, AUTH-06 | Full | Full |
| FR-AUTH-3 | Sign-out revokes the refresh token | AUTH-07 | Full | Full |
| FR-AUTH-4 | Profile never exposes secrets | AUTH-01, AUTH-09 | Full | Full |
| FR-AUTH-5 | Refresh rotation, replay refused, protected endpoints | AUTH-06, AUTH-08 | Full | Full |
| FR-USER-1 | Administrators manage users; self-change refused | USR-01 to USR-04 | Full | Full |
| FR-USER-2 | Change own password | USR-05 | Partial (wrong current password only; successful change not tested) | Partial |
| FR-BUG-1 | Create, view and edit bugs per the permission matrix | BUG-01 to BUG-05 | Full | Full |
| FR-BUG-2 | Assign and reassign (active developers only) | BUG-07, BUG-08 | Partial (reassignment not tested) | Partial |
| FR-BUG-3 | Status transitions per section 4 | BUG-06, BUG-08 to BUG-12 | Partial (5 of 8 edges, section 6) | Partial |
| FR-BUG-4 | Upload, list and download attachments | CMT-01 | Partial (allowed and refused types; size limit not tested) | Partial |
| FR-CMT-1 | Add and list comments in order | CMT-02 | Full | Full |
| FR-HIST-1 | History row for each change | HIST-01 | Partial (event names only; old and new values not checked) | Partial |
| FR-NOTIF-1 | Notifications on assignment, status change, comment and reopen | NOTIF-01, NOTIF-02 | Partial (status change, reopen and reassignment not tested) | Partial |
| FR-NOTIF-2 | Mark one or all as read; unread count | NOTIF-03 | Full | Full |
| FR-SRCH-1 | Filters, keyword, pagination, sorting, date range | SRCH-01 to SRCH-07, SEC-01 | Partial (severity, priority, assignee and category not filtered individually) | Partial |
| FR-DASH-1 | Totals, critical count, workload, trend, activity | DASH-01 to DASH-03 | Partial (critical count and workload values not checked) | Partial |
| Permission matrix (section 3) | Role checks on the sampled actions | USR-01, BUG-02, BUG-04, BUG-05, BUG-06, BUG-08, DASH-04, AI-13 | Partial (sampled cells, not every cell) | Partial |
| NFR security | Input handling, brute-force limit, CORS, no secrets, output encoding | SEC-01, SEC-02, OPS-03, AUTH-08, AUTH-09, UI-05 | Full | Full |
| NFR reliability | Standard error envelope, input refusal, recoverable UI errors | OPS-02, SRCH-07, BUG-03, UI-08 | Full | Full |
| NFR observability | Health endpoints, request IDs | OPS-01, OPS-04 | Full | Full |
| NFR performance | Bug list p95 under 300 ms | PERF-01 (functional and 10,000-bug runs) | Partial (one endpoint, 20 sequential requests) | Partial |
| NFR usability (web) | Empty state, validation feedback, responsive layout, session persistence | UI-02, UI-06, UI-07, UI-09, UI-10 | Partial | Partial |
| NFR maintainability, testability | Code structure and test suites | Not a system-level property | Not tested here (covered by the automated suites in `docs/test-reports/`) | Not tested here |
| FR-AI-1 | Analysis before save; user reviews first | AI-03 | n/a | Weak (section 6) |
| FR-AI-2 | Category with confidence 0 to 1 | AI-02, AI-06 | n/a | Full |
| FR-AI-3 | Duplicate detection with similarity score | AI-04, AI-05 | n/a | Partial (the create-anyway or open-existing choice is in the UI, not tested) |
| FR-AI-4 | Priority and severity with explanation | AI-02, AI-07 | n/a | Full |
| FR-AI-5 | Summary with key technical facts | AI-08 | n/a | Full (one case) |
| FR-AI-6 | Developer recommendations from history and workload | AI-09 | n/a | Partial (scores ordered; not recomputed from database) |
| FR-AI-7 | Suggestions and final decisions persisted | AI-11, AI-13 | n/a | Full |
| NFR-AI-1 | Invalid model output discarded | AI-06 | n/a | Partial (one invalid case) |
| NFR-AI-2 | Timeouts and provider errors degrade to manual entry | AI-10 | n/a | Weak (section 6) |
| NFR-AI-3 | Keys only on the server, never in responses | AI-01, AI-12 | n/a | Full |
| NFR-AI-4 | Provider is configurable | AI-01 | n/a | Partial (only the active provider is checked) |

### 3.1 Count of procedures by area

| Area | v1.0.0 | v2.0 |
|---|---|---|
| Authentication (AUTH) | 9 | 9 |
| User management (USR) | 5 | 5 |
| Bug lifecycle and rules (BUG) | 12 | 12 |
| Comments and attachments (CMT) | 2 | 2 |
| History (HIST) | 1 | 1 |
| Notifications (NOTIF) | 3 | 3 |
| Search (SRCH) and input security (SEC-01) | 8 | 8 |
| Sign-in brute force (SEC-02) | 1 | 1 |
| Dashboard and reports (DASH) | 4 | 4 |
| Operations (OPS) | 4 | 4 |
| Performance (PERF-01, functional data) | 1 | 1 |
| AI (AI) | n/a | 13 |
| **API total** | **50** | **63** |
| Web UI (UI-01 to UI-10) | 10 | 10 |
| Scale (PERF-01 at 10,000 bugs) | 1 | 1 |

## 4. Results

### 4.1 Actual behaviour worth recording

These observations come from the recorded actual results. None is a failure.

- **v1.0.0 shows a placeholder "AI triage" item.** The v1.0.0 tag includes an AI triage page marked "arrives in v2.0" and a navigation item labelled `v2.0` (`frontend/src/pages/OtherPages.tsx` and `frontend/src/components/layout/AppShell.tsx`). The item appears for roles that can create bugs. SYS-UI-04 records it for the project manager (`nav: Dashboard | Bugs | AI triage | v2.0 | Notifications | 3 | Reports`). Whether a placeholder should ship in a release is a product decision. It is noted here because the released v1.0.0 build contains it.
- **Sign-in rate limit confirmed.** SYS-V1-SEC-02 recorded 11 HTTP 429 responses in 12 attempts on both versions.
- **Refresh token reuse is detected.** SYS-V1-AUTH-06 recorded a second use of a rotated refresh token as HTTP 401 `REFRESH_TOKEN_REUSED`.
- **Actor-aware transition errors.** SYS-V1-BUG-12 recorded `allowed_targets=[]` for a tester and `['OPEN']` for a project manager on the same illegal transition.

### 4.2 Scale result

| Version | Bugs in database | Requests | p95 latency | Limit |
|---|---|---|---|---|
| v1.0.0 | 10,038 | 20 filtered and sorted list requests | 30 ms | 300 ms |
| v2.0 | 10,041 | 20 filtered and sorted list requests | 26 ms | 300 ms |

On the functional data (36 bugs) the same measurement gave p95 11 ms on v1.0.0 and 15 ms on v2.0.

The 10,000-bug run was executed with the campaign script (`run_campaign.sh`), which loads the data through the API before measuring.

## 5. Test-expectation corrections

During the first runs, some expectations did not match the system. Each was checked against the specification and documented API contract before any change. In every case the system behaved as the specification says and the expectation was wrong, so the expectation was corrected. These corrections are not product defects.

| Procedure | First expectation | Finding | Correction and source |
|---|---|---|---|
| USR-02, USR-03 | HTTP 409 or 422 for self-demotion and self-deactivation | HTTP 403 `SELF_MODIFICATION` | Expectation changed to 403 `SELF_MODIFICATION`, as documented in `docs/06-authentication-and-rbac.md` (lines 85 and 86) |
| AUTH-07 | Logout without a token returns 204 or 200 | HTTP 401 | The logout endpoint requires authentication. The procedure now sends the access token. Behaviour is correct. |
| AUTH-06 | One check for refresh and replay together | A single check could not show which part failed | Split into two steps: the first refresh (step 1) and the replay of the used token (step 2) |
| BUG-12 | Status code only | Weak check | Now also asserts the actor-aware `allowed_targets` (tester `[]`, project manager `['OPEN']`), verified with a direct request first |
| USR-04 | Admin changes a user's role | Earlier version not kept; the reason for the change was not recorded | Now promotes a freshly self-registered user, found through `GET /api/v1/users?q=` |
| UI-03, UI-04 | Second sign-in in the same browser context | The first session stayed active and the sign-in form did not appear | Harness fix: each role change uses a fresh browser context, and sign-in waits 7 seconds to stay under the rate limit. Not a product defect. |
| UI-06 | Exactly one "Clear filters" button | Two buttons: one in the filter bar, one in the empty state | Relaxed to at least one. The requirement is that a way to clear filters exists, which both buttons provide. A reviewer may prefer the stricter check; see section 6. |
| Notification and history names | Assumed names | Actual names differ | Corrected to the names the API returns (`BUG_ASSIGNED`, unread key `unread`, history actions `CREATED`, `ASSIGNED`, `STATUS_CHANGED`) |

Two runs were also affected by the environment, not the product. The bulk loader hit the sign-in rate limit and was given wait-and-retry handling. A probe request was rate limited and was retried after the window reset. Both were repaired in the test scripts, and the full campaign was rerun from a clean state.

## 6. Limitations and known gaps

### 6.1 Requirement rules not exercised

- **Lifecycle edges (FR-BUG-3).** Three of eight allowed transitions are not exercised: RESOLVED → REOPENED, REOPENED → IN_PROGRESS and REOPENED → OPEN. The invalid-transition check (BUG-12) and the reopen path from CLOSED (BUG-11) are covered.
- **Notifications (FR-NOTIF-1).** Only assignment and the rule that authors are not notified about their own comments are tested. Status-change, reopen, comment-to-reporter and reassignment notifications are not tested.
- **Reassignment (FR-BUG-2).** Reassignment and its notifications to the old and new assignee are not tested.
- **Dashboard values (FR-DASH-1).** The totals check compares summary, status sum and list total with each other. The critical count and per-developer workload values are not checked against the database.
- **History contents (FR-HIST-1).** The procedure checks that the expected event names appear. It does not check that each entry records the actor, the field, and the old and new values.
- **Search fields (FR-SRCH-1).** Severity, priority, assignee and category are not filtered on their own. They appear only in a combined filter (SRCH-02).
- **Attachments (FR-BUG-4).** Size limits are not tested.
- **Own password change (FR-USER-2).** Only the refusal path is tested.
- **Permission matrix.** The matrix is sampled. Not every role-action cell is tested.

### 6.2 Weak checks

- **AI-03 (review before save).** The procedure counts matching bugs before and after an analysis request. Both counts were 0, so the equality holds even if the analysis had saved a bug. The check does not prove what it claims. It should count bugs created by the analysis request, using a title that the analysis would have produced.
- **AI-10 (degradation without 5xx).** The procedure analyses a valid draft. It does not make the provider fail or time out, so it does not show that the system degrades to manual entry (NFR-AI-2). This requirement is not covered.
- **UI-06 (clear filters).** The relaxed check described in section 5.

### 6.3 Scope limits

- **Browser.** Chromium only (Google Chrome for Testing 153). Firefox and Safari are not tested.
- **Latency.** Measured on one endpoint, 20 sequential requests, on one host. Concurrent load is not measured.
- **AI provider.** Only the deterministic `heuristic` provider is used. Behaviour with a real model, including timeouts from a remote service, is not tested.
- **Automation of execution.** The procedures are executed by scripts. The plan does not require automation, but it means the procedures are repeatable only on a host set up as in `03-software-and-setup.md`.

### 6.4 Evidence outside this cycle

The automated suites in `docs/test-reports/` (unit, integration and end-to-end tests, including `v1.0-release-regression.md` and `phase9-ai-features.md`) test many of the rules above in more depth. This cycle adds the black-box view through the running API and the browser, and the scale measurement. It does not replace those suites, and the gaps above are the candidates for extra system procedures in a later cycle.

## 7. Recommended follow-up

1. Add system procedures for the three missing lifecycle edges and for reassignment notifications. These cover the most-used workflow rules that are currently untested at system level.
2. Rewrite AI-03 to count only bugs created by the analysis request.
3. Add a provider-failure procedure for AI-10 (for example, by pointing the provider at an unreachable address with a short timeout) to test NFR-AI-2 directly.
4. Decide whether the placeholder "AI triage" item should remain in the v1.0.0 release (section 4.1).
5. Strengthen UI-06 to check for the empty state's own button, or accept the relaxed check as the stated requirement.

## 8. Verdict

Both versions pass every scripted system procedure in the plan. The procedures are traceable to the requirements, and the recorded actual results match the expected results after the corrections in section 5. The coverage gaps in section 6 are real and are the basis for the follow-up work in section 7. The results support a statement that the listed system procedures pass on v1.0.0 and v2.0. They do not support a statement that the product is fully system tested.
