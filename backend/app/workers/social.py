"""Social fan-out worker: calls every SocialSourceService registered for this flow,
writes one social_profiles row per source, then publishes to the score queue.

Each source call is wrapped in a circuit breaker. If the breaker is open, the source
returns "unavailable" without making the external call. See plan.md §10/§13.
"""

from app.circuit import CircuitBreaker
from app.db import db_session
from app.models import Resume, ResumeExtraction, SocialProfile
from app.mq import Q_SCORE, Q_SOCIAL, consume, publish
from app.sources.base import CandidateContext, ProfileResult
from app.sources.registry import get_sources_for_flow
from app.workers.base import mark_job


def handle(payload: dict) -> None:
    resume_id = payload["resume_id"]
    with db_session() as db:
        r = db.query(Resume).filter(Resume.id == resume_id).first()
        if not r:
            print(f"[social] resume {resume_id} not found")
            return
        ext = db.query(ResumeExtraction).filter(ResumeExtraction.resume_id == resume_id).first()
        if not ext:
            print(f"[social] resume {resume_id} has no extraction yet, requeueing")
            raise RuntimeError("extraction missing")

        # Delete any prior rows so re-runs are idempotent.
        db.query(SocialProfile).filter(SocialProfile.resume_id == resume_id).delete()

        candidate = CandidateContext(
            resume_id=resume_id,
            parsed_urls=list(r.parsed_urls or []),
            validated_urls=list(ext.validated_urls or []),
            skills=list(ext.skills or []),
            experience=list(ext.experience or []),
        )

        sources = get_sources_for_flow(r.flow_id or "developer")
        for svc in sources:
            cb = CircuitBreaker(svc.source_name)

            if cb.is_open():
                db.add(SocialProfile(
                    resume_id=resume_id,
                    source=svc.source_name,
                    status="unavailable",
                    raw_payload={},
                    error_reason=f"{svc.source_name}: circuit breaker open",
                ))
                print(f"[social] {svc.source_name} circuit open, skipping")
                continue

            try:
                result = svc.fetch(candidate)
                cb.record_success()
            except Exception as e:
                cb.record_failure()
                db.add(SocialProfile(
                    resume_id=resume_id,
                    source=svc.source_name,
                    status="unavailable",
                    raw_payload={},
                    error_reason=f"uncaught: {e}",
                ))
                print(f"[social] {svc.source_name} failed: {e}")
                continue

            db.add(SocialProfile(
                resume_id=resume_id,
                source=result.source,
                status=result.status,
                raw_payload=result.payload,
                error_reason=result.error_reason,
            ))

        r.status = "enriched"
        mark_job(db, resume_id, "social", "ok")

    publish(Q_SCORE, {"resume_id": resume_id})
    print(f"[social] resume {resume_id} -> score")


if __name__ == "__main__":
    consume(Q_SOCIAL, handle)
