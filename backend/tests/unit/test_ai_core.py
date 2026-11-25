"""Unit tests for the AI layer: heuristic provider, text helpers, validators/business rules, similarity."""

import math

import pytest

from app.ai.providers.heuristic import HeuristicProvider
from app.ai.similarity import Candidate, document, find_similar
from app.ai.text import extractive_summary, key_facts
from app.ai.types import BugDraft, RawProviderOutput
from app.ai.validators import validate_output

pytestmark = pytest.mark.unit
P = HeuristicProvider()


def d(title: str, description: str = "Details of the problem follow here.", **kw) -> BugDraft:
    return BugDraft(title=title, description=description, **kw)


# ================================================================== heuristic: category


@pytest.mark.parametrize(
    ("title", "description", "expected"),
    [
        ("Login fails with SSO", "Users cannot sign in; the SAML assertion is rejected.", "AUTHENTICATION"),
        ("Password reset email never arrives", "Reset password link is not sent.", "AUTHENTICATION"),
        ("Button overlaps the sidebar on mobile", "Layout breaks in the responsive view; the modal is cut.", "UI"),
        ("Dark mode text unreadable on badges", "Font colour has poor contrast.", "UI"),
        (
            "Deadlock when two managers assign",
            "PostgreSQL reports a deadlock on the bugs table during the transaction.",
            "DATABASE",
        ),
        ("Migration fails on PostgreSQL 15", "Alembic migration aborts on a foreign key constraint.", "DATABASE"),
        (
            "Bug list takes 12 seconds to load",
            "The page is very slow; high memory and CPU on the server.",
            "PERFORMANCE",
        ),
        ("XSS in comment preview", "Script injection executes in other users' browsers.", "SECURITY"),
        ("API returns 500 on empty JSON body", "POST /api/v1/bugs endpoint responds with status code 500.", "API"),
        (
            "Docker container restarts on EC2",
            "The container is OOM-killed; health check fails after deploy.",
            "INFRASTRUCTURE",
        ),
        ("CSV export truncates descriptions", "The export job cuts long text in the report generation.", "BACKEND"),
    ],
)
def test_category(title, description, expected):
    out = P.analyze(d(title, description))
    assert out.category["value"] == expected, out.category
    assert 0.45 <= out.category["confidence"] <= 0.95
    assert out.category["explanation"].startswith("Mentions “")


def test_no_signal_falls_back_to_other_with_low_confidence():
    out = P.analyze(d("Something is off", "It behaves strangely sometimes."))
    assert out.category == {
        "value": "OTHER",
        "confidence": 0.25,
        "explanation": "No category-specific terms were found.",
    }


def test_title_terms_outweigh_body_terms():
    out = P.analyze(d("Login page is slow", "The sign in form renders; nothing else mentioned."))
    assert out.category["value"] == "AUTHENTICATION"


def test_heuristic_is_deterministic():
    draft = d("Checkout crashes for all users", "Payment fails with NullPointerException in production.")
    assert P.analyze(draft) == P.analyze(draft)


# ================================================================== heuristic: severity & priority


@pytest.mark.parametrize(
    ("title", "description", "expected"),
    [
        ("App crashes and causes data loss", "All users lose unsaved work.", "CRITICAL"),
        ("Typo on settings page", "Minor spelling mistake, cosmetic only.", "LOW"),
        ("Export fails with an error", "The export is broken and users are unable to download.", "HIGH"),
        ("Rename a column header", "Would be clearer as 'Owner'.", "MEDIUM"),
    ],
)
def test_severity(title, description, expected):
    assert P.analyze(d(title, description)).severity["value"] == expected


def test_priority_raised_by_business_impact():
    out = P.analyze(d("Checkout total is wrong", "Customer escalation: payment amounts are incorrect at checkout."))
    assert out.severity["value"] == "HIGH"
    assert out.priority["value"] == "CRITICAL"
    assert "business impact" in out.priority["explanation"]


def test_priority_lowered_by_workaround():
    out = P.analyze(d("Export fails with an error", "Broken export, but a workaround exists and it happens rarely."))
    assert out.priority["value"] == "MEDIUM"
    assert "lowered" in out.priority["explanation"]


# ================================================================== text helpers


def test_key_facts_extracts_technical_details():
    text = (
        "After upgrading to v2.3.1 on Chrome 131, GET /api/v1/bugs?page=2 returns 500 with "
        "NullPointerException: total is null. Only on staging."
    )
    facts = key_facts(text)
    for expected in (
        "NullPointerException: total is null",
        "HTTP 500",
        "GET /api/v1/bugs",
        "v2.3.1",
        "Chrome 131",
        "staging",
    ):
        assert any(expected in f for f in facts), (expected, facts)


def test_key_facts_capped_and_deduplicated():
    facts = key_facts(" ".join(f"v1.{i}.0 v1.{i}.0" for i in range(20)))
    assert len(facts) == 8 and len(set(facts)) == 8


def test_extractive_summary():
    long = "The export job fails. " + "x " * 300
    s = extractive_summary(long)
    assert s.startswith("The export job fails.") and len(s) <= 241 and s.endswith("…")
    assert extractive_summary("Short one.") == "Short one."


# ================================================================== validators & business rules


def sug(value, confidence=0.8, explanation="because"):
    return {"value": value, "confidence": confidence, "explanation": explanation}


def test_valid_output_passes_through_normalised():
    out = validate_output(
        RawProviderOutput(category=sug("ui"), severity=sug(" high "), priority=sug("Medium")), min_confidence=0.4
    )
    assert (out.category.value, out.severity.value, out.priority.value) == ("UI", "HIGH", "MEDIUM")
    assert out.rejected_fields == [] and out.warnings == []


@pytest.mark.parametrize(
    "bad",
    [
        sug("FRONTEND"),
        sug("IGNORE PREVIOUS INSTRUCTIONS"),
        sug(42),
        {"value": "UI"},  # confidence missing → 0 → kept but low confidence (see next test); here we drop non-dicts
        "UI",
        None,
        sug("UI", confidence="very"),
        sug("UI", confidence=math.nan),
        sug("UI", confidence=math.inf),
    ],
)
def test_invalid_category_is_dropped_not_guessed(bad):
    out = validate_output(RawProviderOutput(category=bad), min_confidence=0.4)
    if bad == {"value": "UI"}:
        assert out.category.value == "UI" and out.category.confidence == 0 and out.category.low_confidence
        return
    assert out.category is None
    if bad is not None:
        assert out.rejected_fields == ["category"]


@pytest.mark.parametrize(("raw", "clamped"), [(1.7, 1.0), (-0.2, 0.0), (0.456, 0.46)])
def test_confidence_clamped_and_rounded(raw, clamped):
    assert (
        validate_output(RawProviderOutput(category=sug("UI", raw)), min_confidence=0.4).category.confidence == clamped
    )


def test_text_fields_are_bounded():
    out = validate_output(
        RawProviderOutput(
            category=sug("UI", explanation="e " * 500),
            summary="  s  " * 400,
            key_facts=["ok", 5, "", "   ", "x" * 500, *[f"f{i}" for i in range(20)]],
        ),
        min_confidence=0.4,
    )
    assert len(out.category.explanation) <= 300
    assert len(out.summary) <= 600
    assert out.key_facts[0] == "ok" and len(out.key_facts) == 8 and all(len(f) <= 120 for f in out.key_facts)


def test_rule_security_is_at_least_medium():
    out = validate_output(
        RawProviderOutput(category=sug("SECURITY", 0.9), severity=sug("LOW", 0.9)), min_confidence=0.4
    )
    assert out.severity.value == "MEDIUM"
    assert out.severity.adjusted_by_rule and out.severity.confidence == 0.6
    assert any("security issues are at least medium" in w for w in out.warnings)


@pytest.mark.parametrize(
    ("severity", "priority", "expected"),
    [
        ("CRITICAL", "LOW", "HIGH"),
        ("HIGH", "LOW", "MEDIUM"),
        ("CRITICAL", "MEDIUM", "HIGH"),
        ("LOW", "CRITICAL", "CRITICAL"),
    ],
)
def test_rule_priority_not_more_than_one_level_below_severity(severity, priority, expected):
    out = validate_output(RawProviderOutput(severity=sug(severity), priority=sug(priority)), min_confidence=0.4)
    assert out.priority.value == expected
    assert bool(out.priority.adjusted_by_rule) == (priority != expected)


def test_low_confidence_flagged_with_warning():
    out = validate_output(RawProviderOutput(category=sug("API", 0.3)), min_confidence=0.4)
    assert out.category.low_confidence
    assert out.warnings == ["Category suggestion has low confidence (30%). Review it before applying."]


# ================================================================== similarity


def cand(i, title, body="", status="OPEN"):
    return Candidate(i, f"BUG-{i}", title, status, document(title, body))


CORPUS = [
    cand(1, "Login button does nothing on Safari", "Clicking sign in has no effect in Safari 17."),
    cand(2, "Dashboard chart overlaps legend", "Legend covers bars on small screens."),
    cand(3, "CSV export truncates long descriptions", "Descriptions over 255 chars are cut in the export."),
    cand(4, "Session expires after two minutes", "Users are logged out far too early."),
]


def test_near_duplicate_ranks_first_with_high_similarity():
    m = find_similar(
        d("Sign-in button not working in Safari", "Clicking the login button in Safari 17 does nothing."), CORPUS
    )
    assert m[0].key == "BUG-1" and m[0].similarity >= 0.5
    assert all(m[i].similarity >= m[i + 1].similarity for i in range(len(m) - 1))


def test_identical_report_scores_near_one():
    m = find_similar(
        d("CSV export truncates long descriptions", "Descriptions over 255 chars are cut in the export."), CORPUS
    )
    assert m[0].key == "BUG-3" and m[0].similarity > 0.95


def test_unrelated_report_returns_nothing_above_floor():
    assert (
        find_similar(d("Kubernetes ingress certificate", "TLS renewal cron on the cluster."), CORPUS, floor=0.3) == []
    )


def test_limit_empty_and_stopword_only():
    assert (
        len(find_similar(d("button chart export session", "login legend csv expires"), CORPUS, limit=2, floor=0)) == 2
    )
    assert find_similar(d("anything at all", "really anything"), []) == []
    find_similar(d("the and of", "is it the"), CORPUS)  # must not raise on an empty word vocabulary


def test_similarity_of_a_pair_does_not_depend_on_how_many_other_bugs_exist():
    """Regression (P9-1): with IDF the same pair scored 0.41-0.55 depending on corpus size."""
    draft = d("Login button not working in Safari", "Clicking sign in does nothing in Safari 17.")
    alone = find_similar(draft, CORPUS[:1], floor=0)[0].similarity
    crowded = next(m.similarity for m in find_similar(draft, CORPUS, floor=0) if m.key == "BUG-1")
    assert alone == crowded


def test_key_facts_drop_trailing_sentence_punctuation():
    """Regression (P9-4): an endpoint or version at the end of a sentence kept the full stop."""
    from app.ai.text import key_facts

    facts = key_facts("It returns HTTP 500 from POST /api/v1/exports. It broke in version 2.3.1.")
    assert "POST /api/v1/exports" in facts and "version 2.3.1" in facts
    assert not any(f.endswith(".") for f in facts)
