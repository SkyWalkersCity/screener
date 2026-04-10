"""Score worker: runs the scoring engine, writes resume_scores, recomputes batch percentile."""

from app.db import db_session
from app.flows.registry import get_flow
from app.models import Resume, ResumeExtraction, ResumeScore, SocialProfile
from app.mq import Q_SCORE, consume
from app.scoring.engine import score as run_score
from app.scoring.percentile import recompute_batch
from app.workers.base import mark_job


def handle(payload: dict) -> None:
    resume_id = payload["resume_id"]
    with db_session() as db:
        r = db.query(Resume).filter(Resume.id == resume_id).first()
        if not r:
            print(f"[score] resume {resume_id} not found")
            return

        ext = db.query(ResumeExtraction).filter(ResumeExtraction.resume_id == resume_id).first()
        profiles = db.query(SocialProfile).filter(SocialProfile.resume_id == resume_id).all()

        extraction_dict = {
            "parsed_urls": list(r.parsed_urls or []),
            "validated_urls": list(ext.validated_urls or []) if ext else [],
            "skills": list(ext.skills or []) if ext else [],
            "experience": list(ext.experience or []) if ext else [],
            "projects": list(ext.projects or []) if ext else [],
        }
        profiles_dicts = [
            {
                "source": p.source,
                "status": p.status,
                "raw_payload": p.raw_payload or {},
                "error_reason": p.error_reason,
            }
            for p in profiles
        ]

        flow = get_flow(r.flow_id or "developer")
        result = run_score(flow, extraction_dict, profiles_dicts)

        # Upsert score row (idempotent)
        existing = db.query(ResumeScore).filter(ResumeScore.resume_id == resume_id).first()
        if not existing:
            existing = ResumeScore(resume_id=resume_id)
            db.add(existing)
        existing.presence_score = result.presence_score
        existing.developer_score = result.developer_score
        existing.skill_score = result.skill_score
        existing.total = result.total
        existing.breakdown = result.breakdown
        existing.hard_red_flag = result.hard_red_flag

        r.status = "scored"
        mark_job(db, resume_id, "score", "ok")
        db.flush()  # ensure the new ResumeScore is visible to the percentile query

        # Recompute percentile for the whole batch.
        if r.upload_batch:
            recompute_batch(db, str(r.upload_batch))

    print(f"[score] resume {resume_id} scored: {result.total}")


if __name__ == "__main__":
    consume(Q_SCORE, handle)
