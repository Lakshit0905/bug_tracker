from typing import Protocol

from app.ai.types import BugDraft, RawProviderOutput


class AIProvider(Protocol):
    """A source of classification + summary suggestions. Implementations must be side-effect free."""

    name: str
    model: str | None

    @property
    def available(self) -> bool:
        """False when the provider is switched off or not configured (e.g. no API key)."""
        ...

    def analyze(self, draft: BugDraft) -> RawProviderOutput:
        """Return raw suggestions. May raise ProviderError; the caller enforces the timeout."""
        ...


class DisabledProvider:
    name = "disabled"
    model = None
    available = False

    def analyze(self, draft: BugDraft) -> RawProviderOutput:  # pragma: no cover - never called when unavailable
        return RawProviderOutput()
