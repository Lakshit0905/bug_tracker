"""Capturing what people did with AI suggestions.

Decisions are recorded at the moment the user acts, inside the same transaction as the action itself:
  * creating a bug from an analysed draft  → CATEGORY, SEVERITY (+ PRIORITY if the reporter may set it) and,
    if a likely duplicate was flagged, DUPLICATE = CREATED_NEW;
  * a PM setting priority later            → PRIORITY (first time only);
  * a PM assigning the bug                 → ASSIGNEE (first time only);
  * the reporter choosing "open existing"  → DUPLICATE = OPENED_EXISTING (explicit endpoint).
An analysis can be attached to one bug only; re-using it is rejected.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import AIField, AIKind
from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError
from app.models import AIAnalysis, AIDecision, Bug, User
from app.services.permissions import Capability, has_capability

ATTACHABLE = (AIKind.ANALYZE, AIKind.CATEGORIZE, AIKind.RECOMMEND)


def _suggestion(analysis: AIAnalysis, name: str) -> dict | None:
    return (analysis.result or {}).get(name)


def _add(
    db: Session,
    analysis: AIAnalysis,
    bug_id: int | None,
    field: AIField,
    suggested: str,
    final: str,
    confidence: float | None,
    actor: User,
) -> AIDecision:
    d = AIDecision(
        analysis_id=analysis.id,
        bug_id=bug_id,
        field=field,
        suggested_value=suggested[:64],
        final_value=final[:64],
        accepted=suggested == final,
        confidence=confidence,
        decided_by_id=actor.id,
    )
    db.add(d)
    return d


def load_owned(db: Session, analysis_id: int, actor: User) -> AIAnalysis:
    analysis = db.get(AIAnalysis, analysis_id)
    if analysis is None:
        raise NotFoundError("AI analysis not found", details={"analysis_id": analysis_id})
    if analysis.requested_by_id != actor.id:
        raise PermissionDeniedError("This analysis belongs to another user", code="NOT_ANALYSIS_OWNER")
    return analysis


def prepare_creation(db: Session, actor: User, analysis_id: int) -> AIAnalysis:
    """Validate the link *before* the bug is written, so a rejected link can never leave a bug behind."""
    analysis = load_owned(db, analysis_id, actor)
    if analysis.kind not in ATTACHABLE:
        raise ConflictError("This analysis can't be attached to a bug", code="ANALYSIS_NOT_ATTACHABLE")
    if analysis.bug_id is not None:
        raise ConflictError("This analysis is already attached to a bug", code="ANALYSIS_ALREADY_USED")
    return analysis


def record_creation(db: Session, actor: User, analysis: AIAnalysis, bug: Bug) -> None:
    analysis.bug_id = bug.id
    finals = {"category": bug.category.value, "severity": bug.severity.value, "priority": bug.priority.value}
    fields = [("category", AIField.CATEGORY), ("severity", AIField.SEVERITY)]
    if has_capability(actor.role_name, Capability.BUG_SET_PRIORITY):
        fields.append(
            ("priority", AIField.PRIORITY)
        )  # testers can't choose priority, so their default isn't a decision
    for name, field in fields:
        s = _suggestion(analysis, name)
        if s:
            _add(db, analysis, bug.id, field, s["value"], finals[name], s.get("confidence"), actor)
    result = analysis.result or {}
    if result.get("likely_duplicate") and result.get("duplicates"):
        top = result["duplicates"][0]
        _add(db, analysis, bug.id, AIField.DUPLICATE, top["key"], "CREATED_NEW", top.get("similarity"), actor)


def record_duplicate_followed(db: Session, actor: User, analysis_id: int, duplicate_bug_id: int) -> AIDecision:
    analysis = load_owned(db, analysis_id, actor)
    result = analysis.result or {}
    if analysis.bug_id is not None or not result.get("likely_duplicate"):
        raise ConflictError("No pending duplicate warning for this analysis", code="NO_DUPLICATE_DECISION_PENDING")
    if any(d.field == AIField.DUPLICATE for d in analysis.decisions):
        raise ConflictError("Duplicate decision already recorded", code="DECISION_ALREADY_RECORDED")
    top = result["duplicates"][0]
    target = db.get(Bug, duplicate_bug_id)
    if target is None:
        raise NotFoundError("Bug not found", details={"bug_id": duplicate_bug_id})
    d = _add(
        db,
        analysis,
        None,
        AIField.DUPLICATE,
        top["key"],
        "OPENED_EXISTING" if target.key == top["key"] else f"OPENED:{target.key}",
        top.get("similarity"),
        actor,
    )
    d.accepted = target.key == top["key"]
    db.commit()
    return d


def record_followup(db: Session, actor: User, bug: Bug, field: AIField, final_value: str) -> None:
    """PRIORITY or ASSIGNEE chosen after creation.

    Recorded once, against the bug's most recent analysis that carried a suggestion for that field.
    """
    analyses = (
        db.execute(select(AIAnalysis).where(AIAnalysis.bug_id == bug.id).order_by(AIAnalysis.id.desc()))
        .unique()
        .scalars()
        .all()
    )
    for analysis in analyses:
        if any(d.field == field for d in analysis.decisions):
            return
        if field == AIField.PRIORITY and (s := _suggestion(analysis, "priority")):
            _add(db, analysis, bug.id, field, s["value"], final_value, s.get("confidence"), actor)
            return
        if field == AIField.ASSIGNEE and (devs := (analysis.result or {}).get("developers")):
            _add(db, analysis, bug.id, field, str(devs[0]["developer_id"]), final_value, devs[0].get("score"), actor)
            return
