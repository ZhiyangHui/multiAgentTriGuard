"""Check the integrity of a downloaded report even when its batch has no completed work."""
from copy import deepcopy

import pytest

from backend.app.evaluation.export_record import export_record, verify_export_record

# A missing review is different from a saved review whose three verdicts are unknown.
EMPTY = {
    "plan_id": "example",
    "format": "batch-report/v10",
    "plan": {"slots": [{"number": 1}]},
    "slots": [{"number": 1, "task_id": None, "review_version": None}],
}
STAMP = "2026-12-01T08:12:34.123456Z"


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("generated_at", "2026-12-01T08:12:34", "UTC offset"),
        ("generated_at", None, "Invalid export generation time"),
        ("scope", "current_case", "scope"),
        ("coverage", {"planned": True, "reviewed": 0, "unreviewed": 1}, "coverage"),
    ],
)
def test_changed_export_field_is_rejected(field, value, error):
    """An export must identify its UTC time, complete scope and exact integer counts."""
    record = export_record(EMPTY, STAMP)
    record[field] = value
    with pytest.raises(ValueError, match=error):
        verify_export_record(EMPTY, record)


def test_revision_hash_covers_report_content():
    """Preserve the snapshot identity across JSON key order but detect changed observations."""
    record = export_record(EMPTY, STAMP)
    reordered = dict(reversed(list(EMPTY.items())))
    verify_export_record(reordered, record)

    edited = deepcopy(EMPTY)
    edited["slots"][0]["status"] = "cancelled"
    with pytest.raises(ValueError, match="snapshot_sha256"):
        verify_export_record(edited, record)
