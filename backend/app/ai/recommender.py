"""Developer recommendation from the team's own history — no LLM, no invented names.

score = 0.6 * experience + 0.4 * availability, where
  experience   = bugs in this category the developer has resolved (from the audit log) or been assigned,
                 normalised against the most experienced developer;
  availability = 1 - active bugs / (most loaded developer's active bugs + 1).
Only active developers are considered, so a recommendation always passes the assignment rules.
"""

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.enums import BugStatus, HistoryAction, RoleName
from app.models import Bug, BugHistory, Role, User

ACTIVE = (BugStatus.OPEN, BugStatus.IN_PROGRESS, BugStatus.REOPENED)


@dataclass(frozen=True)
class DeveloperScore:
    developer_id: int
    full_name: str
    score: float
    experience: int
    active_bugs: int
    reasons: list[str]


def recommend_developers(db: Session, category: str | None, *, limit: int = 3) -> list[DeveloperScore]:
    devs = db.execute(
        select(User.id, User.full_name).join(User.role).where(Role.name == RoleName.DEVELOPER, User.is_active.is_(True))
    ).all()
    if not devs:
        return []
    ids = [d.id for d in devs]

    active = dict(
        db.execute(
            select(Bug.assignee_id, func.count())
            .where(Bug.assignee_id.in_(ids), Bug.status.in_(ACTIVE))
            .group_by(Bug.assignee_id)
        ).all()
    )
    experience: dict[int, int] = {}
    if category:
        resolved = db.execute(
            select(BugHistory.actor_id, func.count(func.distinct(BugHistory.bug_id)))
            .join(Bug, Bug.id == BugHistory.bug_id)
            .where(
                BugHistory.action == HistoryAction.STATUS_CHANGED,
                BugHistory.new_value == BugStatus.RESOLVED.value,
                Bug.category == category,
                BugHistory.actor_id.in_(ids),
            )
            .group_by(BugHistory.actor_id)
        ).all()
        assigned = db.execute(
            select(Bug.assignee_id, func.count())
            .where(Bug.category == category, Bug.assignee_id.in_(ids))
            .group_by(Bug.assignee_id)
        ).all()
        for uid, n in resolved:
            experience[uid] = experience.get(uid, 0) + 2 * n  # a resolved bug is stronger evidence than an assignment
        for uid, n in assigned:
            experience[uid] = experience.get(uid, 0) + n

    max_exp = max(experience.values(), default=0)
    max_active = max(active.values(), default=0)
    scores = []
    for d in devs:
        exp, act = experience.get(d.id, 0), active.get(d.id, 0)
        exp_norm = exp / max_exp if max_exp else 0.0
        availability = 1 - act / (max_active + 1)
        score = round(0.6 * exp_norm + 0.4 * availability, 3)
        reasons = []
        if category:
            reasons.append(
                f"{exp} point{'s' if exp != 1 else ''} of {category.lower()} experience"
                if exp
                else f"no {category.lower()} history yet"
            )
        reasons.append(f"{act} active bug{'s' if act != 1 else ''}")
        scores.append(DeveloperScore(d.id, d.full_name, score, exp, act, reasons))
    return sorted(scores, key=lambda s: (-s.score, s.active_bugs, s.full_name))[:limit]
