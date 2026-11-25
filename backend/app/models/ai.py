"""AI analysis log and human decisions (v2.0). Every suggestion and what the user did with it is persisted."""

from typing import Any

from sqlalchemy import Boolean, CheckConstraint, Float, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import AIField, AIKind, AIStatus
from app.db.base import Base, CreatedAtMixin, str_enum
from app.models.user import User


class AIAnalysis(CreatedAtMixin, Base):
    __tablename__ = "ai_analyses"
    __table_args__ = (
        CheckConstraint("latency_ms >= 0", name="latency_non_negative"),
        Index("ix_ai_analyses_requested_by_id_created_at", "requested_by_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[AIKind] = mapped_column(str_enum(AIKind, "ai_kind"), nullable=False)
    requested_by_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    # Set when the analysed draft becomes a bug (or when an existing bug was analysed).
    bug_id: Mapped[int | None] = mapped_column(ForeignKey("bugs.id", ondelete="SET NULL"), index=True)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[AIStatus] = mapped_column(str_enum(AIStatus, "ai_status"), nullable=False, index=True)
    input: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error: Mapped[str | None] = mapped_column(String(200))

    requested_by: Mapped[User] = relationship(lazy="joined")
    decisions: Mapped[list["AIDecision"]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan", lazy="selectin"
    )


class AIDecision(CreatedAtMixin, Base):
    __tablename__ = "ai_decisions"
    __table_args__ = (
        UniqueConstraint("analysis_id", "field", name="uq_ai_decisions_analysis_id_field"),
        CheckConstraint("confidence IS NULL OR (confidence >= 0 AND confidence <= 1)", name="confidence_range"),
        Index("ix_ai_decisions_field_accepted", "field", "accepted"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("ai_analyses.id", ondelete="CASCADE"), nullable=False)
    bug_id: Mapped[int | None] = mapped_column(ForeignKey("bugs.id", ondelete="SET NULL"), index=True)
    field: Mapped[AIField] = mapped_column(str_enum(AIField, "ai_field"), nullable=False)
    suggested_value: Mapped[str] = mapped_column(String(64), nullable=False)
    final_value: Mapped[str] = mapped_column(String(64), nullable=False)
    accepted: Mapped[bool] = mapped_column(Boolean, nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float)
    decided_by_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)

    analysis: Mapped[AIAnalysis] = relationship(back_populates="decisions")
