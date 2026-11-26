# Give every test its own application and database while sharing that database with the event reader.
"""SQLite is only a fast test double here; it does not validate PostgreSQL behavior."""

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
    """Create an isolated database and app, including a replacement event-stream session factory."""
    from backend.app.core.config import get_settings

    # Provide public host capabilities without depending on developer credentials.
    monkeypatch.setenv("TRIGUARD_PROVIDER_MODE", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-only")
    get_settings.cache_clear()

    # Check idle connections before reuse so a restarted database does not leave a stale connection in use.
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    app = create_app()

    def dependency():
        """Provide and close a test request session without leaking connection state."""
        with factory() as db:
            yield db

    app.dependency_overrides[session] = dependency
    monkeypatch.setattr("backend.app.api.events.tasks.session_factory", lambda: factory)

    with TestClient(app) as client:
        yield client, factory

    engine.dispose()
    get_settings.cache_clear()
