from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai import decisions
from app.ai.providers.base import AIProvider
from app.ai.service import AnalysisService, get_ai_provider
from app.ai.types import BugDraft
from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.enums import AIField, AIKind, AIStatus
from app.core.exceptions import PermissionDeniedError
from app.db.session import get_db
from app.models import AIAnalysis, AIDecision, Bug, User
from app.schemas.ai import (
    AIStatsOut,
    AIStatusOut,
    AnalysisListItem,
    AnalysisOut,
    DecisionOut,
    DraftIn,
    DuplicateDecisionIn,
    FieldStats,
    TargetIn,
)
from app.schemas.common import Page
from app.services.permissions import Capability, has_capability

router = APIRouter(prefix="/ai", tags=["ai"])

DB = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Provider = Annotated[AIProvider, Depends(get_ai_provider)]


def _require_any(user: User, *caps: Capability) -> None:
    if not any(has_capability(user.role_name, c) for c in caps):
        raise PermissionDeniedError(
            "You do not have permission to use this AI feature", details={"required_any": [c.value for c in caps]}
        )


def _draft(d: DraftIn) -> BugDraft:
    return BugDraft(d.title, d.description, d.steps_to_reproduce, d.expected_result, d.actual_result, d.environment)


def _target(svc: AnalysisService, t: TargetIn) -> tuple[BugDraft, Bug | None]:
    if t.draft is not None:
        return _draft(t.draft), None
    return svc.draft_from_bug(t.bug_id)  # type: ignore[arg-type]


@router.get("/status", response_model=AIStatusOut, summary="Which AI provider is active (never exposes keys)")
def ai_status(_: CurrentUser, provider: Provider) -> AIStatusOut:
    s = get_settings()
    return AIStatusOut(
        provider=provider.name,
        model=provider.model,
        available=provider.available,
        timeout_seconds=s.ai_timeout_seconds,
        duplicate_threshold=s.ai_duplicate_threshold,
        min_confidence=s.ai_min_confidence,
    )


@router.post(
    "/analyze",
    response_model=AnalysisOut,
    summary="All suggestions for a bug draft (Tester, Project manager)",
    responses={403: {}, 422: {}},
)
def analyze(payload: DraftIn, user: CurrentUser, db: DB, provider: Provider) -> AnalysisOut:
    _require_any(user, Capability.BUG_CREATE)
    return AnalysisService(db, provider).analyze(user, _draft(payload), kind=AIKind.ANALYZE)


@router.post("/categorize", response_model=AnalysisOut, summary="Category suggestion for a draft", responses={403: {}})
def categorize(payload: DraftIn, user: CurrentUser, db: DB, provider: Provider) -> AnalysisOut:
    _require_any(user, Capability.BUG_CREATE)
    return AnalysisService(db, provider).analyze(
        user, _draft(payload), kind=AIKind.CATEGORIZE, duplicates=False, developers=False
    )


@router.post(
    "/recommendations",
    response_model=AnalysisOut,
    summary="Severity, priority and developer recommendations for a draft or an existing bug",
    responses={403: {}, 404: {}},
)
def recommendations(payload: TargetIn, user: CurrentUser, db: DB, provider: Provider) -> AnalysisOut:
    _require_any(user, Capability.BUG_CREATE, Capability.BUG_ASSIGN)
    svc = AnalysisService(db, provider)
    draft, bug = _target(svc, payload)
    return svc.analyze(user, draft, kind=AIKind.RECOMMEND, duplicates=False, bug=bug)


@router.post(
    "/duplicates",
    response_model=AnalysisOut,
    summary="Similar existing bugs with similarity scores",
    responses={404: {}},
)
def duplicates(payload: TargetIn, user: CurrentUser, db: DB, provider: Provider) -> AnalysisOut:
    _require_any(user, Capability.BUG_VIEW)
    svc = AnalysisService(db, provider)
    draft, bug = _target(svc, payload)
    return svc.analyze(user, draft, kind=AIKind.DUPLICATES, use_provider=False, developers=False, bug=bug)


@router.post(
    "/summarize", response_model=AnalysisOut, summary="Short summary and key technical facts", responses={404: {}}
)
def summarize(payload: TargetIn, user: CurrentUser, db: DB, provider: Provider) -> AnalysisOut:
    _require_any(user, Capability.BUG_VIEW)
    svc = AnalysisService(db, provider)
    draft, bug = _target(svc, payload)
    out = svc.analyze(user, draft, kind=AIKind.SUMMARIZE, duplicates=False, developers=False, bug=bug)
    # A summary request only returns the summary; classification fields are left out to avoid mixed signals.
    return out.model_copy(update={"category": None, "severity": None, "priority": None, "warnings": []})


@router.post(
    "/analyses/{analysis_id}/decisions",
    response_model=DecisionOut,
    status_code=201,
    summary="Record that the reporter opened the suggested duplicate instead of creating a bug",
    responses={403: {}, 404: {}, 409: {}},
)
def duplicate_decision(analysis_id: int, payload: DuplicateDecisionIn, user: CurrentUser, db: DB) -> AIDecision:
    return decisions.record_duplicate_followed(db, user, analysis_id, payload.duplicate_bug_id)


def _can_see_all(user: User) -> bool:
    return has_capability(user.role_name, Capability.REPORTS_VIEW)


@router.get(
    "/analyses",
    response_model=Page[AnalysisListItem],
    summary="AI analysis log (own analyses; PMs and admins see everyone's)",
    responses={403: {}},
)
def list_analyses(
    user: CurrentUser,
    db: DB,
    bug_id: int | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Page[AnalysisListItem]:
    _require_any(user, Capability.BUG_CREATE, Capability.REPORTS_VIEW)
    stmt = select(AIAnalysis)
    if not _can_see_all(user):
        stmt = stmt.where(AIAnalysis.requested_by_id == user.id)
    if bug_id:
        stmt = stmt.where(AIAnalysis.bug_id == bug_id)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = (
        db.execute(stmt.order_by(AIAnalysis.id.desc()).offset((page - 1) * page_size).limit(page_size))
        .unique()
        .scalars()
        .all()
    )
    keys = dict(db.execute(select(Bug.id, Bug.key).where(Bug.id.in_([r.bug_id for r in rows if r.bug_id]))).all())
    items = [
        AnalysisListItem(
            id=r.id,
            kind=r.kind,
            provider=r.provider,
            model=r.model,
            status=r.status,
            latency_ms=r.latency_ms,
            created_at=r.created_at,
            requested_by=r.requested_by.full_name,
            bug_id=r.bug_id,
            bug_key=keys.get(r.bug_id),
            decisions=[DecisionOut.model_validate(d) for d in r.decisions],
        )
        for r in rows
    ]
    return Page[AnalysisListItem](items=items, total=total, page=page, page_size=page_size)


@router.get(
    "/stats",
    response_model=AIStatsOut,
    summary="Acceptance and override rates per suggestion type",
    responses={403: {}},
)
def stats(user: CurrentUser, db: DB) -> AIStatsOut:
    _require_any(user, Capability.BUG_CREATE, Capability.REPORTS_VIEW)
    analyses = select(AIAnalysis)
    decisions_q = select(AIDecision)
    if not _can_see_all(user):
        analyses = analyses.where(AIAnalysis.requested_by_id == user.id)
        decisions_q = decisions_q.where(AIDecision.decided_by_id == user.id)
    a = analyses.subquery()
    total, avg_latency = db.execute(select(func.count(), func.avg(a.c.latency_ms)).select_from(a)).one()
    by_status = {s.value: 0 for s in AIStatus} | {
        k.value: v for k, v in db.execute(select(a.c.status, func.count()).group_by(a.c.status)).all()
    }
    d = decisions_q.subquery()
    rows = {
        r.field: r
        for r in db.execute(
            select(
                d.c.field,
                func.count().label("n"),
                func.count().filter(d.c.accepted.is_(True)).label("acc"),
                func.avg(d.c.confidence).filter(d.c.accepted.is_(True)).label("c_acc"),
                func.avg(d.c.confidence).filter(d.c.accepted.is_(False)).label("c_over"),
            ).group_by(d.c.field)
        ).all()
    }
    fields = []
    for f in AIField:
        r = rows.get(f)
        n = r.n if r else 0
        fields.append(
            FieldStats(
                field=f,
                decisions=n,
                accepted=r.acc if r else 0,
                acceptance_rate=round(r.acc / n, 4) if r and n else None,
                avg_confidence_accepted=round(float(r.c_acc), 3) if r and r.c_acc is not None else None,
                avg_confidence_overridden=round(float(r.c_over), 3) if r and r.c_over is not None else None,
            )
        )
    return AIStatsOut(
        analyses=total,
        by_status=by_status,
        avg_latency_ms=round(float(avg_latency), 1) if avg_latency is not None else None,
        fields=fields,
    )
