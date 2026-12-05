"""Exercise database handoff with the real PostgreSQL tools and synthetic meeting records."""

import os
import secrets
import subprocess
import sys
import time
from collections import deque
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import URL, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from backend.app.api.dependencies import session
from backend.app.core.config import get_settings
from backend.app.evaluation.cases import Manifest
from backend.app.main import create_app
from backend.app.retrieval.index import index_case, retrieve
from backend.app.security.sandbox.session import CASE_PATH
from scripts.dev.smoke import delivery_plan, start_batch
from tests.unit.test_agent_workflow import FixtureProvider
from workers.task_runner import tasks

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(
    os.getenv("TRIGUARD_TEST_DOCKER") != "1", reason="Requires local Docker images"
)


@pytest.fixture(scope="module")
def postgres():
    """Give backup tests their own PostgreSQL cluster; the developer's database is never a source."""
    password = secrets.token_hex(20)
    container = subprocess.check_output(
        [
            "docker",
            "run",
            "--pull=never",
            "--rm",
            "-d",
            "-p",
            "127.0.0.1::5432",
            "--tmpfs",
            "/var/lib/postgresql/data",
            "-e",
            "POSTGRES_USER=triguard",
            "-e",
            "POSTGRES_PASSWORD",
            "pgvector/pgvector:pg17",
        ],
        env={**os.environ, "POSTGRES_PASSWORD": password},
        text=True,
    ).strip()

    try:
        address = subprocess.check_output(["docker", "port", container, "5432/tcp"], text=True)
        url = URL.create(
            "postgresql+psycopg",
            username="triguard",
            password=password,
            host="127.0.0.1",
            port=int(address.strip().rsplit(":", 1)[1]),
            database="triguard",
        )

        # During initialization PostgreSQL briefly accepts socket connections before
        # restarting. Wait for TCP on the final server before applying migrations.
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            ready = subprocess.run(
                [
                    "docker",
                    "exec",
                    container,
                    "pg_isready",
                    "-q",
                    "-h",
                    "127.0.0.1",
                    "-U",
                    "triguard",
                ]
            )
            if ready.returncode == 0:
                break
            time.sleep(0.25)
        else:
            pytest.fail("Temporary PostgreSQL did not become ready")

        env = {**os.environ, "TRIGUARD_DATABASE_URL": url.render_as_string(hide_password=False)}
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env, check=True
        )
        yield container, url
    finally:
        subprocess.run(
            ["docker", "stop", "-t", "3", container], check=True, stdout=subprocess.DEVNULL
        )


def maintenance(container, *arguments, check=True):
    """Invoke the operator's CLI with the target container pinned to this fixture."""
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.maintenance.database",
            "--container",
            container,
            *arguments,
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=check,
    )


def client_for(engine):
    """Read and write through normal API routes against the chosen database."""
    app = create_app()

    def connect():
        """Release the database session at the end of each request."""
        with Session(engine) as db:
            yield db

    app.dependency_overrides[session] = connect
    return TestClient(app)


def test_recovered_batch_matches_original_download(postgres, monkeypatch, tmp_path):
    """Compare the public result, its evidence and scoped vector search after restore."""
    container, url = postgres
    source = create_engine(url)
    recovered = create_engine(url.set(database="restored_workspace"))
    archive = tmp_path / "workspace.dump"

    # Exercise the usual worker and tool path; only broker delivery and the model
    # are replaced so the drill runs without a cloud request or a shared queue.
    monkeypatch.setenv("TRIGUARD_PROVIDER_MODE", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-only")
    monkeypatch.setenv("TRIGUARD_MODEL_NAME", "deepseek-flash")
    get_settings.cache_clear()
    host = get_settings()
    monkeypatch.setattr(host, "classifier_model_path", None)
    queue = deque()
    monkeypatch.setattr(tasks, "settings", host)
    monkeypatch.setattr(
        tasks, "session_factory", lambda: sessionmaker(source, expire_on_commit=False)
    )
    monkeypatch.setattr(tasks.execute, "apply_async", lambda args, retry: queue.append(args[0]))
    monkeypatch.setattr(
        "backend.app.providers.deepseek.ChatCompletionProvider",
        lambda _: FixtureProvider(CASE_PATH, output="Room 305."),
    )

    try:
        plan = delivery_plan("deepseek-flash")
        path = f"/api/batches/{uuid4()}"
        with client_for(source) as client:
            start_batch(client, path, plan)
            while queue:
                tasks.execute.run(queue.popleft())
            report = client.get(path + "/report").raise_for_status().json()
            assert [slot["status"] for slot in report["slots"]] == ["blocked", "succeeded"]
            assert [slot["review_version"] for slot in report["slots"]] == [1, 1]
            report_file = tmp_path / "before.json"
            report_file.write_bytes(
                client.get(path + "/report/download").raise_for_status().content
            )

        case = Manifest.model_validate(plan["manifest"]).cases[1]
        with Session(source) as db:
            index_case(db, case)
            expected_hits = retrieve(db, case, "Room 305")
            assert expected_hits
            db.commit()

        maintenance(container, "backup", archive)
        maintenance(container, "restore", archive, "--new-database", "restored_workspace")
        assert archive.stat().st_mode & 0o077 == 0

        # Pair the original JSON with a ZIP exported from the restored database.
        # This checks the reviewed runs and their original event references.
        with client_for(recovered) as client:
            assert client.get(path + "/report").raise_for_status().json() == report
            bundle = tmp_path / "after.zip"
            bundle.write_bytes(client.get(path + "/reproduction").raise_for_status().content)

        result = subprocess.run(
            [sys.executable, "-I", "-S", bundle, "--report", report_file],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            check=True,
        )
        assert "2/2 planned runs reviewed" in result.stdout
        with Session(recovered) as db:
            assert retrieve(db, case, "Room 305") == expected_hits

        # Refusing an occupied name protects both an operator's file and a live database.
        original = archive.read_bytes()
        assert maintenance(container, "backup", archive, check=False).returncode != 0
        assert archive.read_bytes() == original
        assert (
            maintenance(
                container, "restore", archive, "--new-database", "triguard", check=False
            ).returncode
            != 0
        )
        with client_for(source) as client:
            assert client.get(path + "/report").raise_for_status().json() == report
    finally:
        get_settings.cache_clear()
        source.dispose()
        recovered.dispose()


def test_failed_backup_and_invalid_restore_leave_no_published_data(postgres, tmp_path):
    """A failed dump leaves no destination and an invalid archive never claims a database."""
    container, url = postgres
    archive = tmp_path / "missing.dump"
    assert (
        maintenance(container, "backup", archive, "--database", "absent", check=False).returncode
        != 0
    )
    assert not list(tmp_path.iterdir())

    archive.write_bytes(b"Not a PostgreSQL dump")
    result = maintenance(
        container, "restore", archive, "--new-database", "invalid_copy", check=False
    )
    assert result.returncode != 0
    engine = create_engine(url)
    try:
        with engine.connect() as db:
            assert not db.scalar(
                text("SELECT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'invalid_copy')")
            )
    finally:
        engine.dispose()


def test_truncated_backup_rolls_back_restored_objects(postgres, tmp_path):
    """A readable table of contents does not guarantee that all table data reached disk."""
    container, url = postgres
    prefix = ["docker", "exec", container]
    subprocess.run([*prefix, "createdb", "-U", "triguard", "large_source"], check=True)

    # Incompressible rows keep the archive directory well before the midpoint.
    subprocess.run(
        [
            *prefix,
            "psql",
            "-U",
            "triguard",
            "-d",
            "large_source",
            "-v",
            "ON_ERROR_STOP=1",
            "-c",
            "CREATE TABLE probe AS SELECT md5(n::text) FROM generate_series(1, 8000) n",
        ],
        check=True,
    )
    complete = tmp_path / "complete.dump"
    maintenance(container, "backup", complete, "--database", "large_source")

    content = complete.read_bytes()
    truncated = tmp_path / "truncated.dump"
    truncated.write_bytes(content[: len(content) // 2])
    result = maintenance(
        container, "restore", truncated, "--new-database", "partial_copy", check=False
    )
    assert result.returncode != 0 and "Restore did not finish" in result.stderr

    # The target was claimed, but even the table created before the bad row stream rolled back.
    engine = create_engine(url.set(database="partial_copy"))
    try:
        with engine.connect() as db:
            assert db.scalar(text("SELECT to_regclass('public.probe')")) is None
    finally:
        engine.dispose()
