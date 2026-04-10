"""Shared worker helpers."""

from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from app.models import JobState


def mark_job(db: Session, resume_id: str, stage: str, status: str, error: Optional[str] = None) -> None:
    row = (
        db.query(JobState)
        .filter(JobState.resume_id == resume_id, JobState.stage == stage)
        .first()
    )
    if not row:
        row = JobState(resume_id=resume_id, stage=stage, status=status, attempts=1, last_error=error)
        db.add(row)
    else:
        row.status = status
        row.attempts = (row.attempts or 0) + 1
        row.last_error = error
        row.updated_at = datetime.utcnow()
