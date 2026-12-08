"""Bulk-create bugs through the public API so the performance procedure runs on a realistic volume.

Creates COUNT bugs as a tester (varied severity and category) and triages every second one to OPEN as the PM, so the
measured list query has a real result set. Requires the demo accounts (scripts/seed_demo.py).

Usage: python scripts/system-tests/load_dataset.py --api http://localhost:8000 --count 10000
"""

from __future__ import annotations

import argparse
import itertools
import random
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

DOMAIN = "demo.bugtrackr.dev"
CATEGORIES = ["UI", "BACKEND", "DATABASE", "AUTHENTICATION", "PERFORMANCE", "SECURITY", "API", "INFRASTRUCTURE", "OTHER"]
SEVERITIES = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]


def token(client: httpx.Client, email: str) -> dict:
    for _ in range(5):
        r = client.post("/api/v1/auth/login", json={"email": email, "password": "Demo12345"})
        if r.status_code == 429:  # the auth limiter's one-minute window: wait it out
            time.sleep(62)
            continue
        r.raise_for_status()
        return {"Authorization": f"Bearer {r.json()['access_token']}"}
    raise RuntimeError("login kept being rate limited")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", required=True)
    ap.add_argument("--count", type=int, default=10_000)
    ap.add_argument("--threads", type=int, default=12)
    args = ap.parse_args()
    random.seed(7)  # reproducible mix
    client = httpx.Client(base_url=args.api.rstrip("/"), timeout=60)
    tester = token(client, f"tina.torres@{DOMAIN}")
    pm = token(client, f"priya.patel@{DOMAIN}")
    counter = itertools.count(1)

    def make(_: int) -> int:
        n = next(counter)
        body = {
            "title": f"Load test defect {n:05d}: {random.choice(['export', 'search', 'login', 'report', 'upload'])} misbehaves",
            "description": f"Synthetic defect {n} for the performance check. Observed in module {random.choice(CATEGORIES).lower()}.",
            "severity": random.choice(SEVERITIES),
            "category": random.choice(CATEGORIES),
            "steps_to_reproduce": "1. Open the page 2. Perform the action",
            "expected_result": "Works",
            "actual_result": "Fails",
        }
        r = client.post("/api/v1/bugs", json=body, headers=tester)
        r.raise_for_status()
        bug = r.json()
        if n % 2 == 0:
            t = client.post(f"/api/v1/bugs/{bug['id']}/transitions", json={"to_status": "OPEN"}, headers=pm)
            t.raise_for_status()
        return bug["id"]

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.threads) as ex:
        ids = list(ex.map(make, range(args.count)))
    print(f"created {len(ids)} bugs in {time.perf_counter() - t0:.0f} s; first id {ids[0]}, last id {ids[-1]}")


if __name__ == "__main__":
    main()
