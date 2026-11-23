# Persist each run and its ordered events under a single task identifier.
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now():
    """生成带时区的 UTC 时间，统一数据库时间语义。

    Return a timezone-aware UTC timestamp for persisted records.
    """
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """集中登记 SQLAlchemy 模型元数据，供会话和迁移引用。

    Collect SQLAlchemy model metadata for persistence and migrations.
    """

    pass


class Task(Base):
    """保存任务内容、状态及结果；当前一条任务对应一次执行。

    Persist task input, status, and result; one task currently represents one execution.
    """

    __tablename__ = "tasks"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    owner: Mapped[str] = mapped_column(String(80), index=True)
    title: Mapped[str] = mapped_column(String(160))
    prompt: Mapped[str] = mapped_column(Text)
    document: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(24), default="queued", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    event_sequence: Mapped[int] = mapped_column(Integer, default=0)


class Event(Base):
    """保存任务内递增的事件，支持刷新后的进度重放。

    Persist per-task ordered events for progress replay after reconnecting.
    """

    __tablename__ = "task_events"
    __table_args__ = (UniqueConstraint("task_id", "sequence"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[UUID] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    sequence: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
