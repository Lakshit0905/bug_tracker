# Configuration Management

| Document | Purpose |
|---|---|
| [CHANGE_CONTROL.md](CHANGE_CONTROL.md) | The formal change control procedure: roles, CR lifecycle, classes, quality gates, baselines, releases |
| [change-register.md](change-register.md) | Status accounting: every change request and defect, decision, branch, merge and verification |
| [../04-development-workflow.md](../04-development-workflow.md) | Branch naming, commit convention, Definition of Done |

Templates: `.github/ISSUE_TEMPLATE/change_request.md`, `.github/ISSUE_TEMPLATE/bug_report.md`,
`.github/PULL_REQUEST_TEMPLATE.md`. Publishing to GitHub: `scripts/publish-to-github.sh <repo-url>`.

## Configuration items

Backend source (`backend/app`), migrations (`backend/alembic/versions`), frontend source (`frontend/src`),
tests (`backend/tests`, `frontend/src/__tests__`, `e2e/`), visual baselines, dependency manifests and lock files,
`.env.example`, documentation and test reports, and these templates. Secrets (`.env`) and generated output are
excluded by `.gitignore`.
