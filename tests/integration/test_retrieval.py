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
