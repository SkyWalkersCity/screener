from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth import current_user
from app.db import get_db
from app.models import Resume, ResumeScore, User

router = APIRouter()


class BatchSummary(BaseModel):
    upload_batch: str
    counts: dict
    top: List[dict]
    bottom: List[dict]


@router.get("/{batch_id}/summary", response_model=BatchSummary)
def batch_summary(
    batch_id: str,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    resumes = (
        db.query(Resume)
        .filter(Resume.upload_batch == batch_id, Resume.uploader_id == user.id)
        .all()
    )
    if not resumes:
        raise HTTPException(404, "batch not found")

    counts: dict = {}
    for r in resumes:
        counts[r.status] = counts.get(r.status, 0) + 1

    resume_ids = [r.id for r in resumes]
    scores = db.query(ResumeScore).filter(ResumeScore.resume_id.in_(resume_ids)).all()
    by_id = {str(s.resume_id): s for s in scores}

    def to_row(r: Resume) -> dict:
        s = by_id.get(str(r.id))
        return {
            "resume_id": str(r.id),
            "filename": r.filename,
            "total": float(s.total) if s and s.total is not None else None,
            "gold_badge": bool(s.gold_badge) if s else False,
            "red_flag": bool(s.red_flag) if s else False,
            "hard_red_flag": bool(s.hard_red_flag) if s else False,
        }

    ranked = sorted(
        [to_row(r) for r in resumes if str(r.id) in by_id],
        key=lambda x: x["total"] if x["total"] is not None else -1,
        reverse=True,
    )
    top = [row for row in ranked if row["gold_badge"]]
    bottom = [row for row in ranked if row["red_flag"] or row["hard_red_flag"]]

    return BatchSummary(
        upload_batch=batch_id,
        counts=counts,
        top=top,
        bottom=bottom,
    )
