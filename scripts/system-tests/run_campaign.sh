#!/usr/bin/env bash
# Reproducible system-test campaign for BugTrackr v1.0.0 and v2.0 (see docs/system-test/03-software-and-setup.md).
#
#   v2.0   : the working tree (develop), database `bugtracker`,          API on :8000
#   v1.0.0 : git tag v1.0.0 in a worktree, database `bugtracker_sys_v1`, API on :8001
#
# Each version is reset to the same seeded state before its procedures run, then loaded to 10,000 bugs and measured
# for the list-latency requirement. Prerequisites: backend/.venv with requirements installed, PostgreSQL running,
# backend/.env configured. Run from the repository root:  bash scripts/system-tests/run_campaign.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
V2_BACKEND="$ROOT/backend"
PY="$V2_BACKEND/.venv/bin/python"
V1_DIR="${V1_DIR:-/tmp/bugtracker-v1.0.0}"
V1_BACKEND="$V1_DIR/backend"
RESULTS="$ROOT/docs/system-test/results"
mkdir -p "$RESULTS"

# 1. Worktree of the released v1.0.0 tag (only if not already present).
if [ ! -d "$V1_DIR" ]; then
  git -C "$ROOT" worktree add -q "$V1_DIR" v1.0.0
  cp "$V2_BACKEND/.env" "$V1_BACKEND/.env"
fi

# 2. Databases: create bugtracker_sys_v1 if missing (uses the same credentials as backend/.env).
V2_URL="$(cd "$V2_BACKEND" && "$PY" -c 'from app.core.config import get_settings;print(get_settings().database_url)')"
V1_URL="${V2_URL%/bugtracker}/bugtracker_sys_v1"
"$PY" - "$V2_URL" <<'EOF'
import sys, psycopg
url = sys.argv[1]
base = url.rsplit("/", 1)[0].replace("postgresql+psycopg", "postgresql")
with psycopg.connect(base + "/postgres", autocommit=True) as c:
    if not c.execute("select 1 from pg_database where datname='bugtracker_sys_v1'").fetchone():
        c.execute("create database bugtracker_sys_v1")
EOF

stop_api() { pkill -f "uvicorn app.main:app --port $1" 2>/dev/null || true; sleep 1; }
start_api() { # dir port [database_url]
  (cd "$1" && DATABASE_URL="${3:-}" nohup "$PY" -m uvicorn app.main:app --port "$2" > "$RESULTS/api-$2.log" 2>&1 &)
  for _ in $(seq 1 30); do curl -sf "http://localhost:$2/health" >/dev/null && return 0; sleep 1; done
  echo "API on :$2 did not start" >&2; exit 1
}

# 3. Reset both databases to the same seeded state and start fresh APIs (fresh rate-limit windows).
stop_api 8000; stop_api 8001
(cd "$V2_BACKEND" && "$PY" -m alembic upgrade head >/dev/null && "$PY" -m scripts.seed_demo --reset >/dev/null && "$PY" -m scripts.seed_admin >/dev/null)
(cd "$V1_BACKEND" && DATABASE_URL="$V1_URL" "$PY" -m alembic upgrade head >/dev/null && DATABASE_URL="$V1_URL" "$PY" -m scripts.seed_demo --reset >/dev/null && DATABASE_URL="$V1_URL" "$PY" -m scripts.seed_admin >/dev/null)
start_api "$V2_BACKEND" 8000
start_api "$V1_BACKEND" 8001 "$V1_URL"

# 4. Functional system procedures, each version against its own build.
"$PY" "$ROOT/scripts/system-tests/run_system_tests.py" --version v2.0 --api http://localhost:8000 --out "$RESULTS/v2.0.json"
"$PY" "$ROOT/scripts/system-tests/run_system_tests.py" --version v1.0 --api http://localhost:8001 --out "$RESULTS/v1.0.json"

# 5. Scale: 10,000 bugs per version, then the list-latency procedure on that volume.
"$PY" "$ROOT/scripts/system-tests/load_dataset.py" --api http://localhost:8000 --count 10000
"$PY" "$ROOT/scripts/system-tests/load_dataset.py" --api http://localhost:8001 --count 10000
"$PY" "$ROOT/scripts/system-tests/run_system_tests.py" --version v2.0 --api http://localhost:8000 --only SYS-V1-PERF --out "$RESULTS/v2.0-scale.json"
"$PY" "$ROOT/scripts/system-tests/run_system_tests.py" --version v1.0 --api http://localhost:8001 --only SYS-V1-PERF --out "$RESULTS/v1.0-scale.json"

echo "Campaign complete. Results in $RESULTS"
