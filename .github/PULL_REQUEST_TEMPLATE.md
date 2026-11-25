## Change request
Implements CR-___ / fixes P_-_ <!-- link the issue -->

## What changed
<!-- Summary of the change and the configuration items touched. -->

## Quality gates (paste the real result of each command you ran; never tick a gate you did not run)
- [ ] Lint + format (ruff, oxlint)
- [ ] Type check (tsc)
- [ ] Backend tests: `python -m pytest` → ___ passed
- [ ] Frontend unit: `npx vitest run` → ___ passed
- [ ] E2E: `cd e2e && npm test` → ___ passed, API coverage ___%
- [ ] Visual: `npm run test:visual` (baseline updates explained below)

## Database / contract / config changes
<!-- New migration? New env var (added to .env.example)? OpenAPI change? -->

## Change register
- [ ] `docs/configuration-management/change-register.md` updated
- [ ] `CHANGELOG.md` updated (if user-visible)

## Merge
Merged with `--no-ff` into `develop` (or `main` for a release/hotfix) after CCB approval.
