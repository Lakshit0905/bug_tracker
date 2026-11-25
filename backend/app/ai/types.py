"""Plain data types shared by the AI layer. Providers return *raw* output; validators turn it into Suggestions."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class BugDraft:
    title: str
    description: str
    steps_to_reproduce: str = ""
    expected_result: str = ""
    actual_result: str = ""
    environment: str = ""

    @property
    def full_text(self) -> str:
        return "\n".join(
            p
            for p in (self.title, self.description, self.steps_to_reproduce, self.actual_result, self.environment)
            if p
        )


@dataclass
class RawProviderOutput:
    """Whatever the provider produced, before validation. Values may be missing, wrong case or invalid."""

    category: dict[str, Any] | None = None  # {"value", "confidence", "explanation"}
    severity: dict[str, Any] | None = None
    priority: dict[str, Any] | None = None
    summary: str | None = None
    key_facts: list[Any] = field(default_factory=list)


@dataclass(frozen=True)
class Suggestion:
    value: str
    confidence: float
    explanation: str
    low_confidence: bool = False
    adjusted_by_rule: str | None = None


@dataclass
class ValidatedOutput:
    category: Suggestion | None = None
    severity: Suggestion | None = None
    priority: Suggestion | None = None
    summary: str | None = None
    key_facts: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    rejected_fields: list[str] = field(default_factory=list)


class ProviderError(Exception):
    """Raised by a provider when it cannot produce an answer (HTTP error, bad JSON, missing key…)."""
