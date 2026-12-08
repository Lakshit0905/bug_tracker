# Software Inventory and Setup: Bug Tracker v1.0.0 and v2.0

| Item | Value |
|---|---|
| Document | `docs/system-test/03-software-and-setup.md` |
| Applies to | System test cycle of 7 December 2026 (see `01-system-test-plan.md` and `02-system-test-report.md`) |
| Secrets | Values in `backend/.env` are never recorded in this document or in the results. Only variable names are listed. |

## 1. Host platform

| Component | Version | Notes |
|---|---|---|
| Operating system | Ubuntu 24.04 LTS (Linux) | Host used for development and system testing |
| Python | 3.13.18 | Backend runtime and test runner. Created with `python3 -m venv`. |
| Node.js | 22.23.5 | Frontend build and test tooling |
| npm | 10.9.9 | Installs with `npm ci` using each project's lock file |
| PostgreSQL | 16.15 (Ubuntu 16.15-0ubuntu0.24.04.1) | One server, two databases |
| Google Chrome | 153.0.8010.12 (Google Chrome for Testing) | Installed at `/usr/bin/google-chrome`; used by the UI runner |
| Docker | 29.9.3 | Installed on the host. Not used by the system-test procedures. |

## 2. Software used to develop the application

### 2.1 Backend (Python)

The two versions pin different dependency sets. Versions below are the pins in each version's `requirements.txt` and the versions installed for the test run.

| Package | v1.0.0 pin (`requirements.txt`) | v2.0 pin (`requirements.txt`) | Installed for v2.0 test run | Purpose |
|---|---|---|---|---|
| fastapi | 0.165.0 | 0.165.0 | 0.165.0 | Web framework |
| uvicorn (with standard extras) | 0.54.0 | 0.54.0 | 0.54.0 | ASGI server |
| SQLAlchemy | 2.1.9 | 2.1.9 | 2.1.9 | Database access |
| alembic | 1.20.1 | 1.20.1 | 1.20.1 | Schema migrations |
| psycopg (binary) | 3.3.9 | 3.3.9 | 3.3.9 | PostgreSQL driver |
| pydantic (with email extra) | 2.14.4 | 2.14.4 | 2.14.4 | Validation |
| pydantic-settings | 2.16.3 | 2.16.3 | 2.16.3 | Configuration from environment |
| PyJWT | 2.15.1 | 2.15.1 | 2.15.1 | Access and refresh tokens |
| bcrypt | 5.0.0 | 5.0.0 | 5.0.0 | Password hashing |
| python-multipart | not pinned (`>=0.0.20` in v1.0.0 file) | `>=0.0.20` | 0.0.34 | Upload parsing |
| httpx | not in runtime requirements | 0.28.1 | 0.28.1 | HTTP client used by the system-test runner |
| scikit-learn | not used (AI is v2.0) | 1.9.1 | 1.9.1 | Duplicate detection and recommendations |

Development and test packages, from `requirements-dev.txt`:

| Package | Pin | Installed | Purpose |
|---|---|---|---|
| pytest | 9.2.0 | 9.2.0 | Automated backend tests |
| pytest-cov | `>=6.0` | 7.1.0 | Coverage reporting |
| ruff | 0.17.6 | 0.17.6 | Linting and formatting |
| jsonschema | `>=4.23` (v2.0 file) | 4.26.0 | Schema checks in automated tests |
| httpx2 | 2.16.2 (v2.0 file only) | 2.16.2 | Listed in the v2.0 dev file; not used by the system-test runners |
| httpx | 0.28.1 (v1.0.0 dev file) | 0.28.1 | Used by the v1.0.0 test suite |

### 2.2 Frontend (TypeScript and React)

`frontend/package.json` and `frontend/package-lock.json` are identical in v1.0.0 and v2.0.

| Package | Version | Purpose |
|---|---|---|
| react, react-dom | 19.3.1 | User interface |
| react-router | 8.5.3 | Routing |
| @tanstack/react-query | 5.108.4 | Server state and caching |
| recharts | 3.11.1 | Dashboard charts |
| lucide-react | 1.79.0 | Icons |
| tailwindcss | 4.3.5 | Styling |
| vite | 8.3.8 | Development server and build; proxies `/api` to the backend |
| typescript | 7.0.2 | Type checking |
| vitest | 5.1.1 | Unit tests |
| oxlint | 1.95.0 | Linting |

### 2.3 End-to-end and UI test tooling

`e2e/package.json` is identical in v1.0.0 and v2.0.

| Package | Version | Purpose |
|---|---|---|
| @playwright/test | 1.65.1 | Browser automation used by `ui_system_tests.mjs` (drives the installed Chrome) |
| axe-core | 4.14.1 | E2E tooling dependency (not used by the system-test procedures) |
| ajv | 8.20.0 | E2E tooling dependency (not used by the system-test procedures) |
| typescript | 5.9.3 | E2E type checking |

## 3. Software used to test the application

| Role | Software and version | Where it is used |
|---|---|---|
| API system tests | Python 3.13.18, httpx 0.28.1 | `scripts/system-tests/run_system_tests.py`, `load_dataset.py` |
| UI system tests | Node.js 22.23.5, Playwright 1.65.1, Google Chrome 153.0.8010.12 | `scripts/system-tests/ui_system_tests.mjs` |
| Campaign | Bash, psql (PostgreSQL 16.15), the backend virtual environment | `scripts/system-tests/run_campaign.sh` |
| Table rendering | Python 3.13.18 | `scripts/system-tests/render_tables.py` |
| Database | PostgreSQL 16.15, psycopg 3.3.9 | Both versions' databases |
| Backend and frontend under test | As listed in section 2 | Served locally during the run |

The automated suites that predate this cycle (unit, integration and E2E) are described in `docs/test-reports/`. They were not rerun for this document.

## 4. Repository layout used for the test

| Location | Version | Role |
|---|---|---|
| `/home/claude/bugtracker` (branch `develop`, commit `2aaecf1`) | v2.0 | Working tree for v2.0. Also holds the system-test scripts and results. |
| `/tmp/bugtracker-v1.0.0` (git worktree of tag `v1.0.0`, commit `a0dfa3b`) | v1.0.0 | Created by `run_campaign.sh` if absent. Holds its own backend and frontend. |

To recreate the v1.0.0 worktree by hand:

```bash
cd /home/claude/bugtracker
git worktree add /tmp/bugtracker-v1.0.0 v1.0.0
cp backend/.env /tmp/bugtracker-v1.0.0/backend/.env
```

## 5. Setup instructions

Commands are shown for a fresh Ubuntu 24.04 host. Run them from the repository root unless a step says otherwise.

### 5.1 Install system packages

1. Install Python 3.13, Node.js 22, PostgreSQL 16 and Google Chrome.
2. Check the versions:

   ```bash
   python3 --version        # 3.13.x
   node -v                  # v22.x
   psql --version           # 16.x
   /usr/bin/google-chrome --version
   ```

3. Start PostgreSQL and confirm it accepts connections:

   ```bash
   sudo service postgresql start
   sudo -u postgres psql -c "select version();"
   ```

### 5.2 Create the databases and the database user

Use one PostgreSQL user for both databases. Choose a password and record it in `backend/.env` only.

```bash
sudo -u postgres psql -c "CREATE USER bugtracker WITH PASSWORD '<choose-a-password>';"
sudo -u postgres psql -c "CREATE DATABASE bugtracker OWNER bugtracker;"
sudo -u postgres psql -c "CREATE DATABASE bugtracker_sys_v1 OWNER bugtracker;"
```

`bugtracker` is the v2.0 database. `bugtracker_sys_v1` is the v1.0.0 database.

### 5.3 Configure the backend

Create `backend/.env` with these variables. Replace the placeholder values; do not commit the file.

| Variable | Value |
|---|---|
| `APP_ENV` | `development` |
| `POSTGRES_USER` | `bugtracker` |
| `POSTGRES_PASSWORD` | the password chosen in 5.2 |
| `POSTGRES_DB` | `bugtracker` |
| `POSTGRES_TEST_DB` | `bugtracker_test` (database used by the automated backend tests) |
| `POSTGRES_HOST` | `localhost` |
| `POSTGRES_PORT` | `5432` |
| `JWT_SECRET_KEY` | a random string of at least 32 characters, for example from `openssl rand -hex 32` |
| `ADMIN_EMAIL` | `admin@bugtrackr.dev` |
| `ADMIN_PASSWORD` | the administrator password used by the system tests (the runner reads it from this file) |
| `ADMIN_FULL_NAME` | `Ada Admin` |

Notes:

- The AI provider defaults to `heuristic` (`AI_PROVIDER` is not set). No model API key is needed for the test.
- The application builds its database URL from the `POSTGRES_*` variables. Setting `DATABASE_URL` overrides this, which is how the v1.0.0 instance points at its own database (5.5).
- Demonstration accounts use the password `Demo12345`. They exist only in the seeded test databases.

### 5.4 Set up the v2.0 backend and frontend

Backend (run from `backend/`):

```bash
cd backend
python3.13 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/alembic upgrade head
.venv/bin/python -m scripts.seed_demo --reset
.venv/bin/python -m scripts.seed_admin
.venv/bin/python -m uvicorn app.main:app --port 8000
```

Confirm the API answers (leave the server running):

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8000/api/v1/health/ready   # expect 200
```

Frontend (second terminal, from the repository root):

```bash
cd frontend
npm ci
npx vite --port 5173 --strictPort
```

With no `VITE_BACKEND_URL` set, the Vite proxy forwards `/api` to `http://localhost:8000`, which is the v2.0 API.

### 5.5 Set up the v1.0.0 backend and frontend

From the repository root:

```bash
git worktree add /tmp/bugtracker-v1.0.0 v1.0.0            # skip if it exists
cp backend/.env /tmp/bugtracker-v1.0.0/backend/.env
cd /tmp/bugtracker-v1.0.0/backend
export DATABASE_URL="postgresql+psycopg://bugtracker:<password>@localhost:5432/bugtracker_sys_v1"
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -r requirements-dev.txt
.venv/bin/alembic upgrade head
.venv/bin/python -m scripts.seed_demo --reset
.venv/bin/python -m scripts.seed_admin
.venv/bin/python -m uvicorn app.main:app --port 8001
```

Frontend, in a second terminal:

```bash
cd /tmp/bugtracker-v1.0.0/frontend
npm ci
VITE_BACKEND_URL=http://localhost:8001 npx vite --port 5173 --strictPort
```

Only one web server can use port 5173. Stop the v2.0 Vite server before starting the v1.0.0 one, and check the API proxy before running the UI tests:

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:5173/api/v1/bugs   # expect 401 (proxied to the API)
```

### 5.6 Set up the UI test tooling

```bash
cd e2e
npm ci
```

The UI runner loads Playwright from `e2e/node_modules` and drives Chrome through `CHROME_PATH`. No Playwright browser download is needed.

## 6. Running the tests

### 6.1 Full campaign (functional API runs and 10,000-bug latency)

From the repository root, with PostgreSQL running and `backend/.env` configured:

```bash
bash scripts/system-tests/run_campaign.sh
```

The script:

1. creates the v1.0.0 worktree if it is absent;
2. creates `bugtracker_sys_v1` if it is absent;
3. stops any API on ports 8000 and 8001;
4. resets both databases (migrate, seed, admin);
5. starts both APIs (logs in `docs/system-test/results/api-8000.log` and `api-8001.log`);
6. runs the functional API procedures for v2.0 and v1.0.0;
7. loads 10,000 bugs into each database (`load_dataset.py`);
8. runs the latency procedure on each version.

Output: `docs/system-test/results/v2.0.json`, `v1.0.json`, `v2.0-scale.json`, `v1.0-scale.json`.

The campaign does not run the UI procedures. Run those separately, after starting each version's web server (sections 5.4 and 5.5).

### 6.2 API procedures for one version

```bash
backend/.venv/bin/python scripts/system-tests/run_system_tests.py --version v2.0 \
  --api http://localhost:8000 --out docs/system-test/results/v2.0.json
```

Use `--version v1.0 --api http://localhost:8001` for v1.0.0. `--only SYS-V1-PERF` restricts the run to matching procedure IDs.

### 6.3 UI procedures for one version

Start the matching web server (5.4 or 5.5), then:

```bash
cd e2e
CHROME_PATH=/usr/bin/google-chrome node ../scripts/system-tests/ui_system_tests.mjs \
  --version v2.0 --web http://localhost:5173 --out ../docs/system-test/results/v2.0-ui.json
```

Use `--version v1.0` and `--out ../docs/system-test/results/v1.0-ui.json` for v1.0.0. The run takes about two minutes.

### 6.4 Printing the procedure tables

```bash
python3 scripts/system-tests/render_tables.py docs/system-test/results/v2.0.json --heading-level 5
```

The tables in `01-system-test-plan.md` were produced by the same renderer from the result files.

## 7. Sign-in rate limit

The API allows 10 sign-ins per minute per client. The API runner waits 62 seconds and retries when it receives an HTTP 429 during sign-in. The UI runner paces each sign-in by 7 seconds so that a full UI run stays under the limit. Running two campaigns in the same minute, or running many manual sign-ins, can still trigger the limit. Wait one minute before starting another run.

## 8. Stopping the environment

```bash
pkill -f "uvicorn app.main:app --port 8000"
pkill -f "uvicorn app.main:app --port 8001"
pkill -f "vite --port 5173"
```

Remove the worktree only when no longer needed: `git worktree remove /tmp/bugtracker-v1.0.0`. The campaign script needs it to exist when it runs, or it recreates it.

## 9. Troubleshooting

| Symptom | Cause | Action |
|---|---|---|
| `connection refused` on port 5432 | PostgreSQL stopped (it stops when the host is idle) | `sudo service postgresql start` |
| `/api/v1/health/ready` not 200 | Wrong `POSTGRES_*` values, or migrations not applied | Check `backend/.env`; run `alembic upgrade head` |
| HTTP 429 during a run | Sign-in rate limit (section 7) | The API runner retries after 62 s; for the UI runner, wait one minute and rerun |
| UI tests show the sign-in page on port 5173 but API calls fail | Web server points at the wrong API | Check `VITE_BACKEND_URL` for v1.0.0; the default is port 8000 |
| `Executable doesn't exist` from Playwright | `CHROME_PATH` not set | Set `CHROME_PATH=/usr/bin/google-chrome` |
| `ADMIN_PASSWORD not found in backend/.env` | `.env` missing the variable | Add it (section 5.3) |
| `Bugs already exist` from `seed_demo` | Database not reset | Use `--reset` (the campaign does this) |
