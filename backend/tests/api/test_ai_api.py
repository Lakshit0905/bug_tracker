"""AI API: roles, schemas, fallbacks for every failure mode, decision capture, stats, and secret handling."""

import json
import logging
import time

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.providers.base import DisabledProvider
from app.ai.providers.heuristic import HeuristicProvider
from app.ai.providers.openai_provider import OpenAIProvider
from app.ai.service import get_ai_provider
from app.ai.types import ProviderError, RawProviderOutput
from app.core.config import get_settings
from app.core.enums import BugStatus, Category, HistoryAction, RoleName
from app.models import AIAnalysis, AIDecision, BugHistory
from tests.api.helpers import BUGS, bug_payload
from tests.factories import auth_headers, make_bug, make_user

pytestmark = pytest.mark.api
AI = "/api/v1/ai"

LOGIN_DRAFT = {
    "title": "Login fails with SSO for all users",
    "description": "Users cannot sign in; the SAML assertion is rejected after the 2.3 release. Customer escalation.",
    "steps_to_reproduce": "1. Open /login\n2. Choose SSO",
    "actual_result": "401 on POST /api/v1/auth/login",
}


class FakeProvider:
    def __init__(self, name="fake", output=None, exc=None, delay=0.0, available=True):
        self.name, self.model, self._out, self._exc, self._delay, self.available = (
            name,
            "fake-1",
            output,
            exc,
            delay,
            available,
        )
        self.calls = 0

    def analyze(self, draft):
        self.calls += 1
        if self._delay:
            time.sleep(self._delay)
        if self._exc:
            raise self._exc
        return self._out or RawProviderOutput()


@pytest.fixture
def use_provider(app):
    def _use(p):
        app.dependency_overrides[get_ai_provider] = lambda: p
        return p

    _use(HeuristicProvider())
    return _use


def analyze(client, user, draft=LOGIN_DRAFT, path="/analyze"):
    return client.post(f"{AI}{path}", json=draft, headers=auth_headers(user))


# ================================================================== happy path & schema


def test_analyze_returns_validated_suggestions_and_persists(
    client: TestClient, team, db_session: Session, use_provider
):
    res = analyze(client, team.tester)
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "SUCCESS" and body["available"] is True and body["message"] is None
    assert body["provider"] == "heuristic"
    assert body["category"]["value"] == "AUTHENTICATION"
    assert body["severity"]["value"] == "CRITICAL" and body["priority"]["value"] == "CRITICAL"
    assert 0 <= body["category"]["confidence"] <= 1 and body["category"]["explanation"]
    assert "HTTP 401" in body["key_facts"]
    row = db_session.get(AIAnalysis, body["analysis_id"])
    assert row.requested_by_id == team.tester.id and row.result["category"]["value"] == "AUTHENTICATION"
    assert row.input["title"] == LOGIN_DRAFT["title"]


@pytest.mark.parametrize(
    ("path", "roles_allowed"),
    [
        ("/analyze", {"tester", "pm"}),
        ("/categorize", {"tester", "pm"}),
    ],
)
def test_draft_endpoints_roles(client, team, use_provider, path, roles_allowed):
    for role in ("tester", "dev", "pm", "admin"):
        assert analyze(client, getattr(team, role), path=path).status_code == (200 if role in roles_allowed else 403), (
            role
        )


@pytest.mark.parametrize(
    ("path", "roles_allowed"),
    [
        ("/recommendations", {"tester", "pm"}),
        ("/duplicates", {"tester", "dev", "pm", "admin"}),
        ("/summarize", {"tester", "dev", "pm", "admin"}),
    ],
)
def test_target_endpoints_roles(client, team, use_provider, path, roles_allowed):
    for role in ("tester", "dev", "pm", "admin"):
        res = client.post(f"{AI}{path}", json={"draft": LOGIN_DRAFT}, headers=auth_headers(getattr(team, role)))
        assert res.status_code == (200 if role in roles_allowed else 403), role


@pytest.mark.parametrize(
    "body",
    [
        {"title": "ab", "description": "long enough description"},
        {"title": "Valid", "description": "short"},
        {**LOGIN_DRAFT, "priority": "HIGH"},
    ],
)
def test_draft_validation(client, team, use_provider, body):
    assert client.post(f"{AI}/analyze", json=body, headers=auth_headers(team.tester)).status_code == 422


@pytest.mark.parametrize("body", [{}, {"draft": LOGIN_DRAFT, "bug_id": 1}, {"bug_id": 0}])
def test_target_requires_exactly_one_of_draft_or_bug(client, team, use_provider, body):
    assert client.post(f"{AI}/duplicates", json=body, headers=auth_headers(team.tester)).status_code == 422


def test_existing_bug_target_and_unknown_bug(client, team, db_session, use_provider):
    bug = make_bug(
        db_session, team.tester, title="Export takes 40 seconds", description="Very slow CSV export with high CPU."
    )
    res = client.post(f"{AI}/summarize", json={"bug_id": bug.id}, headers=auth_headers(team.dev))
    assert res.status_code == 200 and res.json()["summary"] and res.json()["category"] is None
    assert db_session.get(AIAnalysis, res.json()["analysis_id"]).bug_id == bug.id
    assert client.post(f"{AI}/summarize", json={"bug_id": 999999}, headers=auth_headers(team.dev)).status_code == 404


def test_categorize_returns_no_duplicates_or_developers(client, team, use_provider):
    body = analyze(client, team.tester, path="/categorize").json()
    assert body["category"]["value"] == "AUTHENTICATION" and body["duplicates"] == [] and body["developers"] == []


# ================================================================== duplicates & developers


def test_duplicate_detection_flags_near_duplicate(client, team, db_session, use_provider):
    existing = make_bug(
        db_session,
        team.tester,
        title="Login fails with SSO",
        description="SAML assertion rejected; users cannot sign in.",
    )
    make_bug(
        db_session,
        team.tester,
        title="Chart legend overlaps bars",
        description="Legend covers the bars on small screens.",
    )
    body = client.post(f"{AI}/duplicates", json={"draft": LOGIN_DRAFT}, headers=auth_headers(team.dev)).json()
    assert body["provider"] == "local" and body["status"] == "SUCCESS"
    assert body["duplicates"][0]["key"] == existing.key
    assert body["likely_duplicate"] is (body["duplicates"][0]["similarity"] >= body["duplicate_threshold"])
    assert body["likely_duplicate"] is True


def test_existing_bug_is_not_its_own_duplicate(client, team, db_session, use_provider):
    bug = make_bug(
        db_session,
        team.tester,
        title="Login fails with SSO",
        description="SAML assertion rejected; users cannot sign in.",
    )
    keys = [
        x["key"]
        for x in client.post(f"{AI}/duplicates", json={"bug_id": bug.id}, headers=auth_headers(team.dev)).json()[
            "duplicates"
        ]
    ]
    assert bug.key not in keys


def test_developer_recommendation_prefers_experience_then_availability(client, team, db_session, use_provider):
    # dev2 resolved two AUTHENTICATION bugs; dev has none but is idle; an inactive dev must never appear.
    for _ in range(2):
        b = make_bug(
            db_session, team.tester, category=Category.AUTHENTICATION, status=BugStatus.RESOLVED, assignee=team.dev2
        )
        db_session.add(
            BugHistory(
                bug_id=b.id,
                actor_id=team.dev2.id,
                action=HistoryAction.STATUS_CHANGED,
                field_name="status",
                old_value="IN_PROGRESS",
                new_value="RESOLVED",
            )
        )
    ghost = make_user(db_session, RoleName.DEVELOPER, full_name="Gone Developer", is_active=False)
    db_session.flush()
    devs = analyze(client, team.pm).json()["developers"]
    assert devs[0]["developer_id"] == team.dev2.id
    assert any("authentication experience" in r for r in devs[0]["reasons"])
    assert ghost.id not in [d["developer_id"] for d in devs]
    assert all(0 <= d["score"] <= 1 for d in devs)


# ================================================================== failure modes → manual fallback


@pytest.mark.parametrize(
    ("provider", "status", "message"),
    [
        (DisabledProvider(), "DISABLED", "switched off"),
        (FakeProvider(exc=ProviderError("HTTP 503")), "FAILED", "unavailable"),
        (FakeProvider(exc=RuntimeError("bug in provider")), "FAILED", "unavailable"),
        (
            FakeProvider(output=RawProviderOutput(category={"value": "NONSENSE"}, severity="HIGH")),
            "FAILED",
            "unavailable",
        ),
    ],
)
def test_provider_failures_degrade_to_manual_with_200(
    client, team, db_session, use_provider, provider, status, message
):
    use_provider(provider)
    make_bug(
        db_session,
        team.tester,
        title="Login fails with SSO",
        description="SAML assertion rejected; users cannot sign in.",
    )
    res = analyze(client, team.tester)
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == status and body["available"] is False and message in body["message"]
    assert body["category"] is None and body["severity"] is None
    # Local features still work so the reporter still gets duplicate warnings and developer hints.
    assert body["duplicates"] and body["developers"]
    assert db_session.get(AIAnalysis, body["analysis_id"]).status.value == status


def test_timeout_is_enforced(client, team, use_provider, monkeypatch):
    monkeypatch.setattr(get_settings(), "ai_timeout_seconds", 0.2)
    use_provider(
        FakeProvider(output=RawProviderOutput(category={"value": "UI", "confidence": 1, "explanation": "x"}), delay=2)
    )
    started = time.perf_counter()
    body = analyze(client, team.tester).json()
    assert time.perf_counter() - started < 1.5
    assert body["status"] == "TIMEOUT" and "took too long" in body["message"]


def test_partially_invalid_output_keeps_valid_fields_and_warns(client, team, use_provider):
    use_provider(
        FakeProvider(
            output=RawProviderOutput(
                category={"value": "UI", "confidence": 0.9, "explanation": "layout"},
                severity={"value": "SUPER-HIGH", "confidence": 0.9, "explanation": "?"},
                priority={"value": "LOW", "confidence": 0.2, "explanation": "?"},
            )
        )
    )
    body = analyze(client, team.tester).json()
    assert body["status"] == "PARTIAL" and body["available"] is True
    assert body["category"]["value"] == "UI" and body["severity"] is None
    assert body["priority"]["low_confidence"] is True
    assert any("left out: severity" in w for w in body["warnings"])


def test_business_rule_adjustment_is_visible(client, team, use_provider):
    use_provider(
        FakeProvider(
            output=RawProviderOutput(
                category={"value": "SECURITY", "confidence": 0.9, "explanation": "xss"},
                severity={"value": "LOW", "confidence": 0.9, "explanation": "?"},
                priority={"value": "LOW", "confidence": 0.9, "explanation": "?"},
            )
        )
    )
    body = analyze(client, team.tester).json()
    assert body["severity"]["value"] == "MEDIUM" and body["severity"]["adjusted_by_rule"]
    assert any("security" in w.lower() for w in body["warnings"])


# ================================================================== decisions


def create_with(client, user, analysis_id, **fields):
    return client.post(BUGS, json=bug_payload(ai_analysis_id=analysis_id, **fields), headers=auth_headers(user))


def decisions_for(db, analysis_id):
    return {
        d.field.value: d for d in db.execute(select(AIDecision).where(AIDecision.analysis_id == analysis_id)).scalars()
    }


def test_tester_creation_records_category_and_severity_but_not_priority(client, team, db_session, use_provider):
    a = analyze(client, team.tester).json()
    res = create_with(client, team.tester, a["analysis_id"], category="AUTHENTICATION", severity="HIGH")
    assert res.status_code == 201
    dec = decisions_for(db_session, a["analysis_id"])
    assert set(dec) == {"CATEGORY", "SEVERITY"}
    assert dec["CATEGORY"].accepted is True and dec["CATEGORY"].final_value == "AUTHENTICATION"
    assert dec["SEVERITY"].accepted is False and (dec["SEVERITY"].suggested_value, dec["SEVERITY"].final_value) == (
        "CRITICAL",
        "HIGH",
    )
    assert db_session.get(AIAnalysis, a["analysis_id"]).bug_id == res.json()["id"]


def test_pm_creation_records_priority_and_followups_record_once(client, team, db_session, use_provider):
    a = analyze(client, team.tester).json()
    bug = create_with(client, team.tester, a["analysis_id"], category="AUTHENTICATION", severity="CRITICAL").json()
    h = auth_headers(team.pm)
    client.put(f"{BUGS}/{bug['id']}/priority", json={"priority": "CRITICAL"}, headers=h)
    client.put(f"{BUGS}/{bug['id']}/priority", json={"priority": "LOW"}, headers=h)  # later change isn't a new decision
    top_dev = a["developers"][0]["developer_id"]
    client.put(f"{BUGS}/{bug['id']}/assignee", json={"assignee_id": top_dev}, headers=h)
    dec = decisions_for(db_session, a["analysis_id"])
    assert dec["PRIORITY"].accepted is True and dec["PRIORITY"].final_value == "CRITICAL"
    assert dec["ASSIGNEE"].accepted is True and dec["ASSIGNEE"].decided_by_id == team.pm.id

    a2 = analyze(client, team.pm).json()
    create_with(client, team.pm, a2["analysis_id"], category="UI", severity="LOW", priority="LOW")
    dec2 = decisions_for(db_session, a2["analysis_id"])
    assert set(dec2) >= {"CATEGORY", "SEVERITY", "PRIORITY"} and not dec2["PRIORITY"].accepted


def test_analysis_cannot_be_reused_or_borrowed(client, team, db_session, use_provider):
    a = analyze(client, team.tester).json()["analysis_id"]
    assert create_with(client, team.tester, a).status_code == 201
    reused = create_with(client, team.tester, a)
    assert reused.status_code == 409 and reused.json()["error"]["code"] == "ANALYSIS_ALREADY_USED"
    other = analyze(client, team.tester2).json()["analysis_id"]
    borrowed = create_with(client, team.tester, other)
    assert borrowed.status_code == 403 and borrowed.json()["error"]["code"] == "NOT_ANALYSIS_OWNER"
    assert create_with(client, team.tester, 999999).status_code == 404


def test_rejected_link_rolls_back_the_bug(client, team, db_session, use_provider):
    """The bug and its decisions are one transaction: a bad analysis id must not leave an orphan bug behind."""
    other = analyze(client, team.tester2).json()["analysis_id"]
    before = client.get(BUGS, headers=auth_headers(team.pm)).json()["total"]
    create_with(client, team.tester, other)
    assert client.get(BUGS, headers=auth_headers(team.pm)).json()["total"] == before


def test_duplicate_decisions(client, team, db_session, use_provider):
    existing = make_bug(
        db_session,
        team.tester,
        title="Login fails with SSO",
        description="SAML assertion rejected; users cannot sign in.",
    )
    a = analyze(client, team.tester).json()
    assert a["likely_duplicate"]
    create_with(client, team.tester, a["analysis_id"])
    assert decisions_for(db_session, a["analysis_id"])["DUPLICATE"].final_value == "CREATED_NEW"

    b = analyze(client, team.tester).json()
    res = client.post(
        f"{AI}/analyses/{b['analysis_id']}/decisions",
        json={"action": "OPENED_EXISTING", "duplicate_bug_id": existing.id},
        headers=auth_headers(team.tester),
    )
    assert res.status_code == 201 and res.json()["accepted"] is True and res.json()["final_value"] == "OPENED_EXISTING"
    again = client.post(
        f"{AI}/analyses/{b['analysis_id']}/decisions",
        json={"action": "OPENED_EXISTING", "duplicate_bug_id": existing.id},
        headers=auth_headers(team.tester),
    )
    assert again.status_code == 409
    stranger = client.post(
        f"{AI}/analyses/{b['analysis_id']}/decisions",
        json={"action": "OPENED_EXISTING", "duplicate_bug_id": existing.id},
        headers=auth_headers(team.tester2),
    )
    assert stranger.status_code == 403


# ================================================================== log & stats


def test_analyses_list_and_stats_scope(client, team, db_session, use_provider):
    a = analyze(client, team.tester).json()
    create_with(client, team.tester, a["analysis_id"], category="AUTHENTICATION", severity="HIGH")
    analyze(client, team.tester2)

    mine = client.get(f"{AI}/analyses", headers=auth_headers(team.tester)).json()
    assert {i["requested_by"] for i in mine["items"]} == {"Tess Tester"}
    assert mine["items"][0]["bug_key"] and len(mine["items"][0]["decisions"]) == 2
    everyone = client.get(f"{AI}/analyses", headers=auth_headers(team.pm)).json()
    assert {i["requested_by"] for i in everyone["items"]} >= {"Tess Tester", "Tom Tester"}
    assert client.get(f"{AI}/analyses", headers=auth_headers(team.dev)).status_code == 403

    s = client.get(f"{AI}/stats", headers=auth_headers(team.pm)).json()
    fields = {f["field"]: f for f in s["fields"]}
    assert fields["CATEGORY"]["decisions"] == 1 and fields["CATEGORY"]["acceptance_rate"] == 1.0
    assert fields["SEVERITY"]["acceptance_rate"] == 0.0
    assert fields["ASSIGNEE"]["acceptance_rate"] is None
    assert s["analyses"] == 2 and s["by_status"]["SUCCESS"] == 2 and s["avg_latency_ms"] is not None
    assert client.get(f"{AI}/stats", headers=auth_headers(team.tester2)).json()["analyses"] == 1


# ================================================================== secrets


def test_api_key_never_leaves_the_server(client, team, use_provider, monkeypatch, caplog):
    secret = "sk-live-SUPERSECRET-0123456789"
    settings = get_settings()
    monkeypatch.setattr(settings, "openai_api_key", SecretStr(secret))
    monkeypatch.setattr(settings, "openai_base_url", "https://llm.example/v1")

    def handler(request: httpx.Request) -> httpx.Response:
        content = {
            "category": {"value": "AUTHENTICATION", "confidence": 0.9, "explanation": "login"},
            "severity": {"value": "HIGH", "confidence": 0.8, "explanation": "blocked"},
            "priority": {"value": "HIGH", "confidence": 0.7, "explanation": "users"},
            "summary": "Login fails.",
            "key_facts": [],
        }
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(content)}}]})

    use_provider(OpenAIProvider(settings, client=httpx.Client(transport=httpx.MockTransport(handler))))
    caplog.set_level(logging.DEBUG)
    responses = [
        client.get(f"{AI}/status", headers=auth_headers(team.tester)),
        analyze(client, team.tester),
        client.get(f"{AI}/analyses", headers=auth_headers(team.pm)),
        client.get("/openapi.json"),
    ]
    assert responses[1].json()["provider"] == "openai" and responses[0].json()["available"] is True
    for r in responses:
        assert secret not in r.text
    assert secret not in caplog.text
    assert "SecretStr('**********')" in repr(settings.openai_api_key)


def test_bug_create_documents_ai_analysis_errors(client):
    """Regression (P9-3): POST /bugs can return 404/409 for ai_analysis_id; the published contract must say so."""
    op = client.get("/openapi.json").json()["paths"]["/api/v1/bugs"]["post"]
    assert {"401", "403", "404", "409", "422"} <= set(op["responses"])
    assert "ai_analysis_id" in client.get("/openapi.json").json()["components"]["schemas"]["BugCreate"]["properties"]
