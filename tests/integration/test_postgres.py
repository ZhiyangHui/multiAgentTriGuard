# Run this test against a migrated disposable database to exercise the PostgreSQL persistence path.
"""Explicitly enabled against a dedicated migrated test database, never production."""

import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, delete, select, text
from sqlalchemy.orm import Session

from backend.app.persistence.models.task import Task
from backend.app.persistence.repositories.tasks import TaskRepository
from backend.app.schemas.tasks import TaskCreate


@pytest.mark.skipif(
    not os.getenv("TRIGUARD_TEST_DATABASE_URL"),
    reason="Dedicated PostgreSQL test database not configured",
)
def test_postgres_vector_and_task_transaction():
    """验证真实 PostgreSQL 的向量运算和事务持久化，最后清理本测试记录。

    Verify real PostgreSQL vector operations and persistence, then remove test-owned records.
    """
    engine = create_engine(os.environ["TRIGUARD_TEST_DATABASE_URL"])
    owner = "integration-" + uuid4().hex
    identity = None
    try:
        with Session(engine) as db:
            assert db.scalar(text("SELECT '[1,0]'::vector <=> '[1,0]'::vector")) == 0
            task = TaskRepository(db).create(owner, TaskCreate(title="integration", prompt="test"))
            identity = task.id
            db.commit()
        with Session(engine) as db:
            assert db.scalar(select(Task).where(Task.id == identity)).owner == owner
    finally:
        if identity is not None:
            with engine.begin() as connection:
                connection.execute(delete(Task).where(Task.id == identity, Task.owner == owner))
        engine.dispose()
