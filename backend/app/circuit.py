"""Postgres-backed circuit breaker. Shared across all worker replicas.

States: closed → open → half_open → closed (or back to open).

Usage:
    cb = CircuitBreaker("gemini")
    if cb.is_open():
        return UNAVAILABLE
    try:
        result = call_external()
        cb.record_success()
    except Exception:
        cb.record_failure()
        raise
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.config import settings
from app.db import db_session
from app.models import CircuitState


class CircuitBreaker:
    def __init__(self, name: str) -> None:
        self.name = name
        self.threshold = settings.cb_failure_threshold
        self.open_seconds = settings.cb_open_seconds

    def _get(self, db: Session) -> CircuitState:
        row = db.query(CircuitState).filter(CircuitState.name == self.name).first()
        if not row:
            row = CircuitState(name=self.name, state="closed", failure_count=0)
            db.add(row)
            db.flush()
        return row

    def is_open(self) -> bool:
        with db_session() as db:
            row = self._get(db)
            if row.state == "closed":
                return False
            if row.state == "open":
                if row.opened_at and datetime.now(timezone.utc) - row.opened_at.replace(
                    tzinfo=timezone.utc
                ) > timedelta(seconds=self.open_seconds):
                    row.state = "half_open"
                    row.updated_at = datetime.now(timezone.utc)
                    return False  # allow a probe
                return True
            # half_open — allow one probe
            return False

    def record_success(self) -> None:
        with db_session() as db:
            row = self._get(db)
            row.state = "closed"
            row.failure_count = 0
            row.opened_at = None
            row.updated_at = datetime.now(timezone.utc)

    def record_failure(self) -> None:
        with db_session() as db:
            row = self._get(db)
            row.failure_count = (row.failure_count or 0) + 1
            row.updated_at = datetime.now(timezone.utc)
            if row.failure_count >= self.threshold:
                row.state = "open"
                row.opened_at = datetime.now(timezone.utc)
