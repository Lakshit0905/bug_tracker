"""Duplicate detection by TF-IDF cosine similarity (local, deterministic, no external calls).

Word unigrams + bigrams catch shared phrasing; character n-grams (3-5, word-bounded) catch inflections and typos
("logout"/"log out", "time-out"/"timeout"). Titles are repeated so they weigh more than long descriptions.

No IDF weighting: IDF is fitted on whatever bugs exist, so the *same pair* of reports scored 0.41-0.55 depending only
on how many other bugs were in the database, and no fixed threshold could be right. Term-frequency vectors give a
score that depends on the two reports alone. Character n-grams without IDF over-match on common fragments, so the
blend leans on words (0.6 word / 0.4 char). The threshold is configurable and evaluated on labelled data in Phase 10.
"""

from dataclasses import dataclass

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.ai.types import BugDraft

WORD_WEIGHT = 0.6


@dataclass(frozen=True)
class Candidate:
    bug_id: int
    key: str
    title: str
    status: str
    text: str


@dataclass(frozen=True)
class Match:
    bug_id: int
    key: str
    title: str
    status: str
    similarity: float


def document(title: str, body: str) -> str:
    return f"{title}\n{title}\n{body}"


def find_similar(draft: BugDraft, candidates: list[Candidate], *, limit: int = 5, floor: float = 0.25) -> list[Match]:
    if not candidates:
        return []
    query = document(draft.title, f"{draft.description}\n{draft.steps_to_reproduce}\n{draft.actual_result}")
    corpus = [c.text for c in candidates] + [query]
    word = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english", use_idf=False)
    char = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, use_idf=False)
    try:
        w = word.fit_transform(corpus)
        w_sim = cosine_similarity(w[-1], w[:-1]).ravel()
    except ValueError:  # vocabulary empty (only stop words)
        w_sim = None
    c = char.fit_transform(corpus)
    c_sim = cosine_similarity(c[-1], c[:-1]).ravel()
    sims = c_sim if w_sim is None else WORD_WEIGHT * w_sim + (1 - WORD_WEIGHT) * c_sim

    ranked = sorted(zip(candidates, sims, strict=True), key=lambda p: (-p[1], p[0].bug_id))
    return [
        Match(bug_id=cand.bug_id, key=cand.key, title=cand.title, status=cand.status, similarity=round(float(s), 3))
        for cand, s in ranked[:limit]
        if s >= floor
    ]
