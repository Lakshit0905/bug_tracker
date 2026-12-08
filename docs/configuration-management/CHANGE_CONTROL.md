# Change Control Procedure

Every change to a baselined configuration item (see `README.md` in this folder) follows this procedure.
A change is anything that alters source code, database migrations, tests, dependency versions,
configuration templates, approved visual baselines or released documentation.

## 1. Roles

| Role | Who (semester project) | Responsibility |
|---|---|---|
| Requester | Anyone: developer, tester, instructor, reviewer | Raises a change request (CR) |
| Change Control Board (CCB) | Project owner (me), acting as approver; the instructor's comments are treated as CCB input | Classifies, approves, defers or rejects CRs; approves merges to `main` and every release tag |
| Implementer | Developer assigned to the CR | Makes the change on its own branch |
| Verifier | Automated test suites + a reviewer other than the code's author where possible | Confirms the change works and broke nothing else |

## 2. Change request lifecycle

```
Submitted → Analysed → Approved ─→ Implemented → Verified → Merged → Closed
                    ↘ Deferred (to a later version)
                    ↘ Rejected (reason recorded)
Verified ✗ (tests fail) → back to Implemented
```

1. **Submit.** The requester opens a GitHub issue with the *Change request* template
   (`.github/ISSUE_TEMPLATE/change_request.md`), or the *Bug report* template for a defect.
   The CR gets the next ID: `CR-NNN` for planned changes, `P<phase>-<n>` for defects found during testing.
2. **Analyse.** The CCB records the classification, the configuration items affected, the impact
   (requirements, database schema, API contract, UI, security, tests to add/update) and the risk.
3. **Decide.** The CCB approves, defers (with target version) or rejects (with reason). Only approved
   CRs may be implemented. The decision and date go in the change register.
4. **Implement** on a dedicated branch cut from `develop` (or from `release/vX` for a release-gate fix):
   `feature/<cr-or-phase>-<name>` or `fix/<defect-id>-<name>`. Commits follow Conventional Commits and
   name the CR/defect ID. Nothing is committed directly to `main` or `develop`.
5. **Verify.** The implementer adds or updates tests that would fail without the change, then runs the
   quality gates (section 4). A failure sends the CR back to *Implemented*; results are never claimed for
   tests that were not run.
6. **Merge.** A pull request (template: `.github/PULL_REQUEST_TEMPLATE.md`) links the CR, lists the gate
   results and is merged with `--no-ff` so the branch remains visible in history.
7. **Close.** The change register entry is completed (branch, merge commit, tests) and the issue is closed.
   If the change is part of a release, it is listed in `CHANGELOG.md`.

## 3. Classification

| Class | Examples | Approval | Required verification |
|---|---|---|---|
| **Major** | New feature, new DB table/migration, API contract change, security or authorisation change | CCB before work starts | Full gate set (section 4) + docs updated |
| **Minor** | Behaviour fix inside one component, UI copy, refactor without behaviour change | CCB (may be recorded at analysis) | Unit/API tests of the area + full regression before merge |
| **Emergency** | Production-breaking or security defect in a released version | CCB may approve verbally; recorded within 24 h | `hotfix/` branch from `main`, full regression, merged to `main` **and** `develop`, patch tag `vX.Y.Z+1` |

## 4. Quality gates (a merge is blocked unless all apply and pass)

| Gate | Command | Applies to |
|---|---|---|
| Lint + format | `ruff check . && ruff format --check .` · `npm run lint` | every change |
| Type check | `npx tsc -b` (frontend) · `npx tsc --noEmit` (e2e) | every change |
| Backend tests (unit, PostgreSQL integration, API) | `python -m pytest` | every change |
| Frontend unit tests | `npx vitest run` | frontend changes |
| End-to-end (API contract, functional, integration, production build, accessibility) | `cd e2e && npm test` | every merge to `develop`/`main` |
| Visual regression | `npm run test:visual` | UI changes; updating a baseline is itself a recorded decision |
| API coverage | every documented operation exercised (`e2e/reports/api-coverage.md`) | API changes |

## 5. Baselines and releases

* **Functional baseline**: approved requirements and architecture (`docs/01`–`03`), commit `2b6d345`.
* **Development baseline**: the head of `develop` — every commit there has passed the gates.
* **Product baselines**: tagged releases on `main` (`v1.0.0`, later `v2.0.0`).

A release is cut as `release/vX.Y` from `develop`; only release-gate fixes go on it. After the release
regression passes and the CCB approves, it is merged to `main` with `--no-ff`, tagged with an annotated
tag `vX.Y.Z`, and merged back into `develop`. Tags are never moved or deleted.

## 6. Status accounting and audits

* `docs/configuration-management/change-register.md` — every CR/defect, its decision, branch, merge and verification.
* `CHANGELOG.md` and `docs/releases/` — what each baseline contains.
* `docs/test-reports/` — test evidence (JUnit XML + reports) per phase and per release.
* Before each release: a **functional audit** (requirements traced to passing tests,
  `docs/11-traceability-matrix.md`) and a **physical audit** (a clean clone of the tag builds and passes the gates).
