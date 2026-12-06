# Persist each run and its ordered events under a single task identifier.
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now():
    """Return a timezone-aware UTC timestamp for persisted records."""
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Collect SQLAlchemy model metadata for persistence and migrations."""

    pass


class PdfSource(Base):
    """Immutable source bytes and page text for a workspace upload."""

    __tablename__ = "pdf_sources"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    owner: Mapped[str] = mapped_column(String(80))
    filename: Mapped[str] = mapped_column(String(180))
    sha256: Mapped[str] = mapped_column(String(64))
    body: Mapped[bytes] = mapped_column(LargeBinary)
    pages: Mapped[list] = mapped_column(JSON)
    source_format: Mapped[str] = mapped_column(String(4), default="pdf", server_default="pdf")


class Task(Base):
    """Persist task input, status, and result; one task currently represents one execution."""

    __tablename__ = "tasks"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    owner: Mapped[str] = mapped_column(String(80), index=True)

    title: Mapped[str] = mapped_column(String(160))
    prompt: Mapped[str] = mapped_column(Text)
    document: Mapped[str] = mapped_column(Text, default="")

    status: Mapped[str] = mapped_column(String(24), default="queued", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    # Only explicit browser launches are eligible for standalone worker recovery.
    recovery_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)

    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    event_sequence: Mapped[int] = mapped_column(Integer, default=0)


class TaskLaunch(Base):
    """Bind a browser retry key to one accepted set of inputs in one workspace."""

    __tablename__ = "task_launches"

    owner: Mapped[str] = mapped_column(String(80), primary_key=True)
    key: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    digest: Mapped[str] = mapped_column(String(64))
    task_id: Mapped[UUID] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"))


class Event(Base):
    """Persist per-task ordered events for progress replay after reconnecting."""

    __tablename__ = "task_events"
    __table_args__ = (UniqueConstraint("task_id", "sequence"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[UUID] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    sequence: Mapped[int] = mapped_column(Integer)

    kind: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ExperimentVersion(Base):
    """Prevent published case or manifest revisions from acquiring different content."""

    __tablename__ = "experiment_versions"

    key: Mapped[str] = mapped_column(String(256), primary_key=True)
    digest: Mapped[str] = mapped_column(String(64))


class BatchPlan(Base):
    """Store immutable plan inputs and the approved expansion under a client retry key."""

    __tablename__ = "batch_plans"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    owner: Mapped[str] = mapped_column(String(80))
    fingerprint: Mapped[str] = mapped_column(String(64))

    # Set once by the worker before Docker launches the first container. A NULL value
    # distinguishes drafts and older plans from batches with a recorded local image ID.
    image_pin: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    # A deadline belongs to an active batch, independent of its immutable plan.
    recovery_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)

    manifest: Mapped[dict] = mapped_column(JSON)
    snapshot: Mapped[dict] = mapped_column(JSON)


class BatchSlot(Base):
    """Keep the task identity and model-call ledger for one frozen comparison."""

    __tablename__ = "batch_slots"

    plan_id: Mapped[UUID] = mapped_column(ForeignKey("batch_plans.id"), primary_key=True)
    number: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[UUID] = mapped_column(ForeignKey("tasks.id"), unique=True)

    attempts: Mapped[int] = mapped_column(Integer, default=0)
    calls_started: Mapped[int] = mapped_column(Integer, default=0)
    pending_call: Mapped[str | None] = mapped_column(String(64))


class BatchAttempt(Base):
    """Retain each successful worker claim even after the slot receives a replacement task."""

    __tablename__ = "batch_attempts"
    __table_args__ = (
        ForeignKeyConstraint(["plan_id", "slot"], ["batch_slots.plan_id", "batch_slots.number"]),
        UniqueConstraint("plan_id", "slot", "ordinal"),
    )

    # A task can leave the queue only once. Its UUID also identifies its execution record.
    task_id: Mapped[UUID] = mapped_column(ForeignKey("tasks.id"), primary_key=True)
    plan_id: Mapped[UUID] = mapped_column(Uuid)
    slot: Mapped[int] = mapped_column(Integer)
    ordinal: Mapped[int] = mapped_column(Integer)
