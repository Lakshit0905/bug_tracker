"""Validation of provider output against the domain and business rules.

Model output is untrusted: values must be valid enum members, confidences finite numbers in [0, 1], text bounded.
Anything invalid is dropped (never coerced into a guess) and reported in `rejected_fields`. Business rules then
reconcile the suggestions with each other and say so in `warnings`, so the user sees every adjustment.
"""

import math
from typing import Any

from app.ai.types import RawProviderOutput, Suggestion, ValidatedOutput
from app.core.enums import Category, Priority, Severity

MAX_EXPLANATION = 300
MAX_SUMMARY = 600
MAX_FACTS = 8
MAX_FACT_LEN = 120

_ALLOWED = {
    "category": {c.value for c in Category},
    "severity": {s.value for s in Severity},
    "priority": {p.value for p in Priority},
}
_RANK = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}


def _clean_suggestion(field: str, raw: Any, min_confidence: float) -> Suggestion | None:
    if not isinstance(raw, dict):
        return None
    value = raw.get("value")
    if not isinstance(value, str) or value.strip().upper() not in _ALLOWED[field]:
        return None
    try:
        confidence = float(raw.get("confidence", 0))
    except (TypeError, ValueError):
        return None
    if not math.isfinite(confidence):
        return None
    confidence = round(min(1.0, max(0.0, confidence)), 2)
    explanation = raw.get("explanation") if isinstance(raw.get("explanation"), str) else ""
    explanation = " ".join(explanation.split())[:MAX_EXPLANATION]
    return Suggestion(
        value=value.strip().upper(),
        confidence=confidence,
        explanation=explanation,
        low_confidence=confidence < min_confidence,
    )


def validate_output(raw: RawProviderOutput, *, min_confidence: float) -> ValidatedOutput:
    out = ValidatedOutput()
    for field in ("category", "severity", "priority"):
        suggestion = _clean_suggestion(field, getattr(raw, field), min_confidence)
        if suggestion is None and getattr(raw, field) is not None:
            out.rejected_fields.append(field)
        setattr(out, field, suggestion)

    if isinstance(raw.summary, str) and raw.summary.strip():
        out.summary = " ".join(raw.summary.split())[:MAX_SUMMARY]
    elif raw.summary is not None:
        out.rejected_fields.append("summary")
    facts = raw.key_facts if isinstance(raw.key_facts, list) else []
    out.key_facts = [" ".join(f.split())[:MAX_FACT_LEN] for f in facts if isinstance(f, str) and f.strip()][:MAX_FACTS]

    _apply_business_rules(out, min_confidence)
    return out


def _apply_business_rules(out: ValidatedOutput, min_confidence: float) -> None:
    # Rule 1 — security issues are never suggested below MEDIUM severity.
    if out.category and out.category.value == "SECURITY" and out.severity and out.severity.value == "LOW":
        out.severity = _adjust(out.severity, "MEDIUM", "Security issues are at least medium severity.", min_confidence)
        out.warnings.append("Severity raised from Low to Medium: security issues are at least medium severity.")
    # Rule 2 — priority may not be more than one level below severity (a critical defect can't be low priority).
    if out.severity and out.priority and _RANK[out.severity.value] - _RANK[out.priority.value] >= 2:
        floor = next(k for k, v in _RANK.items() if v == _RANK[out.severity.value] - 1)
        old = out.priority.value
        out.priority = _adjust(
            out.priority,
            floor,
            f"Priority can't be more than one level below {out.severity.value.lower()} severity.",
            min_confidence,
        )
        out.warnings.append(f"Priority raised from {old.title()} to {floor.title()} to stay consistent with severity.")
    for name in ("category", "severity", "priority"):
        s = getattr(out, name)
        if s and s.low_confidence:
            out.warnings.append(
                f"{name.title()} suggestion has low confidence ({round(s.confidence * 100)}%). "
                "Review it before applying."
            )


def _adjust(s: Suggestion, value: str, rule: str, min_confidence: float) -> Suggestion:
    # Adjusting a suggestion lowers trust in it: confidence is capped so it isn't presented as a strong call.
    confidence = min(s.confidence, 0.6)
    return Suggestion(
        value=value,
        confidence=confidence,
        explanation=f"{s.explanation} {rule}".strip(),
        low_confidence=confidence < min_confidence,
        adjusted_by_rule=rule,
    )
