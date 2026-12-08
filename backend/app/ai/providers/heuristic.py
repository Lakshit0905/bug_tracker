"""Deterministic, offline provider.

Scores weighted keyword phrases per category and per impact level. Title matches count double (titles are the
densest signal). Confidence reflects how clearly the winner beats the runner-up; explanations name the exact cues,
so a reviewer can see *why* a suggestion was made. Used as the default, in CI, and as the reference baseline the
LLM provider is evaluated against in Phase 10.
"""

import re

from app.ai.text import extractive_summary, key_facts
from app.ai.types import BugDraft, RawProviderOutput

CATEGORY_LEXICON: dict[str, dict[str, float]] = {
    "UI": {
        "button": 2,
        "click": 1,
        "page": 1,
        "screen": 1,
        "layout": 2,
        "css": 2,
        "display": 1,
        "render": 1.5,
        "modal": 2,
        "dropdown": 2,
        "font": 2,
        "colour": 1.5,
        "color": 1.5,
        "alignment": 2,
        "misaligned": 2,
        "overlap": 2,
        "responsive": 2,
        "mobile view": 2,
        "icon": 1.5,
        "tooltip": 2,
        "scroll": 1.5,
        "dark mode": 2,
        "sidebar": 2,
        "dialog": 1.5,
        "label": 1,
        "text is cut": 2,
        "unreadable": 1.5,
        "focus": 1,
        "badge": 1.5,
    },
    "BACKEND": {
        "server error": 1.5,
        "service": 1,
        "background job": 2,
        "queue": 2,
        "worker": 2,
        "cron": 1.5,
        "export": 2,
        "import": 1.5,
        "csv": 2,
        "calculation": 2,
        "calculates": 2,
        "total": 1,
        "business logic": 2,
        "nullpointer": 2,
        "null pointer": 2,
        "stack trace": 1,
        "email": 1.5,
        "notification": 1.5,
        "report generation": 2,
        "rounding": 2,
        "discount": 1.5,
        "duplicate notifications": 2,
        "history": 1,
    },
    "DATABASE": {
        "database": 3,
        "sql": 3,
        "query": 2,
        "table": 1.5,
        "index": 2,
        "migration": 3,
        "deadlock": 3,
        "transaction": 2,
        "constraint": 2.5,
        "foreign key": 3,
        "postgres": 3,
        "postgresql": 3,
        "mysql": 3,
        "duplicate key": 3,
        "rollback": 2,
        "schema": 2,
        "orm": 2,
        "connection pool": 2.5,
    },
    "AUTHENTICATION": {
        "login": 3,
        "log in": 3,
        "logout": 3,
        "log out": 3,
        "sign in": 3,
        "sign-in": 3,
        "password": 3,
        "session": 2,
        "token": 2,
        "jwt": 3,
        "oauth": 3,
        "sso": 3,
        "saml": 3,
        "mfa": 3,
        "2fa": 3,
        "authentication": 3,
        "credentials": 2.5,
        "reset password": 3,
        "locked out": 3,
        "refresh token": 3,
        "logged out": 3,
    },
    "PERFORMANCE": {
        "slow": 3,
        "latency": 3,
        "timeout": 2,
        "takes": 1,
        "seconds": 1.5,
        "memory": 2,
        "cpu": 2.5,
        "leak": 1.5,
        "performance": 3,
        "load time": 3,
        "lag": 2.5,
        "freeze": 2.5,
        "hangs": 2.5,
        "throughput": 3,
        "n+1": 3,
        "spinner": 1,
        "sluggish": 3,
        "high memory": 3,
    },
    "SECURITY": {
        "xss": 4,
        "injection": 4,
        "csrf": 4,
        "vulnerability": 4,
        "exposed": 2.5,
        "unauthorized": 3,
        "privilege": 3,
        "bypass": 3,
        "secret": 2.5,
        "api key": 2.5,
        "encryption": 3,
        "cve": 4,
        "sensitive": 2,
        "access control": 3,
        "brute-force": 3,
        "brute force": 3,
        "stack trace in response": 3,
        "other users": 2,
        "pii": 3,
        "leaks": 2,
    },
    "API": {
        "api": 2.5,
        "endpoint": 3,
        "rest": 1.5,
        "http": 1.5,
        "status code": 2.5,
        "json": 2,
        "payload": 2,
        "request": 1,
        "response": 1,
        "graphql": 3,
        "webhook": 3,
        "swagger": 2.5,
        "openapi": 2.5,
        "rate limit": 2,
        "pagination": 1.5,
        "returns 500": 2,
        "returns 404": 2,
        "content type": 2,
        "page_size": 2,
    },
    "INFRASTRUCTURE": {
        "docker": 3,
        "kubernetes": 3,
        "k8s": 3,
        "container": 2.5,
        "deploy": 2.5,
        "deployment": 2.5,
        "aws": 3,
        "ec2": 3,
        "s3": 3,
        "dns": 3,
        "certificate": 2.5,
        "tls": 2,
        "nginx": 3,
        "disk": 2.5,
        "backup": 3,
        "pipeline": 2,
        "ci": 1,
        "load balancer": 3,
        "health check": 2.5,
        "restarts": 2,
        "cron job": 2,
        "server down": 3,
        "out of memory": 2,
    },
}

SEVERITY_CUES: dict[str, dict[str, float]] = {
    "CRITICAL": {
        "crash": 2,
        "crashes": 2,
        "data loss": 3,
        "lost data": 3,
        "corrupt": 3,
        "all users": 2.5,
        "every user": 2.5,
        "production down": 3,
        "outage": 3,
        "cannot log in": 2,
        "can't log in": 2,
        "security breach": 3,
        "xss": 2.5,
        "injection": 2.5,
        "exposed": 2,
        "payments fail": 3,
        "backups not": 3,
        "not uploaded": 1.5,
        "deadlock": 2,
        "leak": 1,
        "refresh token": 1,
    },
    "HIGH": {
        "error": 1,
        "fails": 1.5,
        "failed": 1.5,
        "broken": 1.5,
        "cannot": 1.5,
        "can't": 1.5,
        "unable": 1.5,
        "exception": 1.5,
        "blocks": 2,
        "blocked": 2,
        "wrong": 1.5,
        "incorrect": 1.5,
        "timeout": 1.5,
        "regression": 2,
        "500": 1.5,
        "does not": 1,
        "doesn't": 1,
        "not working": 1.5,
        "stuck": 1.5,
        "slow": 1,
    },
    "LOW": {
        "typo": 3,
        "cosmetic": 3,
        "alignment": 2.5,
        "misaligned": 2.5,
        "spelling": 3,
        "minor": 2.5,
        "tooltip": 1.5,
        "padding": 2.5,
        "font": 1.5,
        "colour": 1,
        "color": 1,
        "slightly": 2,
        "pixel": 2,
        "dark mode": 1,
        "nice to have": 3,
        "unreadable": 1,
    },
}

BUSINESS_UP = {
    "customer": 1,
    "customers": 1,
    "escalation": 1.5,
    "payment": 1.5,
    "checkout": 1.5,
    "revenue": 1.5,
    "production": 1,
    "release blocker": 2,
    "blocker": 1.5,
    "deadline": 1,
    "legal": 1.5,
    "compliance": 1.5,
    "all users": 1,
}
BUSINESS_DOWN = {
    "internal": 1,
    "staging only": 1.5,
    "workaround": 1.5,
    "rarely": 1.5,
    "edge case": 1.5,
    "occasionally": 1,
    "cosmetic": 1,
    "test environment": 1,
}

LEVELS = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]


def _phrase_hits(text: str, phrase: str) -> int:
    return len(re.findall(rf"(?<![\w-]){re.escape(phrase)}(?![\w-])", text))


def _score(draft: BugDraft, lexicon: dict[str, float]) -> tuple[float, list[str]]:
    title, body = draft.title.lower(), draft.full_text.lower()
    score, cues = 0.0, []
    for phrase, weight in lexicon.items():
        n_title, n_body = _phrase_hits(title, phrase), _phrase_hits(body, phrase)
        if n_body:
            score += weight * (min(n_body, 3) + n_title)  # title counts again (double weight)
            cues.append(phrase)
    return score, cues


def _quote(cues: list[str], n: int = 3) -> str:
    return ", ".join(f"“{c}”" for c in cues[:n])


class HeuristicProvider:
    name = "heuristic"
    model = "keyword-rules-v1"
    available = True

    def analyze(self, draft: BugDraft) -> RawProviderOutput:
        return RawProviderOutput(
            category=self._category(draft),
            severity=(severity := self._severity(draft)),
            priority=self._priority(draft, severity["value"]),
            summary=extractive_summary(draft.description),
            key_facts=key_facts(draft.full_text),
        )

    def _category(self, draft: BugDraft) -> dict:
        scored = sorted(((*_score(draft, lex), cat) for cat, lex in CATEGORY_LEXICON.items()), reverse=True)
        (best, cues, cat), (second, _, _) = scored[0], scored[1]
        if best == 0:
            return {"value": "OTHER", "confidence": 0.25, "explanation": "No category-specific terms were found."}
        margin = (best - second) / best
        confidence = round(min(0.95, 0.45 + 0.5 * margin + 0.02 * min(best, 5)), 2)
        return {"value": cat, "confidence": confidence, "explanation": f"Mentions {_quote(cues)}."}

    def _severity(self, draft: BugDraft) -> dict:
        scores = {lvl: _score(draft, cues) for lvl, cues in SEVERITY_CUES.items()}
        crit, high, low = scores["CRITICAL"], scores["HIGH"], scores["LOW"]
        if crit[0] >= 2.5:
            value, cues, strength = "CRITICAL", crit[1], crit[0]
        elif high[0] >= 2 and high[0] >= low[0]:
            value, cues, strength = "HIGH", high[1], high[0]
        elif low[0] >= 2 and low[0] > high[0]:
            value, cues, strength = "LOW", low[1], low[0]
        else:
            return {
                "value": "MEDIUM",
                "confidence": 0.45,
                "explanation": "No strong impact signals; defaulting to medium.",
            }
        confidence = round(min(0.92, 0.5 + 0.06 * strength), 2)
        return {"value": value, "confidence": confidence, "explanation": f"Impact cues: {_quote(cues)}."}

    def _priority(self, draft: BugDraft, severity: str) -> dict:
        up, up_cues = _score(draft, BUSINESS_UP)
        down, down_cues = _score(draft, BUSINESS_DOWN)
        index = LEVELS.index(severity) + (1 if up >= 2 else 0) - (1 if down >= 2 else 0)
        value = LEVELS[max(0, min(3, index))]
        reasons = [f"follows {severity.lower()} severity"]
        if up >= 2:
            reasons.append(f"raised for business impact ({_quote(up_cues, 2)})")
        if down >= 2:
            reasons.append(f"lowered because of {_quote(down_cues, 2)}")
        confidence = round(min(0.85, 0.45 + 0.05 * (up + down)), 2)
        return {"value": value, "confidence": confidence, "explanation": "Priority " + "; ".join(reasons) + "."}
