"""Ingest worker: parse file → extract text + URLs → persist → publish to llm queue."""

import os

from app.db import db_session
from app.models import Resume
from app.mq import Q_INGEST, Q_LLM, consume, publish
from app.parsers.docx import extract_text_from_docx
from app.parsers.pdf import extract_text_from_pdf
from app.parsers.urls import extract_urls
from app.workers.base import mark_job


def _parse_file(path: str) -> str:
    lower = path.lower()
    if lower.endswith(".pdf"):
        return extract_text_from_pdf(path)
    if lower.endswith(".docx"):
        return extract_text_from_docx(path)
    # plain text fallback
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()
    except Exception:
        return ""


def handle(payload: dict) -> None:
    resume_id = payload["resume_id"]
    path = payload["path"]

    with db_session() as db:
        resume = db.query(Resume).filter(Resume.id == resume_id).first()
        if not resume:
            print(f"[ingest] resume {resume_id} not found, skipping")
            return

        # Idempotency guard: if already ingested, just re-publish downstream.
        if resume.status not in ("queued",):
            print(f"[ingest] resume {resume_id} already in status={resume.status}, forwarding")
            publish(Q_LLM, {"resume_id": resume_id})
            return

        try:
            text = _parse_file(path)
            urls = extract_urls(text)
            resume.raw_text = text
            resume.parsed_urls = urls
            resume.status = "ingested"
            mark_job(db, resume_id, "ingest", "ok")
        except Exception as e:
            mark_job(db, resume_id, "ingest", "failed", error=str(e))
            raise

    # delete the uploaded file (TODO: S3 archive first)
    try:
        os.remove(path)
    except OSError:
        pass

    publish(Q_LLM, {"resume_id": resume_id})
    print(f"[ingest] resume {resume_id} -> llm")


if __name__ == "__main__":
    consume(Q_INGEST, handle)
