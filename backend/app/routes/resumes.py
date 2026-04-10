import os
import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth import current_user
from app.config import settings
from app.db import get_db
from app.models import Resume, ResumeExtraction, ResumeScore, SocialProfile, User
from app.mq import Q_INGEST, publish

router = APIRouter()


class UploadResponse(BaseModel):
    upload_batch: str
    resume_ids: List[str]


class ResumeListItem(BaseModel):
    id: str
    filename: Optional[str]
    status: str
    upload_batch: Optional[str]


class ResumeDetail(BaseModel):
    id: str
    filename: Optional[str]
    status: str
    upload_batch: Optional[str]
    parsed_urls: List[str] = []
    extraction: Optional[dict] = None
    profiles: List[dict] = []
    score: Optional[dict] = None


@router.post("", response_model=UploadResponse)
def upload_resumes(
    files: List[UploadFile] = File(...),
    flow: str = Query("developer"),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if not files:
        raise HTTPException(400, "no files")

    os.makedirs(settings.upload_dir, exist_ok=True)
    batch_id = str(uuid.uuid4())
    resume_ids: List[str] = []

    for upload in files:
        resume_id = str(uuid.uuid4())
        dest = os.path.join(settings.upload_dir, f"{resume_id}_{upload.filename}")
        with open(dest, "wb") as f:
            f.write(upload.file.read())

        resume = Resume(
            id=resume_id,
            uploader_id=user.id,
            upload_batch=batch_id,
            flow_id=flow,
            filename=upload.filename,
            status="queued",
        )
        db.add(resume)
        db.commit()  # commit BEFORE publish so the worker can see the row

        publish(Q_INGEST, {"resume_id": resume_id, "path": dest})
        resume_ids.append(resume_id)

    return UploadResponse(upload_batch=batch_id, resume_ids=resume_ids)


@router.get("", response_model=List[ResumeListItem])
def list_resumes(
    batch: Optional[str] = None,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Resume).filter(Resume.uploader_id == user.id)
    if batch:
        q = q.filter(Resume.upload_batch == batch)
    q = q.order_by(Resume.uploaded_at.desc())
    return [
        ResumeListItem(
            id=str(r.id),
            filename=r.filename,
            status=r.status,
            upload_batch=str(r.upload_batch) if r.upload_batch else None,
        )
        for r in q.all()
    ]


@router.get("/{resume_id}", response_model=ResumeDetail)
def get_resume(
    resume_id: str,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    r = db.query(Resume).filter(Resume.id == resume_id).first()
    if not r:
        raise HTTPException(404, "not found")
    extraction = db.query(ResumeExtraction).filter(ResumeExtraction.resume_id == resume_id).first()
    profiles = db.query(SocialProfile).filter(SocialProfile.resume_id == resume_id).all()
    score = db.query(ResumeScore).filter(ResumeScore.resume_id == resume_id).first()

    return ResumeDetail(
        id=str(r.id),
        filename=r.filename,
        status=r.status,
        upload_batch=str(r.upload_batch) if r.upload_batch else None,
        parsed_urls=list(r.parsed_urls or []),
        extraction=(
            {
                "skills": list(extraction.skills or []),
                "experience": extraction.experience or [],
                "projects": extraction.projects or [],
                "validated_urls": extraction.validated_urls or [],
            }
            if extraction
            else None
        ),
        profiles=[
            {
                "source": p.source,
                "status": p.status,
                "raw_payload": p.raw_payload or {},
                "error_reason": p.error_reason,
            }
            for p in profiles
        ],
        score=(
            {
                "presence_score": float(score.presence_score) if score.presence_score is not None else None,
                "developer_score": float(score.developer_score) if score.developer_score is not None else None,
                "skill_score": float(score.skill_score) if score.skill_score is not None else None,
                "total": float(score.total) if score.total is not None else None,
                "breakdown": score.breakdown or [],
                "percentile": float(score.percentile) if score.percentile is not None else None,
                "gold_badge": bool(score.gold_badge),
                "red_flag": bool(score.red_flag),
                "hard_red_flag": bool(score.hard_red_flag),
            }
            if score
            else None
        ),
    )
