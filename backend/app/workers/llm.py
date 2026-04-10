"""LLM worker. Batches up to 10 resumes per Gemini call (see plan §5/§8).

Implementation choice: we use pika's basic_get loop to drain up to BATCH_SIZE messages
per pass, then issue one extract_batch() call, then ack all of them together.
"""

import json
import time
from typing import List

from app.circuit import CircuitBreaker
from app.db import db_session
from app.llm.client import get_llm
from app.models import Resume, ResumeExtraction
from app.mq import Q_LLM, Q_SOCIAL, connect, publish
from app.workers.base import mark_job

_llm_cb = CircuitBreaker("llm")

BATCH_SIZE = 10
DRAIN_WAIT_SECONDS = 2.0


def _collect_batch(channel) -> list:
    """Drain up to BATCH_SIZE messages without blocking forever."""
    items = []
    deadline = time.time() + DRAIN_WAIT_SECONDS
    while len(items) < BATCH_SIZE and time.time() < deadline:
        method, props, body = channel.basic_get(queue=Q_LLM, auto_ack=False)
        if method is None:
            time.sleep(0.2)
            continue
        try:
            payload = json.loads(body.decode("utf-8"))
        except Exception:
            channel.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
            continue
        items.append((method, payload))
    return items


def _process(items: list) -> List[str]:
    resume_ids = [it[1]["resume_id"] for it in items]
    with db_session() as db:
        resumes = db.query(Resume).filter(Resume.id.in_(resume_ids)).all()
        by_id = {str(r.id): r for r in resumes}

        llm_inputs = []
        for rid in resume_ids:
            r = by_id.get(rid)
            if not r:
                continue
            llm_inputs.append({
                "resume_id": rid,
                "raw_text": r.raw_text or "",
                "parsed_urls": list(r.parsed_urls or []),
            })

        if _llm_cb.is_open():
            print("[llm] circuit breaker open, requeueing batch")
            raise RuntimeError("llm circuit breaker open")

        llm = get_llm()
        try:
            results = llm.extract_batch(llm_inputs)
            _llm_cb.record_success()
        except Exception as e:
            _llm_cb.record_failure()
            raise
        by_result = {r["resume_id"]: r for r in results}

        processed_ids: List[str] = []
        for rid in resume_ids:
            r = by_id.get(rid)
            if not r:
                continue
            res = by_result.get(rid)
            if not res:
                mark_job(db, rid, "llm", "failed", error="no result from llm")
                continue

            existing = (
                db.query(ResumeExtraction)
                .filter(ResumeExtraction.resume_id == rid)
                .first()
            )
            if existing is None:
                existing = ResumeExtraction(resume_id=rid)
                db.add(existing)
            existing.skills = res.get("skills", [])
            existing.experience = res.get("experience", [])
            existing.projects = res.get("projects", [])
            existing.validated_urls = res.get("validated_urls", [])

            r.status = "extracted"
            mark_job(db, rid, "llm", "ok")
            processed_ids.append(rid)
    return processed_ids


def run() -> None:
    conn = connect()
    ch = conn.channel()
    ch.queue_declare(queue=Q_LLM, durable=True)
    ch.queue_declare(queue=Q_SOCIAL, durable=True)
    ch.basic_qos(prefetch_count=BATCH_SIZE)
    print(f"[llm] consuming batches of up to {BATCH_SIZE}")

    while True:
        items = _collect_batch(ch)
        if not items:
            continue
        try:
            processed = _process(items)
        except Exception as e:
            print(f"[llm] batch failed: {e}; requeueing")
            for method, _ in items:
                ch.basic_nack(delivery_tag=method.delivery_tag, requeue=True)
            time.sleep(2)
            continue

        for method, _ in items:
            ch.basic_ack(delivery_tag=method.delivery_tag)

        for rid in processed:
            publish(Q_SOCIAL, {"resume_id": rid})
        print(f"[llm] batch processed {len(processed)} resumes")


if __name__ == "__main__":
    run()
