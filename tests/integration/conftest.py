"""SQLite is only a fast test double here; it does not validate PostgreSQL behavior."""

import os

os.environ.setdefault("TRIGUARD_API_TOKEN", "local-test-token-not-a-secret-123")
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api.dependencies import session
from backend.app.main import create_app
from backend.app.persistence.models.task import Base


@pytest.fixture
def harness(monkeypatch):
    """为每个测试创建独立数据库与应用，并替换事件流的数据会话。

    Create an isolated database and app, including a replacement event-stream session factory.
    """
    from backend.app.core.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setenv("TRIGUARD_API_TOKEN", "local-test-token-not-a-secret-123")
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    app = create_app()

    def dependency():
        """向测试请求提供会话，结束后关闭，避免测试间共享连接状态。

        Provide and close a test request session without leaking connection state.
        """
        with factory() as db:
            yield db

    app.dependency_overrides[session] = dependency
    monkeypatch.setattr("backend.app.api.events.tasks.session_factory", lambda: factory)
    with TestClient(app) as client:
        client.headers["Authorization"] = "Bearer local-test-token-not-a-secret-123"
        yield client, factory
    engine.dispose()
    get_settings.cache_clear()
