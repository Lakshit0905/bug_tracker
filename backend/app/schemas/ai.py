from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.core.enums import AIField, AIKind, AIStatus

DraftText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=10_000)]


class DraftIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=10_000)]
    steps_to_reproduce: DraftText = ""
    expected_result: DraftText = ""
    actual_result: DraftText = ""
    environment: Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)] = ""


class TargetIn(BaseModel):
    """Either a draft that hasn't been saved yet, or an existing bug."""

    model_config = ConfigDict(extra="forbid")
    draft: DraftIn | None = None
    bug_id: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _exactly_one(self) -> "TargetIn":
        if (self.draft is None) == (self.bug_id is None):
            raise ValueError("Provide exactly one of 'draft' or 'bug_id'")
        return self


class SuggestionOut(BaseModel):
    value: str
    confidence: float = Field(ge=0, le=1)
    explanation: str
    low_confidence: bool
    adjusted_by_rule: str | None = None


class DuplicateOut(BaseModel):
    bug_id: int
    key: str
    title: str
    status: str
    similarity: float = Field(ge=0, le=1)


class DeveloperOut(BaseModel):
    developer_id: int
    full_name: str
    score: float = Field(ge=0, le=1)
    active_bugs: int
    reasons: list[str]


class AnalysisOut(BaseModel):
    analysis_id: int
    kind: AIKind
    provider: str
    model: str | None
    status: AIStatus
    available: bool = Field(description="False when no AI suggestions could be produced; the form stays fully manual")
    message: str | None = Field(default=None, description="User-facing explanation when suggestions are unavailable")
    latency_ms: int
    category: SuggestionOut | None = None
    severity: SuggestionOut | None = None
    priority: SuggestionOut | None = None
    summary: str | None = None
    key_facts: list[str] = []
    duplicates: list[DuplicateOut] = []
    likely_duplicate: bool = False
    duplicate_threshold: float
    developers: list[DeveloperOut] = []
    warnings: list[str] = []


class AIStatusOut(BaseModel):
    provider: str
    model: str | None
    available: bool
    timeout_seconds: float
    duplicate_threshold: float
    min_confidence: float


class DuplicateDecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field: Literal[AIField.DUPLICATE] = AIField.DUPLICATE
    action: Literal["OPENED_EXISTING"]
    duplicate_bug_id: int = Field(ge=1)


class DecisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    field: AIField
    suggested_value: str
    final_value: str
    accepted: bool
    confidence: float | None
    created_at: datetime


class AnalysisListItem(BaseModel):
    id: int
    kind: AIKind
    provider: str
    model: str | None
    status: AIStatus
    latency_ms: int
    created_at: datetime
    requested_by: str
    bug_id: int | None
    bug_key: str | None
    decisions: list[DecisionOut]


class FieldStats(BaseModel):
    field: AIField
    decisions: int
    accepted: int
    acceptance_rate: float | None
    avg_confidence_accepted: float | None
    avg_confidence_overridden: float | None


class AIStatsOut(BaseModel):
    analyses: int
    by_status: dict[str, int]
    avg_latency_ms: float | None
    fields: list[FieldStats]
