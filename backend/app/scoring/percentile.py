"""Per-batch percentile computation + gold/red flag assignment. See plan.md §7.7."""

from typing import List

from sqlalchemy.orm import Session

from app.models import Resume, ResumeScore


def recompute_batch(db: Session, upload_batch: str) -> None:
    """Recalculate percentile ranks for every scored resume in a batch."""
    resume_ids = [
        str(r.id) for r in
        db.query(Resume.id)
        .filter(Resume.upload_batch == upload_batch)
        .all()
    ]
    if not resume_ids:
        return

    scores: List[ResumeScore] = (
        db.query(ResumeScore)
        .filter(ResumeScore.resume_id.in_(resume_ids))
        .all()
    )
    if not scores:
        return

    # Sort ascending by total.
    ranked = sorted(scores, key=lambda s: float(s.total or 0))
    n = len(ranked)

    for idx, s in enumerate(ranked):
        pct = round((idx + 1) / n, 4) if n > 1 else 1.0
        s.percentile = pct
        # hard_red_flag (set by scoring engine) overrides gold and forces red
        if s.hard_red_flag:
            s.gold_badge = False
            s.red_flag = True
        else:
            s.gold_badge = pct >= 0.90
            s.red_flag = pct <= 0.10
