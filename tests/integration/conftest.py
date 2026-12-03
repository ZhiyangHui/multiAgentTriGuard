# Give every test its own application and database while sharing that database with the event reader.
"""Default to SQLite; use isolated schemas for opt-in PostgreSQL integration runs."""

import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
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

    # PostgreSQL uses a private schema per test so independent sessions see the same
    # tables without sharing rows with another test or the developer's workspace.
    pg_url = os.getenv("TRIGUARD_TEST_DATABASE_URL")
    if pg_url:
        schema = "batch_test_" + uuid4().hex
        admin = create_engine(pg_url)
        with admin.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        engine = create_engine(pg_url, connect_args={"options": f"-csearch_path={schema}"})
    else:
        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
    try:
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

    finally:
        engine.dispose()
        if pg_url:
            with admin.begin() as connection:
                connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            admin.dispose()
        get_settings.cache_clear()
