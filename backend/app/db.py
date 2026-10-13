"""Persistence layer (FR-1.3 / section 5.2).

SQLAlchemy 2.0 ORM over SQLite by default (swap DT_DATABASE_URL for
TimescaleDB/PostgreSQL in production). Tables mirror the SRS data model plus a
few operational tables (anomaly events, scenarios, lab results, audit log).
"""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    Integer,
    String,
    create_engine,
    select,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from app.config import get_settings


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class ProcessData(Base):
    __tablename__ = "process_data"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    unit: Mapped[str] = mapped_column(String(16), index=True)
    tag: Mapped[str] = mapped_column(String(64), index=True)
    value: Mapped[float] = mapped_column(Float)
    quality: Mapped[int] = mapped_column(Integer, default=192)  # OPC UA Good


class QualityPrediction(Base):
    __tablename__ = "quality_predictions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    unit: Mapped[str] = mapped_column(String(16), index=True)
    product_grade: Mapped[str] = mapped_column(String(20))
    horizon_min: Mapped[int] = mapped_column(Integer)
    predicted_mi: Mapped[float] = mapped_column(Float)
    predicted_density: Mapped[float] = mapped_column(Float)
    predicted_mw: Mapped[float] = mapped_column(Float)
    model_version: Mapped[str] = mapped_column(String(32))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)


class AnomalyEvent(Base):
    __tablename__ = "anomaly_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    unit: Mapped[str] = mapped_column(String(16), index=True)
    severity: Mapped[str] = mapped_column(String(16))
    score: Mapped[float] = mapped_column(Float)
    message: Mapped[str] = mapped_column(String(256))
    contributions: Mapped[dict] = mapped_column(JSON, default=dict)
    acknowledged: Mapped[int] = mapped_column(Integer, default=0)


class Scenario(Base):
    __tablename__ = "scenarios"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    name: Mapped[str] = mapped_column(String(80))
    unit: Mapped[str] = mapped_column(String(16), index=True)
    changes: Mapped[dict] = mapped_column(JSON, default=dict)
    horizon_min: Mapped[int] = mapped_column(Integer, default=120)
    result: Mapped[dict] = mapped_column(JSON, default=dict)


class LabResult(Base):
    __tablename__ = "lab_results"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    unit: Mapped[str] = mapped_column(String(16), index=True)
    mi: Mapped[float | None] = mapped_column(Float, nullable=True)
    density: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(24), default="LIMS")


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    signature: Mapped[str] = mapped_column(String(96), unique=True, index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    unit: Mapped[str] = mapped_column(String(16), index=True)
    category: Mapped[str] = mapped_column(String(24), index=True)
    severity: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(String(600))
    impact: Mapped[str] = mapped_column(String(400), default="")
    recommended_action: Mapped[str] = mapped_column(String(400), default="")
    recipients: Mapped[list] = mapped_column(JSON, default=list)
    channels: Mapped[list] = mapped_column(JSON, default=list)
    # status: new | acknowledged | dispatched | resolved
    status: Mapped[str] = mapped_column(String(16), default="new")
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class IntegrationEvent(Base):
    __tablename__ = "integration_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    system: Mapped[str] = mapped_column(String(32), index=True)
    direction: Mapped[str] = mapped_column(String(12))  # inbound|outbound
    entity: Mapped[str] = mapped_column(String(48), index=True)
    verb: Mapped[str] = mapped_column(String(24))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(16), default="queued")


class NonConformance(Base):
    """Quality non-conformance record / CAPA (ISO 9001 §10.2)."""
    __tablename__ = "non_conformances"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    signature: Mapped[str] = mapped_column(String(96), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    unit: Mapped[str] = mapped_column(String(16), index=True)
    grade: Mapped[str] = mapped_column(String(24), default="-")
    lot_id: Mapped[str | None] = mapped_column(String(24), nullable=True, index=True)
    ntype: Mapped[str] = mapped_column(String(24), default="manual")
    severity: Mapped[str] = mapped_column(String(16), default="warning")
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(String(800), default="")
    root_cause: Mapped[list] = mapped_column(JSON, default=list)
    actions: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(16), default="open")  # open|investigating|closed
    owner_role: Mapped[str] = mapped_column(String(32), default="operator")
    closed_ts: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closure_note: Mapped[str | None] = mapped_column(String(400), nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    actor: Mapped[str] = mapped_column(String(64), default="system")
    action: Mapped[str] = mapped_column(String(64))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)


_settings = get_settings()
_connect_args = {"check_same_thread": False} if _settings.database_url.startswith("sqlite") else {}
engine = create_engine(_settings.database_url, connect_args=_connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, class_=Session)


def init_db() -> None:
    Base.metadata.create_all(engine)


@contextmanager
def session_scope() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def record_audit(actor: str, action: str, detail: dict | None = None) -> None:
    with session_scope() as s:
        s.add(AuditLog(actor=actor, action=action, detail=detail or {}))


__all__ = [
    "Base", "ProcessData", "QualityPrediction", "AnomalyEvent", "Scenario",
    "LabResult", "AuditLog", "Notification", "IntegrationEvent", "NonConformance", "engine",
    "SessionLocal", "init_db", "session_scope", "record_audit", "utcnow", "select",
]
