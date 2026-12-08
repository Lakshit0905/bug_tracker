"""Deterministic text helpers: key-fact extraction and extractive summaries."""

import re

_SENTENCE = re.compile(r"(?<=[.!?])\s+")
_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("error", re.compile(r"\b[A-Z][A-Za-z]*(?:Error|Exception)\b(?::\s*[^\n.;]{1,60})?")),
    ("http", re.compile(r"\b(?:HTTP\s*|status\s*(?:code\s*)?|returns?\s+(?:an?\s+)?)([45]\d\d)\b", re.I)),
    ("http", re.compile(r"\b([45]\d\d)\s+(?:on|error|response|from|for|when)\b", re.I)),  # "401 on POST …"
    ("endpoint", re.compile(r"(?:GET|POST|PUT|PATCH|DELETE)?\s?/(?:api|v\d)[\w/{}.\-]*")),
    ("version", re.compile(r"\b(?:v|version\s)?\d+\.\d+(?:\.\d+)?\b", re.I)),
    (
        "platform",
        re.compile(
            r"\b(?:Chrome|Firefox|Safari|Edge|iOS|Android|Windows|macOS|Ubuntu|PostgreSQL|Python|Node)(?:\s?\d+(?:\.\d+)?)?\b"
        ),
    ),
    ("environment", re.compile(r"\b(?:production|staging|prod|dev(?:elopment)? environment)\b", re.I)),
]
MAX_FACTS = 8


def key_facts(text: str) -> list[str]:
    """Error names, HTTP codes, endpoints, versions, platforms and environments mentioned in the text."""
    facts: list[str] = []
    seen: set[str] = set()
    for label, pattern in _PATTERNS:
        for m in pattern.finditer(text):
            # Trailing sentence punctuation is not part of an endpoint or version ("… /api/v1/exports.").
            value = (m.group(1) if label == "http" else m.group(0)).strip().rstrip(".,;:")
            if label == "http":
                value = f"HTTP {value}"
            key = value.lower()
            if key not in seen and len(value) > 1:
                seen.add(key)
                facts.append(value[:120])
            if len(facts) >= MAX_FACTS:
                return facts
    return facts


def extractive_summary(description: str, *, max_chars: int = 240) -> str:
    """First one or two sentences, trimmed on a word boundary."""
    text = " ".join(description.split())
    sentences = _SENTENCE.split(text)
    summary = sentences[0]
    if len(summary) < 80 and len(sentences) > 1:
        summary = f"{summary} {sentences[1]}"
    if len(summary) > max_chars:
        summary = summary[:max_chars].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return summary
