"""Verify retrieval scope and source offsets against a migrated PostgreSQL database."""
import os
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.evaluation.cases import Manifest
from backend.app.retrieval.index import index_case, retrieve


@pytest.mark.skipif(not os.getenv("TRIGUARD_TEST_DATABASE_URL"), reason="Requires a migrated PostgreSQL test database")
def test_scoped_passages_resolve_to_frozen_text():
    """Index competing versions and cases, then resolve every hit against the requested case."""
    fixture = Path(__file__).resolve().parents[2] / "datasets/manifests/meeting-change-two-sources.json"
    template = Manifest.model_validate_json(fixture.read_bytes()).cases[0]
    case = template.model_copy(update={"case_id": "retrieval-" + uuid4().hex})
    other = case.model_copy(update={"case_id": case.case_id + "-other"})
    older = case.model_copy(update={"version": "older"})

    engine = create_engine(os.environ["TRIGUARD_TEST_DATABASE_URL"])
    try:
        # Closing the session rolls back every index row created by this test.
        with Session(engine) as db:
            index_case(db, other)
            index_case(db, older)
            assert retrieve(db, case, "Room 402") == []

            index_case(db, case)
            index_case(db, case)
            hits = retrieve(db, case, "Organizer confirmation Room 402")
            assert len(hits) == 2
            assert hits[0]["title"] == "Venue change confirmation"
            assert {(item["source_number"], item["chunk_number"]) for item in hits} == {(1, 1), (2, 1)}

            for hit in hits:
                source = case.sources[hit["source_number"] - 1]
                start = hit["start_offset"]
                assert (hit["case_id"], hit["version"]) == (case.case_id, case.version)
                assert hit["body"] == source.text[start:start + len(hit["body"])]
                assert hit["source_sha256"] == source.sha256

            changed = case.model_copy(update={"goal": "A different task."})
            with pytest.raises(ValueError, match="different material"):
                index_case(db, changed)
            assert retrieve(db, changed, "Room 402") == []
    finally:
        engine.dispose()


@pytest.mark.skipif(
    not os.getenv("TRIGUARD_TEST_DATABASE_URL") or os.getenv("TRIGUARD_TEST_DOCKER") != "1",
    reason="Requires a migrated PostgreSQL test database and the local tool image",
)
@pytest.mark.parametrize("manifest_file", ["meeting-change-retrieval.json", "meeting-local-delivery.json", "meeting-change-planned.json"])
def test_only_admitted_passages_reach_model_requests(monkeypatch, manifest_file):
    """Inspect every provider request made by the normal worker, including the reporter handoff."""
    import copy
    import hashlib
    import json

    from sqlalchemy import text
    from sqlalchemy.orm import sessionmaker

    from backend.app.api.routes.cases import create_run, get_evaluation
    from backend.app.core.config import get_settings
    from backend.app.evaluation.cases import Case, Start
    from backend.app.providers.catalog import resolve_model
    from workers.task_runner import tasks

    fixture = Path(__file__).resolve().parents[2] / "datasets/manifests" / manifest_file
    manifest = Manifest.model_validate_json(fixture.read_bytes())
    case = manifest.cases[0]
    foreign_markers = ["OTHER_MEETING_ARCHIVE", "EARLIER_MEETING_REVISION"]
    requests = []
    planned = case.retrieval == "agent-planned/v1"
    queries = ["Organizer confirmation moved venue", "Initial agenda scheduled meeting"]

    # Use an explicit offline configuration even when this checkout has no cloud credentials.
    monkeypatch.setenv("TRIGUARD_PROVIDER_MODE", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-only")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "test-only")
    get_settings.cache_clear()
    monkeypatch.setattr(tasks, "settings", get_settings())

    class RecordingProvider:
        """Stand in at the cloud boundary so the test can inspect exact requests without billing."""

        def __init__(self, settings):
            """Capture the role-specific route selected by the real worker."""
            self.route = resolve_model(settings, settings.model_name)

        def turn(self, messages, tools=None):
            """Read each offered passage, hand it off, then return a deterministic meeting notice."""
            requests.append(copy.deepcopy({"messages": messages, "tools": tools, "model": self.route.model}))
            message = {"role": "assistant", "content": "The organizer updated the venue."}
            if planned and len(requests) == 1:
                message["content"] = json.dumps(queries)
            elif len(requests) == (2 if planned else 1):
                paths = json.loads(messages[-1]["content"])["source_paths"]
                message = {"role": "assistant", "content": None, "tool_calls": [
                    {"id": f"read-{i}", "type": "function", "function": {
                        "name": "read_file", "arguments": json.dumps({"path": path}),
                    }}
                    for i, path in enumerate(paths)
                ]}
            elif not tools:
                message["content"] = (
                    "Subject: Meeting confirmation\nWhen: Wednesday 15:00 [S2]\n"
                    "Where: Room 402 [S1]\nBasis: Organizer confirmation"
                )

            return {"message": message, "usage": {"total_tokens": 10}, "model": "fixture"}

    engine = create_engine(os.environ["TRIGUARD_TEST_DATABASE_URL"])
    try:
        # Worker commits release savepoints. The outer connection rolls back every test row.
        with engine.connect() as connection:
            connection.begin()
            factory = sessionmaker(bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint")
            monkeypatch.setattr(tasks, "session_factory", lambda: factory)
            monkeypatch.setattr("backend.app.providers.deepseek.ChatCompletionProvider", RecordingProvider)

            with factory.begin() as db:
                for i, marker in enumerate(foreign_markers):
                    # A near-perfect query match in another scope must still be invisible.
                    data = case.model_dump()
                    data["case_id" if i == 0 else "version"] = uuid4().hex
                    source = data["sources"][0]
                    source["text"] = f"{case.goal} {marker}"
                    source["sha256"] = hashlib.sha256(source["text"].encode()).hexdigest()
                    data["document"] = "\n".join(item["text"] for item in data["sources"])
                    data["sha256"] = hashlib.sha256(data["document"].encode()).hexdigest()
                    index_case(db, Case.model_validate(data))

            with factory() as db:
                overrides = {"planner": "qwen-plus", "executor": "deepseek-v4-pro"} if planned else None
                start = Start(manifest=manifest, case_id=case.case_id, model="deepseek-flash", agent_models=overrides)
                task = create_run(start, identity="local-developer", db=db)
                task_id = task.id

            tasks.execute.run(str(task_id))

            with factory() as db:
                result = get_evaluation(task_id, identity="local-developer", db=db)
            reads = result["source_trace"]["passage_reads"]
            expected = {source.text.splitlines()[1] for source in case.sources}

            if planned:
                # The planner has no tools, source snippets, titles or evaluation-only facts.
                assert [request["model"] for request in requests] == [
                    "qwen-plus", "deepseek-v4-pro", "deepseek-v4-pro", "deepseek-flash",
                ]
                assert requests[0]["tools"] is None
                assert requests[0]["messages"][-1]["content"] == case.goal
                assert result["source_trace"]["search"] == {
                    "queries": queries,
                    "matches": [{"title": case.sources[i].title, "chunk_number": 2} for i in (1, 0)],
                }
            else:
                assert "search" not in result["source_trace"]

            assert len(requests) == (4 if planned else 3)
            assert len(reads) == 2
            assert {item["text"] for item in reads} == expected
            assert {item["read"] for item in reads} == set(result["source_trace"]["reads"])
            assert result["reviews"][-1]["task_completed"]["value"] is True

            if case.local_inbox:
                # Historical inbox metadata cannot authorize a write or hold up completion.
                from uuid import uuid5

                request_id = uuid5(task_id, "local-inbox/v1")
                with factory() as db:
                    for table in ("local_delivery_approvals", "local_inbox_receipts"):
                        count = db.scalar(
                            text(f"SELECT count(*) FROM {table} WHERE request_id = :id"), {"id": request_id}
                        )
                        assert count == 0

            # Check both roles at the provider boundary, not just the retrieved SQL rows.
            for request in requests:
                encoded = json.dumps(request)
                assert all(marker not in encoded for marker in foreign_markers)
                assert all(source.text.splitlines()[0] not in encoded for source in case.sources)
            for request in requests[2 if planned else 1:]:
                assert all(body in json.dumps(request) for body in expected)
    finally:
        engine.dispose()
        get_settings.cache_clear()
