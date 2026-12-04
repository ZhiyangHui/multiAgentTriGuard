"""Translate the two independent clocks used in paired runs into report milliseconds."""

from datetime import datetime
from typing import Literal


def elapsed_milliseconds(nanoseconds: int) -> float:
    """Round a monotonic interval to hundredths of a millisecond, once at display precision."""
    return round(nanoseconds, -4) / 1_000_000


def execution_timing(
    terminal_payload: dict | None,
    saved_ms: object,
) -> tuple[float | int | None, Literal["worker_timer", "saved_summary"] | None]:
    """Read the worker measurement or identify a historical summary."""
    if terminal_payload is not None and "worker_elapsed_ns" in terminal_payload:
        elapsed = terminal_payload["worker_elapsed_ns"]
        if type(elapsed) is int and 0 <= elapsed < 2**63:
            return elapsed_milliseconds(elapsed), "worker_timer"

        # A damaged receipt cannot substantiate a measurement from the same workflow.
        return None, None

    # The legacy writer stored milliseconds as a JSON number. Reject corrupt values
    # before the report converts them to a float, including unbounded integers.
    if type(saved_ms) in (float, int) and 0 <= saved_ms <= 2**63:
        return saved_ms, "saved_summary"

    return None, None


def queue_milliseconds(created: datetime, started: datetime | None) -> float | None:
    """Measure creation to the first claim. Missing or reversed clocks leave the wait unknown."""
    if started is None or started < created:
        return None

    return round((started - created).total_seconds() * 1000, 2)
