"""Orchestrates one AI analysis: provider call (with a hard timeout) → validation → local duplicate search →
developer recommendation → persistence. Failures degrade gracefully: the response always arrives, with
`available=false` and a plain-language message when the model can't help, so reporting stays fully manual."""

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import asdict
from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.providers.base import AIProvider, DisabledProvider
from app.ai.providers.heuristic import HeuristicProvider
from app.ai.providers.openai_provider import OpenAIProvider
from app.ai.recommender import recommend_developers
from app.ai.similarity import Candidate, document, find_similar
from app.ai.types import BugDraft, ProviderError, Suggestion, ValidatedOutput
from app.ai.validators import validate_output
from app.core.config import Settings, get_settings
from app.core.enums import AIKind, AIStatus
from app.core.exceptions import NotFoundError
from app.models import AIAnalysis, Bug, User
from app.schemas.ai import AnalysisOut, DeveloperOut, DuplicateOut, SuggestionOut

logger = logging.getLogger(__name__)
_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="ai")
MAX_CANDIDATES = 2000

UNAVAILABLE = {
    AIStatus.DISABLED: "AI suggestions are switched off. Fill in the form as usual.",
    AIStatus.TIMEOUT: "AI suggestions took too long and were skipped. Fill in the form as usual.",
    AIStatus.FAILED: "AI suggestions are unavailable right now. Fill in the form as usual.",
}


@lru_cache
def _build_provider(name: str, settings_id: int) -> AIProvider:  # settings_id keeps the cache per Settings object
    settings = get_settings()
    if name == "openai":
        return OpenAIProvider(settings)
    if name == "heuristic":
        return HeuristicProvider()
    return DisabledProvider()


def get_ai_provider() -> AIProvider:
    """FastAPI dependency (overridable in tests)."""
    settings = get_settings()
    return _build_provider(settings.ai_provider, id(settings))


def _suggestion_out(s: Suggestion | None) -> SuggestionOut | None:
    return SuggestionOut(**asdict(s)) if s else None


class AnalysisService:
    def __init__(self, db: Session, provider: AIProvider, settings: Settings | None = None) -> None:
        self.db = db
        self.provider = provider
        self.settings = settings or get_settings()

    # -------------------------------------------------------------- inputs

    def draft_from_bug(self, bug_id: int) -> tuple[BugDraft, Bug]:
        bug = self.db.get(Bug, bug_id)
        if bug is None:
            raise NotFoundError("Bug not found", details={"bug_id": bug_id})
        return (
            BugDraft(
                bug.title,
                bug.description,
                bug.steps_to_reproduce,
                bug.expected_result,
                bug.actual_result,
                bug.environment,
            ),
            bug,
        )

    # -------------------------------------------------------------- main entry point

    def analyze(
        self,
        actor: User,
        draft: BugDraft,
        *,
        kind: AIKind,
        use_provider: bool = True,
        duplicates: bool = True,
        developers: bool = True,
        bug: Bug | None = None,
    ) -> AnalysisOut:
        started = time.perf_counter()
        status, error, validated = AIStatus.SUCCESS, None, ValidatedOutput()

        if use_provider:
            status, error, validated = self._run_provider(draft)

        dupes = self._duplicates(draft, exclude=bug.id if bug else None) if duplicates else []
        category = bug.category.value if bug else (validated.category.value if validated.category else None)
        devs = recommend_developers(self.db, category) if developers else []
        latency = int((time.perf_counter() - started) * 1000)

        available = (not use_provider) or status in (AIStatus.SUCCESS, AIStatus.PARTIAL)
        threshold = self.settings.ai_duplicate_threshold
        result = AnalysisOut(
            analysis_id=0,
            kind=kind,
            provider=self.provider.name if use_provider else "local",
            model=self.provider.model if use_provider else "tfidf+history",
            status=status,
            available=available,
            message=None if available else UNAVAILABLE[status],
            latency_ms=latency,
            category=_suggestion_out(validated.category),
            severity=_suggestion_out(validated.severity),
            priority=_suggestion_out(validated.priority),
            summary=validated.summary,
            key_facts=validated.key_facts,
            duplicates=[DuplicateOut(**asdict(d)) for d in dupes],
            likely_duplicate=bool(dupes) and dupes[0].similarity >= threshold,
            duplicate_threshold=threshold,
            developers=[
                DeveloperOut(
                    developer_id=d.developer_id,
                    full_name=d.full_name,
                    score=d.score,
                    active_bugs=d.active_bugs,
                    reasons=d.reasons,
                )
                for d in devs
            ],
            warnings=validated.warnings,
        )
        record = AIAnalysis(
            kind=kind,
            requested_by_id=actor.id,
            bug_id=bug.id if bug else None,
            provider=result.provider,
            model=result.model,
            status=status,
            input=asdict(draft),
            result=result.model_dump(mode="json", exclude={"analysis_id"}),
            latency_ms=latency,
            error=error,
        )
        self.db.add(record)
        self.db.commit()
        logger.info(
            "ai analysis",
            extra={
                "analysis_id": record.id,
                "kind": kind.value,
                "provider": result.provider,
                "status": status.value,
                "latency_ms": latency,
                "rejected_fields": validated.rejected_fields,
                "actor_id": actor.id,
            },
        )
        return result.model_copy(update={"analysis_id": record.id})

    # -------------------------------------------------------------- pieces

    def _run_provider(self, draft: BugDraft) -> tuple[AIStatus, str | None, ValidatedOutput]:
        if not self.provider.available:
            return AIStatus.DISABLED, None, ValidatedOutput()
        future = _executor.submit(self.provider.analyze, draft)
        try:
            raw = future.result(timeout=self.settings.ai_timeout_seconds)
        except (FutureTimeout, TimeoutError):
            future.cancel()
            logger.warning("ai provider timeout", extra={"provider": self.provider.name})
            return AIStatus.TIMEOUT, "timeout", ValidatedOutput()
        except ProviderError as exc:
            logger.warning("ai provider error", extra={"provider": self.provider.name, "error": str(exc)})
            return AIStatus.FAILED, str(exc)[:200], ValidatedOutput()
        except Exception as exc:  # a provider bug must never break bug reporting
            logger.exception("ai provider crashed", extra={"provider": self.provider.name})
            return AIStatus.FAILED, exc.__class__.__name__, ValidatedOutput()

        validated = validate_output(raw, min_confidence=self.settings.ai_min_confidence)
        if validated.rejected_fields:
            validated.warnings.append(
                "Some AI output was invalid and has been left out: " + ", ".join(validated.rejected_fields) + "."
            )
        status = AIStatus.PARTIAL if validated.rejected_fields else AIStatus.SUCCESS
        if not any((validated.category, validated.severity, validated.priority, validated.summary)):
            return AIStatus.FAILED, "no valid fields", validated
        return status, None, validated

    def _duplicates(self, draft: BugDraft, *, exclude: int | None):
        rows = self.db.execute(
            select(Bug.id, Bug.key, Bug.title, Bug.status, Bug.description, Bug.steps_to_reproduce, Bug.actual_result)
            .where(Bug.id != exclude if exclude else True)
            .order_by(Bug.id.desc())
            .limit(MAX_CANDIDATES)
        ).all()
        candidates = [
            Candidate(
                r.id,
                r.key,
                r.title,
                r.status.value,
                document(r.title, f"{r.description}\n{r.steps_to_reproduce}\n{r.actual_result}"),
            )
            for r in rows
        ]
        return find_similar(draft, candidates)
