"""Check offline input verification with the versioned two-source meeting manifest."""
import json
from hashlib import sha256
from pathlib import Path

import pytest

from backend.app.evaluation.case_revisions import expected_bindings
from backend.app.evaluation.cases import Manifest


@pytest.fixture
def meeting_inputs():
    """Render a real manifest as the report API does, including absent optional fields."""
    filename = Path(__file__).resolve().parents[2] / "datasets/manifests/meeting-change-two-sources.json"
    manifest = Manifest.model_validate_json(filename.read_text()).model_dump(mode="json")
    slots = [
        {"number": index, "case_id": case["case_id"], "case_version": case["version"]}
        for index, case in enumerate(manifest["cases"], start=1)
    ]
    plan = {"manifest_id": manifest["manifest_id"], "manifest_version": manifest["version"], "slots": slots}
    return manifest, plan


def test_offline_revision_matches_the_original_import(meeting_inputs):
    """Formatting and optional nulls must preserve the existing manifest fingerprint."""
    manifest, plan = meeting_inputs
    receipt = expected_bindings(manifest, plan)[1]
    assert receipt["manifest_sha256"] == "a9e3bd3aece08f2ff12be544ee4c45c0a8ff637384a994a887ab799e246f2efc"

    reformatted = json.loads(json.dumps(manifest, sort_keys=True, indent=4))
    assert expected_bindings(reformatted, plan)[1] == receipt


@pytest.mark.parametrize(("change", "error"), [
    ("document", "Document checksum mismatch"),
    ("source", "Source checksum mismatch"),
    ("order", "Source order differs"),
    ("case-version", "Planned case revision"),
    ("manifest-version", "Manifest revision differs"),
    ("duplicate-case", "Duplicate case"),
])
def test_invalid_inputs_are_detected_before_any_run_starts(meeting_inputs, change, error):
    """Validate the schedule and actual bytes even when there are no admitted tasks yet."""
    manifest, plan = meeting_inputs
    case = manifest["cases"][0]

    if change == "document":
        case["sha256"] = sha256((case["document"] + "\n").encode()).hexdigest()
    elif change == "source":
        case["sources"][1]["text"] += " "
    elif change == "order":
        case["sources"].reverse()
    elif change == "case-version":
        plan["slots"][0]["case_version"] = "other"
    elif change == "manifest-version":
        plan["manifest_version"] = "other"
    else:
        manifest["cases"].append(case)

    with pytest.raises(ValueError, match=error):
        expected_bindings(manifest, plan)
