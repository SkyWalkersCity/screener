import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, Text, ForeignKey, Numeric, Boolean, Integer, PrimaryKeyConstraint
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY

from app.db import Base


def _uuid():
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"
    id = Column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    email = Column(String, unique=True, nullable=False)
    password_hash = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class Resume(Base):
    __tablename__ = "resumes"
    id = Column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    uploaded_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    uploader_id = Column(UUID(as_uuid=False), ForeignKey("users.id"))
    upload_batch = Column(UUID(as_uuid=False), index=True)
    flow_id = Column(String, default="developer")
    filename = Column(String)
    status = Column(String, default="queued")  # queued|ingested|extracted|enriched|scored|failed
    raw_text = Column(Text)
    parsed_urls = Column(ARRAY(String), default=list)


class ResumeExtraction(Base):
    __tablename__ = "resume_extractions"
    id = Column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    resume_id = Column(UUID(as_uuid=False), ForeignKey("resumes.id"), unique=True)
    skills = Column(ARRAY(String), default=list)
    experience = Column(JSONB, default=list)
    projects = Column(JSONB, default=list)
    validated_urls = Column(JSONB, default=list)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class SocialProfile(Base):
    __tablename__ = "social_profiles"
    id = Column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    resume_id = Column(UUID(as_uuid=False), ForeignKey("resumes.id"), index=True)
    source = Column(String)               # github|linkedin|blog
    status = Column(String)               # ok|missing|unavailable
    raw_payload = Column(JSONB, default=dict)
    fetched_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    error_reason = Column(Text)


class ResumeScore(Base):
    __tablename__ = "resume_scores"
    id = Column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    resume_id = Column(UUID(as_uuid=False), ForeignKey("resumes.id"), unique=True, index=True)
    presence_score = Column(Numeric)
    developer_score = Column(Numeric)
    skill_score = Column(Numeric)
    total = Column(Numeric)
    breakdown = Column(JSONB, default=list)
    percentile = Column(Numeric)
    gold_badge = Column(Boolean, default=False)
    red_flag = Column(Boolean, default=False)
    hard_red_flag = Column(Boolean, default=False)
    scored_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class JobState(Base):
    __tablename__ = "job_state"
    resume_id = Column(UUID(as_uuid=False))
    stage = Column(String)
    status = Column(String)         # pending|running|ok|retrying|failed|circuit_open
    attempts = Column(Integer, default=0)
    last_error = Column(Text)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    __table_args__ = (PrimaryKeyConstraint("resume_id", "stage"),)


class CircuitState(Base):
    __tablename__ = "circuit_state"
    name = Column(String, primary_key=True)
    state = Column(String, default="closed")   # closed|open|half_open
    failure_count = Column(Integer, default=0)
    opened_at = Column(DateTime(timezone=True))
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow)
