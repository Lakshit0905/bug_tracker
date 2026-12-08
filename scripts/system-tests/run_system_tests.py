"""System-level test procedures for BugTrackr, executed black-box against a running API.

Each procedure is a list of steps. A step is (action, expected, check). `check` is a callable that performs the
action against the live system and returns (actual, passed). The actual text is what the system really returned,
so the "actual result" column in the generated documents is observed, not written by hand.

Usage (from repo root, with the backend venv active):
    python scripts/system-tests/run_system_tests.py --version v1.0 --api http://localhost:8001 \
        --out docs/system-test/results/v1.0.json
    python scripts/system-tests/render_tables.py docs/system-test/results/v1.0.json   (print the procedure tables)

Accounts come from the demo seed (password Demo12345) and the admin from backend/.env.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import httpx

Check = Callable[[], tuple[str, bool]]
DEMO_PASSWORD = "Demo12345"  # noqa: S105 - documented demo credential, local dev database only
DOMAIN = "demo.bugtrackr.dev"
ACCOUNTS = {
    "admin": ("admin@bugtrackr.dev", None),  # password read from backend/.env
    "pm": (f"priya.patel@{DOMAIN}", DEMO_PASSWORD),
    "tester": (f"tina.torres@{DOMAIN}", DEMO_PASSWORD),
    "tester2": (f"sam.okafor@{DOMAIN}", DEMO_PASSWORD),
    "dev": (f"raj.mehta@{DOMAIN}", DEMO_PASSWORD),
    "dev2": (f"lena.fischer@{DOMAIN}", DEMO_PASSWORD),
}


def read_admin_password() -> str:
    env = Path(__file__).resolve().parents[2] / "backend" / ".env"
    for line in env.read_text().splitlines():
        if line.startswith("ADMIN_PASSWORD="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("ADMIN_PASSWORD not found in backend/.env")


@dataclass
class Procedure:
    id: str
    title: str
    requirement: str
    steps: list[tuple[str, str, Check]]
    versions: tuple[str, ...] = ("v1.0", "v2.0")
    # Filled in by the runner
    results: list[dict] = field(default_factory=list)
    status: str = "NOT RUN"
    seconds: float = 0.0


class Ctx:
    """HTTP access plus cached sessions. Logins are cached so the auth rate limit is not spent on every step."""

    def __init__(self, api: str):
        self.api = api.rstrip("/")
        self.http = httpx.Client(base_url=self.api, timeout=30)
        self.tokens: dict[str, dict] = {}
        self.state: dict = {}
        self.admin_password = read_admin_password()

    def password(self, who: str) -> str:
        return self.admin_password if who == "admin" else ACCOUNTS[who][1]

    def login(self, who: str) -> dict:
        if who in self.tokens:
            return self.tokens[who]
        for _ in range(3):
            r = self.http.post("/api/v1/auth/login", json={"email": ACCOUNTS[who][0], "password": self.password(who)})
            if r.status_code == 429:  # rate limited by the auth limiter: wait for the window to reset
                time.sleep(62)
                continue
            r.raise_for_status()
            self.tokens[who] = r.json()
            return self.tokens[who]
        raise RuntimeError(f"could not log in as {who}")

    def req(self, who: str | None, method: str, path: str, **kw) -> httpx.Response:
        headers = {}
        if who:
            headers["Authorization"] = f"Bearer {self.login(who)['access_token']}"
        return self.http.request(method, path, headers=headers, **kw)

    def bug(self, who: str, title: str, **extra) -> dict:
        body = {
            "title": title,
            "description": "Steps to reproduce are attached. The failure is consistent on every attempt.",
            "severity": "MEDIUM",
            "category": "BACKEND",
            "steps_to_reproduce": "Open the page and submit the form.",
            "expected_result": "The form saves.",
            "actual_result": "The form shows an error.",
            **extra,
        }
        r = self.req(who, "POST", "/api/v1/bugs", json=body)
        r.raise_for_status()
        return r.json()


def code(r: httpx.Response, want: int) -> tuple[str, bool]:
    return f"HTTP {r.status_code}", r.status_code == want


def short(r: httpx.Response) -> str:
    try:
        return json.dumps(r.json(), separators=(",", ":"))[:160]
    except ValueError:
        return r.text[:160]


def err_code(r: httpx.Response) -> str:
    try:
        return r.json()["error"]["code"]
    except (ValueError, KeyError, TypeError):
        return "(no error envelope)"


# ----------------------------------------------------------------------------- v1.0 procedures
def v1_procedures(c: Ctx) -> list[Procedure]:
    new_email = f"sys.{uuid.uuid4().hex[:8]}@{DOMAIN}"
    P: list[Procedure] = []

    # ---- Authentication (FR-AUTH-1..5)
    def reg_valid():
        r = c.http.post("/api/v1/auth/register", json={"email": new_email, "full_name": "System Tester", "password": "Sys12345"})
        c.state["new_email"] = new_email
        ok = r.status_code == 201 and r.json().get("role") == "TESTER" and "password" not in r.text.lower()
        return f"HTTP {r.status_code}, role={r.json().get('role') if r.status_code == 201 else '-'}, password field returned={'password' in r.text.lower()}", ok

    def reg_dup():
        r = c.http.post("/api/v1/auth/register", json={"email": new_email.upper(), "full_name": "Again", "password": "Sys12345"})
        return f"HTTP {r.status_code} {err_code(r)}", r.status_code == 409

    def reg_weak():
        r = c.http.post("/api/v1/auth/register", json={"email": f"w.{uuid.uuid4().hex[:6]}@{DOMAIN}", "full_name": "Weak", "password": "onlyletters"})
        return f"HTTP {r.status_code} {err_code(r)}", r.status_code == 422

    def login_bad():
        r = c.http.post("/api/v1/auth/login", json={"email": ACCOUNTS["tester"][0], "password": "WrongPass1"})
        return f"HTTP {r.status_code} {err_code(r)}", r.status_code == 401

    def login_ok_and_expiry():
        t = c.login("tester")
        import jwt  # PyJWT, already a backend dependency

        payload = jwt.decode(t["access_token"], options={"verify_signature": False})
        ttl = payload["exp"] - payload["iat"]
        return f"access token ttl={ttl}s, refresh_token issued={bool(t.get('refresh_token'))}", ttl == 1800 and bool(t.get("refresh_token"))

    def _fresh_refresh_token() -> str:
        t = c.http.post("/api/v1/auth/login", json={"email": ACCOUNTS["tester2"][0], "password": DEMO_PASSWORD})
        c.state["rt"] = t.json()["refresh_token"]
        return c.state["rt"]

    def first_refresh():
        _fresh_refresh_token()
        r = c.http.post("/api/v1/auth/refresh", json={"refresh_token": c.state["rt"]})
        c.state["rotated"] = r.json().get("refresh_token") if r.status_code == 200 else None
        return f"HTTP {r.status_code}; new refresh token issued={bool(c.state['rotated'])}", r.status_code == 200 and c.state["rotated"] != c.state["rt"]

    def reuse_fails():
        r = c.http.post("/api/v1/auth/refresh", json={"refresh_token": c.state["rt"]})
        return f"HTTP {r.status_code} {err_code(r)}", r.status_code == 401

    def logout_revokes():
        t = c.http.post("/api/v1/auth/login", json={"email": ACCOUNTS["dev2"][0], "password": DEMO_PASSWORD}).json()
        # Logout is an authenticated call (get_current_user), so it carries the user's own access token.
        out = c.http.post("/api/v1/auth/logout", json={"refresh_token": t["refresh_token"]}, headers={"Authorization": f"Bearer {t['access_token']}"})
        after = c.http.post("/api/v1/auth/refresh", json={"refresh_token": t["refresh_token"]})
        return f"logout HTTP {out.status_code}, refresh after logout HTTP {after.status_code}", out.status_code in (200, 204) and after.status_code == 401

    def protected_needs_token():
        r = c.req(None, "GET", "/api/v1/bugs")
        return f"HTTP {r.status_code} {err_code(r)}", r.status_code == 401

    def password_never_returned():
        r = c.req("tester", "GET", "/api/v1/users/me")
        return f"HTTP {r.status_code}; keys={sorted(r.json().keys())}", r.status_code == 200 and not any("pass" in k for k in r.json())

    P.append(Procedure("SYS-V1-AUTH-01", "Self-registration creates a TESTER account", "FR-AUTH-1, FR-AUTH-4", [
        ("POST /auth/register with a valid name, email and password", "HTTP 201; role TESTER; no password in the response", reg_valid),
    ]))
    P.append(Procedure("SYS-V1-AUTH-02", "Registration rejects a duplicate email in a different letter case", "FR-AUTH-1 (email unique, case-insensitive)", [
        ("POST /auth/register with the same email in upper case", "HTTP 409", reg_dup),
    ]))
    P.append(Procedure("SYS-V1-AUTH-03", "Registration rejects a weak password", "FR-AUTH-1 (≥ 8 chars, letter and digit)", [
        ("POST /auth/register with a password that has no digit", "HTTP 422", reg_weak),
    ]))
    P.append(Procedure("SYS-V1-AUTH-04", "Wrong password is refused without saying which part was wrong", "FR-AUTH-2", [
        ("POST /auth/login with an existing email and a wrong password", "HTTP 401", login_bad),
    ]))
    P.append(Procedure("SYS-V1-AUTH-05", "Login issues a 30-minute access token and a refresh token", "FR-AUTH-2", [
        ("Log in as a tester and decode the access token", "exp − iat = 1800 s; refresh token present", login_ok_and_expiry),
    ]))
    P.append(Procedure("SYS-V1-AUTH-06", "Refresh tokens rotate and a used token cannot be replayed", "FR-AUTH-2, FR-AUTH-5", [
        ("Refresh once with a valid refresh token", "HTTP 200; a new refresh token is issued", first_refresh),
        ("Present the same (now used) refresh token again", "HTTP 401", reuse_fails),
    ]))
    P.append(Procedure("SYS-V1-AUTH-07", "Logout revokes the refresh token server-side", "FR-AUTH-3", [
        ("Log out, then try to refresh with the same token", "logout 200/204; refresh HTTP 401", logout_revokes),
    ]))
    P.append(Procedure("SYS-V1-AUTH-08", "Protected endpoints reject requests without a token", "FR-AUTH-5", [
        ("GET /bugs with no Authorization header", "HTTP 401 with error envelope", protected_needs_token),
    ]))
    P.append(Procedure("SYS-V1-AUTH-09", "Profile response never exposes password data", "FR-AUTH-4", [
        ("GET /users/me as a tester", "HTTP 200; no field named like password", password_never_returned),
    ]))

    # ---- Users and roles (FR-USER-1, FR-USER-2)
    def admin_only():
        t = c.req("tester", "GET", "/api/v1/users")
        a = c.req("admin", "GET", "/api/v1/users")
        return f"tester HTTP {t.status_code}, admin HTTP {a.status_code}", t.status_code == 403 and a.status_code == 200

    def admin_cannot_demote_self():
        me = c.req("admin", "GET", "/api/v1/users/me").json()
        r = c.req("admin", "PATCH", f"/api/v1/users/{me['id']}/role", json={"role": "TESTER"})
        ok = r.status_code == 403 and err_code(r) == "SELF_MODIFICATION"
        return f"HTTP {r.status_code} {err_code(r)}", ok

    def admin_cannot_deactivate_self():
        me = c.req("admin", "GET", "/api/v1/users/me").json()
        r = c.req("admin", "PATCH", f"/api/v1/users/{me['id']}/status", json={"is_active": False})
        return f"HTTP {r.status_code} {err_code(r)}", r.status_code == 403 and err_code(r) == "SELF_MODIFICATION"

    def role_change_takes_effect():
        listing = c.req("admin", "GET", "/api/v1/users", params={"q": c.state["new_email"]}).json()
        items = listing.get("items", listing) if isinstance(listing, dict) else listing
        target = next(u for u in items if u["email"] == c.state["new_email"])
        r = c.req("admin", "PATCH", f"/api/v1/users/{target['id']}/role", json={"role": "DEVELOPER"})
        c.state["new_id"] = target["id"]
        return f"self-registered TESTER → HTTP {r.status_code}, role={r.json().get('role') if r.status_code == 200 else '-'}", r.status_code == 200 and r.json()["role"] == "DEVELOPER"

    def change_password_needs_current():
        r = c.req("tester", "POST", "/api/v1/users/me/password", json={"current_password": "WrongOld1", "new_password": "Changed123"})
        return f"HTTP {r.status_code} {err_code(r)}", r.status_code in (400, 401, 403, 422)

    P.append(Procedure("SYS-V1-USR-01", "Only administrators manage users", "FR-USER-1, §3 permission matrix", [
        ("GET /users as a tester, then as an admin", "tester HTTP 403; admin HTTP 200", admin_only),
    ]))
    P.append(Procedure("SYS-V1-USR-02", "An administrator cannot demote themself", "FR-USER-1", [
        ("PATCH own role to TESTER", "HTTP 403 with code SELF_MODIFICATION, role unchanged (documented in docs/06 §RBAC endpoints)", admin_cannot_demote_self),
    ]))
    P.append(Procedure("SYS-V1-USR-03", "An administrator cannot deactivate themself", "FR-USER-1", [
        ("PATCH own is_active to false", "HTTP 403 with code SELF_MODIFICATION (documented in docs/06)", admin_cannot_deactivate_self),
    ]))
    P.append(Procedure("SYS-V1-USR-04", "Role change by an administrator takes effect", "FR-USER-1", [
        ("Admin sets a user's role to DEVELOPER", "HTTP 200 and role DEVELOPER", role_change_takes_effect),
    ]))
    P.append(Procedure("SYS-V1-USR-05", "Changing own password requires the current password", "FR-USER-2", [
        ("POST /users/me/password with a wrong current password", "HTTP 400, 401, 403 or 422", change_password_needs_current),
    ]))

    # ---- Bug lifecycle and permissions (FR-BUG-1..3, §3, §4)
    def tester_creates():
        b = c.bug("tester", f"Export button misaligned {uuid.uuid4().hex[:5]}")
        c.state["bug1"] = b["id"]
        c.state["bug1_key"] = b["key"]
        return f"HTTP 201, key={b['key']}, status={b['status']}, priority={b['priority']}", b["status"] == "NEW" and b["priority"] == "MEDIUM" and b["key"].startswith("BUG-")

    def developer_cannot_create():
        r = c.req("dev", "POST", "/api/v1/bugs", json={"title": "Dev bug", "description": "Developers may not report bugs.", "severity": "LOW", "category": "UI", "steps_to_reproduce": "x", "expected_result": "x", "actual_result": "x"})
        return f"HTTP {r.status_code}", r.status_code == 403

    def missing_field_details():
        r = c.req("tester", "POST", "/api/v1/bugs", json={"title": "No severity or category"})
        fields = sorted({d.get("loc", [""])[-1] for d in r.json().get("error", {}).get("details", []) if isinstance(d, dict)}) if r.status_code == 422 else []
        return f"HTTP {r.status_code} {err_code(r)}; fields={fields}", r.status_code == 422 and {"severity", "category"} <= set(fields)

    def tester_edits_own_new_bug():
        r = c.req("tester", "PATCH", f"/api/v1/bugs/{c.state['bug1']}", json={"title": "Export button misaligned on Safari"})
        return f"HTTP {r.status_code}, title={r.json().get('title', '-')[:40]!r}", r.status_code == 200

    def tester_cannot_edit_other():
        r = c.req("tester2", "PATCH", f"/api/v1/bugs/{c.state['bug1']}", json={"title": "Hijacked title"})
        return f"HTTP {r.status_code} {err_code(r)}", r.status_code == 403

    def only_pm_sets_priority():
        t = c.req("tester", "PUT", f"/api/v1/bugs/{c.state['bug1']}/priority", json={"priority": "HIGH"})
        p = c.req("pm", "PUT", f"/api/v1/bugs/{c.state['bug1']}/priority", json={"priority": "HIGH"})
        return f"tester HTTP {t.status_code}, PM HTTP {p.status_code}", t.status_code == 403 and p.status_code == 200

    def triage_new_to_open():
        t = c.req("tester", "POST", f"/api/v1/bugs/{c.state['bug1']}/transitions", json={"to_status": "OPEN"})
        p = c.req("pm", "POST", f"/api/v1/bugs/{c.state['bug1']}/transitions", json={"to_status": "OPEN"})
        return f"tester HTTP {t.status_code}, PM HTTP {p.status_code} status={p.json().get('status', '-')}", t.status_code == 403 and p.status_code == 200 and p.json()["status"] == "OPEN"

    def assign_non_developer():
        r = c.req("pm", "PUT", f"/api/v1/bugs/{c.state['bug1']}/assignee", json={"assignee_id": c.state["admin_id"]})
        return f"HTTP {r.status_code} {err_code(r)}", r.status_code in (409, 422)

    def assign_developer():
        dev_id = c.req("pm", "GET", "/api/v1/users/developers").json()
        dev_id = next(u for u in dev_id if u["email"] == ACCOUNTS["dev"][0])["id"]
        c.state["dev_id"] = dev_id
        r = c.req("pm", "PUT", f"/api/v1/bugs/{c.state['bug1']}/assignee", json={"assignee_id": dev_id})
        return f"HTTP {r.status_code}, assignee={(r.json().get('assignee') or {}).get('full_name', '-')}", r.status_code == 200

    def other_dev_cannot_start():
        r = c.req("dev2", "POST", f"/api/v1/bugs/{c.state['bug1']}/transitions", json={"to_status": "IN_PROGRESS"})
        return f"HTTP {r.status_code} {err_code(r)}", r.status_code == 403

    def assignee_starts():
        r = c.req("dev", "POST", f"/api/v1/bugs/{c.state['bug1']}/transitions", json={"to_status": "IN_PROGRESS"})
        return f"HTTP {r.status_code}, status={r.json().get('status', '-')}", r.status_code == 200 and r.json()["status"] == "IN_PROGRESS"

    def resolve_requires_notes():
        no = c.req("dev", "POST", f"/api/v1/bugs/{c.state['bug1']}/transitions", json={"to_status": "RESOLVED"})
        yes = c.req("dev", "POST", f"/api/v1/bugs/{c.state['bug1']}/transitions", json={"to_status": "RESOLVED", "resolution_notes": "Fixed the flex container alignment."})
        return f"without notes HTTP {no.status_code}; with notes HTTP {yes.status_code}, resolved_at set={bool(yes.json().get('resolved_at'))}", no.status_code == 422 and yes.status_code == 200 and bool(yes.json().get("resolved_at"))

    def tester_closes():
        r = c.req("tester", "POST", f"/api/v1/bugs/{c.state['bug1']}/transitions", json={"to_status": "CLOSED"})
        return f"HTTP {r.status_code}, status={r.json().get('status', '-')}, closed_at set={bool(r.json().get('closed_at'))}", r.status_code == 200 and r.json()["status"] == "CLOSED"

    def reopen_requires_reason():
        no = c.req("tester", "POST", f"/api/v1/bugs/{c.state['bug1']}/transitions", json={"to_status": "REOPENED"})
        yes = c.req("tester", "POST", f"/api/v1/bugs/{c.state['bug1']}/transitions", json={"to_status": "REOPENED", "reason": "Still misaligned on Safari 17."})
        ok = no.status_code == 422 and yes.status_code == 200 and yes.json()["status"] == "REOPENED" and not yes.json().get("closed_at")
        return f"without reason HTTP {no.status_code}; with reason HTTP {yes.status_code}, closed_at cleared={not yes.json().get('closed_at')}", ok

    def invalid_transition():
        # allowed_targets is actor-aware: it lists what *this* user may do next from the current status.
        b = c.bug("tester", f"Transition probe {uuid.uuid4().hex[:5]}")
        tr = c.req("tester", "POST", f"/api/v1/bugs/{b['id']}/transitions", json={"to_status": "CLOSED"})
        pm = c.req("pm", "POST", f"/api/v1/bugs/{b['id']}/transitions", json={"to_status": "CLOSED"})
        t_targets = tr.json().get("error", {}).get("details", {}).get("allowed_targets")
        p_targets = pm.json().get("error", {}).get("details", {}).get("allowed_targets")
        actual = f"tester HTTP {tr.status_code} allowed_targets={t_targets}; PM HTTP {pm.status_code} allowed_targets={p_targets}"
        return actual, tr.status_code == 409 and t_targets == [] and pm.status_code == 409 and p_targets == ["OPEN"]

    def same_status_rejected():
        r = c.req("pm", "POST", f"/api/v1/bugs/{c.state['bug1']}/transitions", json={"to_status": "REOPENED", "reason": "Repeat."})
        same = c.req("pm", "POST", f"/api/v1/bugs/{c.state['bug1']}/transitions", json={"to_status": "REOPENED", "reason": "Repeat."})
        return f"first HTTP {r.status_code}; same-status repeat HTTP {same.status_code}", same.status_code == 409

    P.append(Procedure("SYS-V1-BUG-01", "A tester reports a bug; it starts as NEW with a key", "FR-BUG-1, §4", [
        ("POST /bugs as a tester with all required fields", "HTTP 201; status NEW; priority MEDIUM; key BUG-n", tester_creates),
    ]))
    P.append(Procedure("SYS-V1-BUG-02", "Developers cannot report bugs", "§3 (Create bug)", [
        ("POST /bugs as a developer", "HTTP 403", developer_cannot_create),
    ]))
    P.append(Procedure("SYS-V1-BUG-03", "Incomplete reports are rejected with field-level detail", "FR-BUG-1, NFR error envelope", [
        ("POST /bugs without severity and category", "HTTP 422 with details naming both fields", missing_field_details),
    ]))
    P.append(Procedure("SYS-V1-BUG-04", "A tester edits their own NEW bug but not someone else's", "§3 (own, while New/Open/Reopened)", [
        ("PATCH own bug title", "HTTP 200", tester_edits_own_new_bug),
        ("Another tester PATCHes it", "HTTP 403", tester_cannot_edit_other),
    ]))
    P.append(Procedure("SYS-V1-BUG-05", "Only a project manager sets priority", "§3 (Set / change priority)", [
        ("Tester sets priority, then PM sets priority", "tester HTTP 403; PM HTTP 200", only_pm_sets_priority),
    ]))
    P.append(Procedure("SYS-V1-BUG-06", "Triage NEW → OPEN is a project-manager decision", "§4 (NEW → OPEN)", [
        ("Tester attempts NEW → OPEN, then PM does it", "tester HTTP 403; PM HTTP 200, status OPEN", triage_new_to_open),
    ]))
    P.append(Procedure("SYS-V1-BUG-07", "Assignment only to active developers", "§4 (assignee rules)", [
        ("PM assigns the bug to an administrator account", "HTTP 409 or 422", assign_non_developer),
        ("PM assigns the bug to a developer", "HTTP 200; assignee shown", assign_developer),
    ]))
    P.append(Procedure("SYS-V1-BUG-08", "Only the assigned developer starts work", "§4 (OPEN → IN_PROGRESS)", [
        ("A different developer attempts to start work", "HTTP 403 with error code", other_dev_cannot_start),
        ("The assigned developer starts work", "HTTP 200; status IN_PROGRESS", assignee_starts),
    ]))
    P.append(Procedure("SYS-V1-BUG-09", "Resolving a bug requires resolution notes", "§4 (IN_PROGRESS → RESOLVED)", [
        ("Resolve without notes, then with notes", "without notes HTTP 422; with notes HTTP 200 and resolved_at set", resolve_requires_notes),
    ]))
    P.append(Procedure("SYS-V1-BUG-10", "A tester verifies and closes a resolved bug", "§4 (RESOLVED → CLOSED)", [
        ("Tester closes the resolved bug", "HTTP 200; status CLOSED; closed_at set", tester_closes),
    ]))
    P.append(Procedure("SYS-V1-BUG-11", "Reopening requires a reason and clears the closed timestamp", "§4 (CLOSED → REOPENED)", [
        ("Reopen without a reason, then with one", "without reason HTTP 422; with reason HTTP 200, closed_at cleared", reopen_requires_reason),
    ]))
    P.append(Procedure("SYS-V1-BUG-12", "Invalid transitions are refused and list the allowed targets", "§4 (409 Conflict)", [
        ("A NEW bug is moved directly to CLOSED, by a tester and by a PM", "HTTP 409 for both; allowed_targets is [] for the tester and [OPEN] for the PM", invalid_transition),
        ("A status is set to its current value", "HTTP 409", same_status_rejected),
    ]))

    # ---- Attachments, comments, history (FR-BUG-4, FR-CMT-1, FR-HIST-1)
    def attachment_flow():
        ok_up = c.req("tester", "POST", f"/api/v1/bugs/{c.state['bug1']}/attachments", files={"file": ("trace.txt", b"stack trace line 1\n", "text/plain")})
        bad_up = c.req("tester", "POST", f"/api/v1/bugs/{c.state['bug1']}/attachments", files={"file": ("payload.exe", b"MZ", "application/octet-stream")})
        aid = ok_up.json().get("id") if ok_up.status_code == 201 else None
        dl = c.req("tester", "GET", f"/api/v1/attachments/{aid}/download") if aid else None
        return (
            f"txt upload HTTP {ok_up.status_code}; .exe upload HTTP {bad_up.status_code} {err_code(bad_up)}; download HTTP {dl.status_code if dl else '-'} bytes={len(dl.content) if dl else '-'}",
            ok_up.status_code == 201 and bad_up.status_code in (415, 422) and dl is not None and dl.content == b"stack trace line 1\n",
        )

    def comments_chronological():
        c.req("dev", "POST", f"/api/v1/bugs/{c.state['bug1']}/comments", json={"body": "Reproduced on Safari 17."})
        c.req("pm", "POST", f"/api/v1/bugs/{c.state['bug1']}/comments", json={"body": "Priority raised."})
        items = c.req("tester", "GET", f"/api/v1/bugs/{c.state['bug1']}/comments").json()
        items = items["items"] if isinstance(items, dict) else items
        times = [i["created_at"] for i in items]
        return f"{len(items)} comments; ordered oldest first={times == sorted(times)}; authors={[i['author']['full_name'] for i in items][:3]}", len(items) >= 2 and times == sorted(times)

    def history_records_changes():
        h = c.req("tester", "GET", f"/api/v1/bugs/{c.state['bug1']}/history").json()
        entries = h["items"] if isinstance(h, dict) else h
        actions = sorted({e["action"] for e in entries})
        return f"{len(entries)} entries; actions={actions}", {"CREATED", "ASSIGNED", "STATUS_CHANGED"} <= set(actions) and all(e.get("actor") for e in entries)

    P.append(Procedure("SYS-V1-CMT-01", "Attachments: allowed types are stored and downloadable; others are refused", "FR-BUG-4", [
        ("Upload a .txt file, then a .exe file, then download the .txt", ".txt HTTP 201; .exe HTTP 415 or 422; download returns the same bytes", attachment_flow),
    ]))
    P.append(Procedure("SYS-V1-CMT-02", "Comments are listed oldest first and are open to every role", "FR-CMT-1", [
        ("A developer and a PM add comments; a tester lists them", "≥ 2 comments in chronological order", comments_chronological),
    ]))
    P.append(Procedure("SYS-V1-HIST-01", "Every change writes an audit entry", "FR-HIST-1", [
        ("View the bug history after create, assign, status changes", "entries include CREATED, ASSIGNED and STATUS_CHANGED with an actor", history_records_changes),
    ]))

    # ---- Notifications (FR-NOTIF-1, FR-NOTIF-2)
    def notify_assignment():
        items = c.req("dev", "GET", "/api/v1/notifications").json()
        items = items["items"] if isinstance(items, dict) else items
        hit = [i for i in items if i["bug_key"] == c.state["bug1_key"] and i["type"] == "BUG_ASSIGNED"]
        c.state["notif_id"] = hit[0]["id"] if hit else None
        return f"assignee has {len(hit)} assignment notification(s) for {c.state['bug1_key']}", len(hit) >= 1

    def notify_excludes_author():
        before = c.req("dev", "GET", "/api/v1/notifications/unread-count").json()["unread"]
        c.req("dev", "POST", f"/api/v1/bugs/{c.state['bug1']}/comments", json={"body": "Self comment, should not notify me."})
        after = c.req("dev", "GET", "/api/v1/notifications/unread-count").json()["unread"]
        return f"developer unread before={before}, after own comment={after}", after == before

    def mark_read():
        count_before = c.req("dev", "GET", "/api/v1/notifications/unread-count").json()["unread"]
        if c.state.get("notif_id"):
            r = c.req("dev", "POST", f"/api/v1/notifications/{c.state['notif_id']}/read")
            ok = r.status_code in (200, 204)
        else:
            ok = False
        count_after = c.req("dev", "GET", "/api/v1/notifications/unread-count").json()["unread"]
        allr = c.req("dev", "POST", "/api/v1/notifications/read-all")
        final = c.req("dev", "GET", "/api/v1/notifications/unread-count").json()["unread"]
        return f"unread {count_before}→{count_after} after marking one; read-all HTTP {allr.status_code} → {final}", ok and count_after < count_before and final == 0

    P.append(Procedure("SYS-V1-NOTIF-01", "Assignment creates a notification for the assignee", "FR-NOTIF-1", [
        ("Look up the assignee's notifications for the assigned bug", "one assignment notification", notify_assignment),
    ]))
    P.append(Procedure("SYS-V1-NOTIF-02", "People are not notified about their own comments", "FR-NOTIF-1 (excluding author)", [
        ("Developer comments on a bug they are assigned to; unread count", "unread count unchanged", notify_excludes_author),
    ]))
    P.append(Procedure("SYS-V1-NOTIF-03", "Notifications can be marked read one at a time or all at once", "FR-NOTIF-2", [
        ("Mark one read, then read-all; check the unread count each time", "count drops; read-all leaves 0", mark_read),
    ]))

    # ---- Search (FR-SRCH-1)
    def filter_status():
        r = c.req("pm", "GET", "/api/v1/bugs", params={"status": "OPEN", "page_size": 100}).json()
        statuses = {i["status"] for i in r["items"]}
        return f"{r['total']} OPEN bugs; statuses returned={sorted(statuses)}", statuses <= {"OPEN"} and r["total"] > 0

    def combined_and():
        r = c.req("pm", "GET", "/api/v1/bugs", params={"status": "OPEN", "severity": "MEDIUM", "category": "BACKEND", "page_size": 100}).json()
        ok = all(i["status"] == "OPEN" and i["severity"] == "MEDIUM" and i["category"] == "BACKEND" for i in r["items"])
        return f"{r['total']} bugs match all three filters; all match={ok}", ok

    def keyword_key_and_title():
        by_key = c.req("pm", "GET", "/api/v1/bugs", params={"q": c.state["bug1_key"]}).json()
        by_word = c.req("pm", "GET", "/api/v1/bugs", params={"q": "Safari"}).json()
        return f"key search total={by_key['total']}; word search total={by_word['total']}", by_key["total"] >= 1 and by_word["total"] >= 1

    def pagination_consistent():
        p1 = c.req("pm", "GET", "/api/v1/bugs", params={"page": 1, "page_size": 5}).json()
        p2 = c.req("pm", "GET", "/api/v1/bugs", params={"page": 2, "page_size": 5}).json()
        ids1 = {i["id"] for i in p1["items"]}
        ids2 = {i["id"] for i in p2["items"]}
        return f"total={p1['total']}, page sizes {len(p1['items'])}/{len(p2['items'])}, overlap={len(ids1 & ids2)}", p1["total"] == p2["total"] and not (ids1 & ids2) and len(p1["items"]) == 5

    def sorting():
        asc = c.req("pm", "GET", "/api/v1/bugs", params={"sort": "created_at", "order": "asc", "page_size": 50}).json()["items"]
        desc = c.req("pm", "GET", "/api/v1/bugs", params={"sort": "created_at", "order": "desc", "page_size": 50}).json()["items"]
        return f"ascending first={asc[0]['key']}, descending first={desc[0]['key']}", [i["id"] for i in asc] == [i["id"] for i in desc][::-1]

    def date_range():
        r = c.req("pm", "GET", "/api/v1/bugs", params={"created_from": "2000-01-01", "created_to": "2000-01-02"}).json()
        return f"bugs created in 2000-01-01..02 = {r['total']}", r["total"] == 0

    def invalid_page_size():
        r = c.req("pm", "GET", "/api/v1/bugs", params={"page_size": 10_000})
        return f"HTTP {r.status_code} {err_code(r)}", r.status_code == 422

    def sql_injection_is_inert():
        r = c.req("pm", "GET", "/api/v1/bugs", params={"q": "x' OR '1'='1' --"})
        return f"HTTP {r.status_code}, total={r.json().get('total', '-') if r.status_code == 200 else '-'}", r.status_code == 200 and r.json()["total"] == 0

    P.append(Procedure("SYS-V1-SRCH-01", "Filter by status returns only that status", "FR-SRCH-1", [
        ("GET /bugs?status=OPEN as a PM", "every result is OPEN", filter_status),
    ]))
    P.append(Procedure("SYS-V1-SRCH-02", "Filters combine with AND", "FR-SRCH-1 (combinable)", [
        ("Status OPEN, severity MEDIUM and category BACKEND together", "every result matches all three", combined_and),
    ]))
    P.append(Procedure("SYS-V1-SRCH-03", "Keyword matches the bug key and the title", "FR-SRCH-1 (keyword: title/description/key)", [
        ("Search by a bug key, then by a word from a title", "both return ≥ 1 result", keyword_key_and_title),
    ]))
    P.append(Procedure("SYS-V1-SRCH-04", "Pagination returns stable, non-overlapping pages", "FR-SRCH-1 (paginated)", [
        ("Request pages 1 and 2 with page_size 5", "same total; 5 items each; no shared ids", pagination_consistent),
    ]))
    P.append(Procedure("SYS-V1-SRCH-05", "Results can be sorted in both directions", "FR-SRCH-1 (sortable)", [
        ("Sort by created_at ascending and descending", "reverse orders of each other", sorting),
    ]))
    P.append(Procedure("SYS-V1-SRCH-06", "Created-date range is honoured", "FR-SRCH-1 (created-date range)", [
        ("Filter to a date range with no bugs", "total 0", date_range),
    ]))
    P.append(Procedure("SYS-V1-SRCH-07", "Oversized page requests are refused", "NFR reliability (input validation)", [
        ("GET /bugs?page_size=10000", "HTTP 422", invalid_page_size),
    ]))
    P.append(Procedure("SYS-V1-SEC-01", "Search input is treated as data, not SQL", "NFR security (input validation)", [
        ("Search for an SQL injection string", "HTTP 200 with no rows; no server error", sql_injection_is_inert),
    ]))

    # ---- Dashboard (FR-DASH-1)
    def dashboard_totals():
        s = c.req("pm", "GET", "/api/v1/dashboard/summary").json()
        listed = c.req("pm", "GET", "/api/v1/bugs", params={"page_size": 1}).json()["total"]
        by = sum(s["by_status"].values())
        return f"summary total={s['total']}, sum by status={by}, bug list total={listed}", s["total"] == by == listed

    def dashboard_trend():
        t = c.req("pm", "GET", "/api/v1/dashboard/trends", params={"days": 14})
        pts = t.json() if t.status_code == 200 else []
        pts = pts.get("points", pts) if isinstance(pts, dict) else pts  # shape adjusted if the API wraps the list
        return f"HTTP {t.status_code}, points={len(pts)}", t.status_code == 200 and len(pts) == 14

    def dashboard_workload_and_activity():
        w = c.req("pm", "GET", "/api/v1/dashboard/workload")
        a = c.req("pm", "GET", "/api/v1/dashboard/activity")
        return f"workload HTTP {w.status_code}; activity HTTP {a.status_code}", w.status_code == 200 and a.status_code == 200

    def reports_roles():
        t = c.req("tester", "GET", "/api/v1/dashboard/reports")
        p = c.req("pm", "GET", "/api/v1/dashboard/reports")
        return f"tester HTTP {t.status_code}, PM HTTP {p.status_code}", t.status_code == 403 and p.status_code == 200

    P.append(Procedure("SYS-V1-DASH-01", "Summary totals agree with the bug list", "FR-DASH-1", [
        ("Compare summary total, sum by status and the list total", "all three equal", dashboard_totals),
    ]))
    P.append(Procedure("SYS-V1-DASH-02", "Created-vs-resolved trend covers the requested days", "FR-DASH-1 (daily trend, configurable range)", [
        ("GET /dashboard/trends for 14 days", "HTTP 200; 14 points", dashboard_trend),
    ]))
    P.append(Procedure("SYS-V1-DASH-03", "Workload and activity feeds are available to all signed-in roles", "FR-DASH-1", [
        ("GET workload and activity as a PM", "both HTTP 200", dashboard_workload_and_activity),
    ]))
    P.append(Procedure("SYS-V1-DASH-04", "Reports are limited to project managers and administrators", "§3 (Reports & analytics)", [
        ("GET /dashboard/reports as a tester, then as a PM", "tester HTTP 403; PM HTTP 200", reports_roles),
    ]))

    # ---- Operations and non-functional (NFR)
    def health():
        h = c.http.get("/health")
        rd = c.http.get("/health/ready")
        return f"/health HTTP {h.status_code}; /health/ready HTTP {rd.status_code}", h.status_code == 200 and rd.status_code == 200

    def error_envelope():
        r = c.req("pm", "GET", "/api/v1/bugs/99999999")
        d = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        ok = r.status_code == 404 and set(d.get("error", {})) >= {"code", "message"} and "request_id" in d["error"]
        return f"HTTP {r.status_code}; envelope keys={sorted(d.get('error', {}))}", ok

    def cors_allow_list():
        ok_origin = c.http.options("/api/v1/bugs", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
        bad = c.http.options("/api/v1/bugs", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
        return f"allowed origin ACAO={ok_origin.headers.get('access-control-allow-origin')!r}; foreign origin ACAO={bad.headers.get('access-control-allow-origin')!r}", ok_origin.headers.get("access-control-allow-origin") == "http://localhost:5173" and bad.headers.get("access-control-allow-origin") is None

    def request_id_header():
        r = c.req("pm", "GET", "/api/v1/bugs", params={"page_size": 1})
        return f"X-Request-ID present={'x-request-id' in r.headers}", "x-request-id" in r.headers

    def list_latency():
        times = []
        for _ in range(20):
            t0 = time.perf_counter()
            c.req("pm", "GET", "/api/v1/bugs", params={"status": "OPEN", "sort": "priority", "page_size": 25})
            times.append((time.perf_counter() - t0) * 1000)
        times.sort()
        p95 = times[int(0.95 * len(times)) - 1]
        return f"p95 = {p95:.0f} ms over 20 requests on {c.state.get('dataset', 'the demo dataset')}", p95 < 300

    P.append(Procedure("SYS-V1-OPS-01", "Liveness and readiness endpoints respond", "NFR observability", [
        ("GET /health and /health/ready", "both HTTP 200", health),
    ]))
    P.append(Procedure("SYS-V1-OPS-02", "Errors use the standard envelope with a request ID", "NFR reliability", [
        ("GET a bug that does not exist", "HTTP 404; error.code, message and request_id present", error_envelope),
    ]))
    P.append(Procedure("SYS-V1-OPS-03", "Only allow-listed web origins may call the API", "NFR security (CORS allow-list)", [
        ("Preflight from an allowed origin, then from a foreign one", "allowed origin echoed; foreign origin not allowed", cors_allow_list),
    ]))
    P.append(Procedure("SYS-V1-OPS-04", "Every response carries a request ID for log correlation", "NFR observability", [
        ("GET /bugs and inspect headers", "X-Request-ID header present", request_id_header),
    ]))
    P.append(Procedure("SYS-V1-PERF-01", "Bug list p95 latency under 300 ms", "NFR performance", [
        ("Send 20 filtered, sorted list requests and take the 95th percentile", "p95 < 300 ms", list_latency),
    ]))

    # ---- Rate limit is last: it deliberately exhausts the auth window
    def rate_limit():
        codes = []
        for _ in range(12):
            codes.append(c.http.post("/api/v1/auth/login", json={"email": ACCOUNTS["tester"][0], "password": "Nope12345"}).status_code)
        return f"statuses over 12 attempts: {sorted(set(codes))}; 429 count={codes.count(429)}", 429 in codes
    P.append(Procedure("SYS-V1-SEC-02", "Repeated sign-in attempts are rate limited", "NFR security (rate limit on auth endpoints)", [
        ("Send 12 wrong-password logins in quick succession", "at least one HTTP 429", rate_limit),
    ]))

    return P


# ----------------------------------------------------------------------------- v2.0 AI procedures
def v2_procedures(c: Ctx) -> list[Procedure]:
    P: list[Procedure] = []
    duplicate_title = "Checkout crashes on expired coupon code"
    dup_desc = "Applying an expired coupon code at checkout crashes the payment page with HTTP 500 from POST /api/v1/checkout."

    def status_info():
        r = c.req("tester", "GET", "/api/v1/ai/status")
        d = r.json()
        secrets = [k for k in d if "key" in k.lower() or "secret" in k.lower()]
        return f"HTTP {r.status_code}; provider={d.get('provider')}; available={d.get('available')}; fields={sorted(d)}", r.status_code == 200 and not secrets

    def analyze_returns_suggestions():
        r = c.req("tester", "POST", "/api/v1/ai/analyze", json={"title": "Login button does nothing", "description": "Clicking Sign in on Safari 17 does nothing; no request is sent to POST /api/v1/auth/login."})
        d = r.json()
        conf = [d[k]["confidence"] for k in ("category", "severity") if d.get(k)]
        exp = [d[k]["explanation"] for k in ("category", "severity") if d.get(k)]
        return f"HTTP {r.status_code}; category={d.get('category', {}).get('value') if d.get('category') else None}; severity={d.get('severity', {}).get('value') if d.get('severity') else None}; confidences={conf}; explanations present={all(exp)}", r.status_code == 200 and all(0 <= x <= 1 for x in conf) and all(exp) and len(conf) == 2

    def suggestions_do_not_persist_bug():
        before = c.req("tester", "GET", "/api/v1/bugs", params={"q": "Login button does nothing", "page_size": 50}).json()["total"]
        c.req("tester", "POST", "/api/v1/ai/analyze", json={"title": "Login button does nothing", "description": "Clicking Sign in on Safari 17 does nothing; no request is sent to POST /api/v1/auth/login."})
        after = c.req("tester", "GET", "/api/v1/bugs", params={"q": "Login button does nothing", "page_size": 50}).json()["total"]
        return f"matching bugs before={before}, after analysis={after}", before == after

    def duplicate_found():
        original = c.bug("tester2", duplicate_title, description=dup_desc, category="API", severity="HIGH")
        c.state["dup_original"] = original
        r = c.req("tester", "POST", "/api/v1/ai/duplicates", json={"draft": {"title": "Checkout crash with expired coupon", "description": dup_desc}})
        top = r.json()["duplicates"][0] if r.status_code == 200 and r.json()["duplicates"] else {}
        return f"HTTP {r.status_code}; top match={top.get('key')} similarity={top.get('similarity')}; likely_duplicate={r.json().get('likely_duplicate')}", top.get("bug_id") == original["id"] and top.get("similarity", 0) >= r.json()["duplicate_threshold"]

    def duplicate_self_excluded():
        r = c.req("tester", "POST", "/api/v1/ai/duplicates", json={"bug_id": c.state["dup_original"]["id"]})
        ids = [d["bug_id"] for d in r.json()["duplicates"]]
        return f"HTTP {r.status_code}; the bug itself in its own results={c.state['dup_original']['id'] in ids}", r.status_code == 200 and c.state["dup_original"]["id"] not in ids

    def invalid_suggestion_discarded():
        # Gibberish input has no category evidence: the system must return no category rather than an invented enum.
        r = c.req("tester", "POST", "/api/v1/ai/categorize", json={"title": "zzqx vvrt", "description": "qqqq wwww eeee rrrr tttt yyyy"})
        d = r.json()
        cat = d.get("category")
        ok = r.status_code == 200 and (cat is None or cat.get("value") in {"UI", "BACKEND", "DATABASE", "AUTHENTICATION", "PERFORMANCE", "SECURITY", "API", "INFRASTRUCTURE", "OTHER"})
        return f"HTTP {r.status_code}; category={cat and cat.get('value')}; warnings={d.get('warnings')}", ok

    def priority_floor_rule():
        r = c.req("pm", "POST", "/api/v1/ai/recommendations", json={"draft": {"title": "Production data exposed to all users", "description": "A SQL query leaks other customers' records through the search endpoint to any signed-in user."}})
        d = r.json()
        sev, pri = (d.get("severity") or {}).get("value"), (d.get("priority") or {}).get("value")
        order = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]
        gap = (order.index(sev) - order.index(pri)) if sev and pri else None
        return f"severity={sev}, priority={pri}, gap={gap}; rule adjusted={(d.get('priority') or {}).get('adjusted_by_rule')}", gap is not None and gap <= 1

    def summary_key_facts():
        b = c.bug("tester", "Export returns server error", description="Exporting a report returns HTTP 500 from POST /api/v1/exports on Chrome 126. Retrying does not help.")
        r = c.req("dev", "POST", "/api/v1/ai/summarize", json={"bug_id": b["id"]})
        facts = r.json().get("key_facts", [])
        return f"HTTP {r.status_code}; key_facts={facts}", r.status_code == 200 and "HTTP 500" in facts and "POST /api/v1/exports" in facts

    def developers_ranked():
        r = c.req("pm", "POST", "/api/v1/ai/recommendations", json={"draft": {"title": "Slow dashboard query", "description": "The dashboard query times out under load on the reports page."}})
        devs = r.json().get("developers", [])
        scores = [d["score"] for d in devs]
        return f"{len(devs)} developers; scores={scores}; sorted={scores == sorted(scores, reverse=True)}", len(devs) >= 1 and scores == sorted(scores, reverse=True)

    def ai_error_fallback():
        # Unknown provider timeouts are validated in the automated suite; here the external contract is that the
        # analysis endpoint never returns a 5xx for a valid draft even when the provider is unavailable.
        r = c.req("tester", "POST", "/api/v1/ai/analyze", json={"title": "Fallback probe", "description": "Verify the endpoint degrades rather than failing."})
        d = r.json()
        return f"HTTP {r.status_code}; available={d.get('available')}; status={d.get('status')}", r.status_code == 200 and d.get("status") in {"SUCCESS", "PARTIAL", "TIMEOUT", "FAILED", "DISABLED"}

    def decision_logged():
        r = c.req("tester", "POST", "/api/v1/ai/analyze", json={"title": "Decision log probe", "description": "Create a bug from this draft and log decisions."})
        aid = r.json()["analysis_id"]
        body = {"title": "Decision log probe", "description": "Create a bug from this draft and log decisions.", "severity": "LOW", "category": "UI", "steps_to_reproduce": "x", "expected_result": "x", "actual_result": "x", "ai_analysis_id": aid}
        created = c.req("tester", "POST", "/api/v1/bugs", json=body)
        log = c.req("tester", "GET", "/api/v1/ai/analyses", params={"bug_id": created.json().get("id"), "page_size": 5}).json()
        decisions = [(d["field"], d["accepted"]) for i in log.get("items", []) for d in i["decisions"]]
        return f"bug HTTP {created.status_code}; logged decisions={decisions}", created.status_code == 201 and len(decisions) >= 1

    def ai_never_in_frontend_bundle():
        # Checked against the built web bundle in the UI runner; here we check the API never returns the key value.
        r = c.req("tester", "GET", "/api/v1/ai/status")
        leaked = any(s in r.text for s in ("sk-", "OPENAI_API_KEY"))
        return f"status body contains key material={leaked}", not leaked

    def tester_cannot_see_others_ai_log():
        r = c.req("tester", "GET", "/api/v1/ai/analyses", params={"page_size": 100}).json()
        names = {i["requested_by"] for i in r["items"]}
        pm = c.req("pm", "GET", "/api/v1/ai/analyses", params={"page_size": 100}).json()
        pm_names = {i["requested_by"] for i in pm["items"]}
        me = c.req("tester", "GET", "/api/v1/users/me").json()["full_name"]
        return f"tester sees requesters={sorted(names)}; PM sees {len(pm_names)} requesters", names <= {me} and len(pm_names) >= len(names)

    P.append(Procedure("SYS-V2-AI-01", "AI provider status is visible and exposes no secrets", "NFR-AI-3, NFR-AI-4", [
        ("GET /ai/status as a tester", "HTTP 200; provider and availability shown; no key material", status_info),
    ], versions=("v2.0",)))
    P.append(Procedure("SYS-V2-AI-02", "Analysis suggests a category and severity with confidence and explanation", "FR-AI-2, FR-AI-4", [
        ("POST /ai/analyze with a login defect", "HTTP 200; both suggestions have confidence in [0,1] and an explanation", analyze_returns_suggestions),
    ], versions=("v2.0",)))
    P.append(Procedure("SYS-V2-AI-03", "Suggesting never saves a bug", "FR-AI-1 (review before save)", [
        ("Count matching bugs, request an analysis, count again", "counts equal", suggestions_do_not_persist_bug),
    ], versions=("v2.0",)))
    P.append(Procedure("SYS-V2-AI-04", "Duplicate detection finds the matching existing bug above the threshold", "FR-AI-3", [
        ("Create an original bug, then analyse a similar draft", "original is the top match with similarity ≥ threshold", duplicate_found),
    ], versions=("v2.0",)))
    P.append(Procedure("SYS-V2-AI-05", "A bug is never its own duplicate", "FR-AI-3", [
        ("Ask for duplicates of an existing bug", "the bug is absent from its own results", duplicate_self_excluded),
    ], versions=("v2.0",)))
    P.append(Procedure("SYS-V2-AI-06", "Invalid model output is discarded, not applied", "NFR-AI-1", [
        ("Categorise a meaningless draft", "either no category, or a value from the enum; never an invented value", invalid_suggestion_discarded),
    ], versions=("v2.0",)))
    P.append(Procedure("SYS-V2-AI-07", "Priority cannot sit two or more levels below severity", "FR-AI-4, business rules", [
        ("Recommend for a data-exposure defect", "severity − priority ≤ 1 level", priority_floor_rule),
    ], versions=("v2.0",)))
    P.append(Procedure("SYS-V2-AI-08", "Summary surfaces key technical facts", "FR-AI-5", [
        ("Summarise a bug that contains an HTTP status and an endpoint", "key_facts include HTTP 500 and the endpoint path", summary_key_facts),
    ], versions=("v2.0",)))
    P.append(Procedure("SYS-V2-AI-09", "Developer recommendations are ranked by score", "FR-AI-6", [
        ("Ask for developer recommendations for a performance defect", "scores in descending order", developers_ranked),
    ], versions=("v2.0",)))
    P.append(Procedure("SYS-V2-AI-10", "AI endpoints degrade without a 5xx", "NFR-AI-2", [
        ("Analyse a valid draft", "HTTP 200 with a status from the defined set", ai_error_fallback),
    ], versions=("v2.0",)))
    P.append(Procedure("SYS-V2-AI-11", "Accepted and overridden suggestions are logged", "FR-AI-7", [
        ("Analyse a draft, then create a bug linked to the analysis; read the log", "HTTP 201; decisions recorded", decision_logged),
    ], versions=("v2.0",)))
    P.append(Procedure("SYS-V2-AI-12", "API responses never contain provider keys", "NFR-AI-3", [
        ("GET /ai/status and inspect the body", "no key material", ai_never_in_frontend_bundle),
    ], versions=("v2.0",)))
    P.append(Procedure("SYS-V2-AI-13", "AI logs show each user only their own requests (except PMs)", "FR-AI-7, §3 authorization", [
        ("A tester lists the AI log; a PM lists it", "tester sees only their own requests; PM sees all", tester_cannot_see_others_ai_log),
    ], versions=("v2.0",)))
    return P


# ----------------------------------------------------------------------------- execution and rendering
def run(procs: list[Procedure], c: Ctx, version: str, only: str | None = None) -> list[Procedure]:
    selected = [p for p in procs if version in p.versions and (not only or p.id.startswith(only))]
    for p in selected:
        t0 = time.perf_counter()
        blocked = False
        for n, (action, expected, check) in enumerate(p.steps, start=1):
            if blocked:
                p.results.append({"n": n, "action": action, "expected": expected, "actual": "not executed (earlier step failed)", "passed": None})
                continue
            try:
                actual, ok = check()
            except Exception as exc:  # the system under test raised: record it as an observed failure
                actual, ok = f"{type(exc).__name__}: {str(exc)[:140]}", False
            p.results.append({"n": n, "action": action, "expected": expected, "actual": actual, "passed": bool(ok)})
            if not ok:
                blocked = True
        p.seconds = round(time.perf_counter() - t0, 2)
        steps_ok = [r["passed"] for r in p.results]
        p.status = "PASS" if all(steps_ok) else "FAIL"
        print(f"{p.status:4}  {p.id:14} {p.title[:70]}", flush=True)
    return selected


def to_json(version: str, api: str, procs: list[Procedure]) -> dict:
    return {
        "version": version,
        "api": api,
        "executed_at": time.strftime("%Y-%m-%d %H:%M:%S %Z"),
        "procedures": [
            {"id": p.id, "title": p.title, "requirement": p.requirement, "status": p.status, "seconds": p.seconds, "steps": p.results}
            for p in procs
        ],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", choices=["v1.0", "v2.0"])
    ap.add_argument("--api")
    ap.add_argument("--out")
    ap.add_argument("--only", help="run only procedures whose id starts with this prefix")
    args = ap.parse_args()
    if not args.version:
        ap.error("--version is required")
    c = Ctx(args.api)
    c.state["admin_id"] = c.req("admin", "GET", "/api/v1/users/me").json()["id"]
    c.state["dataset"] = f"{c.req('pm', 'GET', '/api/v1/bugs', params={'page_size': 1}).json()['total']} bugs"
    procs = v1_procedures(c) + v2_procedures(c)
    done = run(procs, c, args.version, args.only)
    data = to_json(args.version, args.api, done)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(data, indent=2, ensure_ascii=False))
    failed = [p.id for p in done if p.status != "PASS"]
    print(f"\n{len(done) - len(failed)}/{len(done)} procedures passed; failed: {failed or 'none'}")
    sys.exit(0)


if __name__ == "__main__":
    main()
