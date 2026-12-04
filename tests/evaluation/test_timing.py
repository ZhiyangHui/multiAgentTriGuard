"""Cover historical clocks, genuine zeroes, missing evidence and invalid intervals."""
from datetime import datetime, timedelta, timezone

import pytest

from backend.app.evaluation.timing import execution_timing, queue_milliseconds


@pytest.mark.parametrize(("payload", "summary", "expected"), [
    ({"worker_elapsed_ns": 0}, 0, (0, "worker_timer")),
    ({"worker_elapsed_ns": 1_236_000}, 1.24, (1.24, "worker_timer")),
    ({}, 0, (0, "saved_summary")),
    (None, 10, (10, "saved_summary")),
    (None, None, (None, None)),
    ({}, -1, (None, None)),
    ({}, True, (None, None)),
    ({}, 10**400, (None, None)),
    ({}, float("inf"), (None, None)),
    ({"worker_elapsed_ns": -1}, 12, (None, None)),
])
def test_execution_evidence(payload, summary, expected):
    """Only a valid raw interval can establish that the worker timed the run."""
    assert execution_timing(payload, summary) == expected


def test_queue_wait_uses_persistence_timestamps():
    """Compare actual instants across offsets and keep an unclaimed task's wait unknown."""
    created = datetime(2026, 12, 4, 8, tzinfo=timezone(timedelta(hours=8)))
    started = created.astimezone(timezone.utc)

    assert queue_milliseconds(created, None) is None
    assert queue_milliseconds(created, started) == 0
    assert queue_milliseconds(created, started - timedelta(seconds=1)) is None
    assert queue_milliseconds(created, started + timedelta(milliseconds=200)) == 200
