"""Describe model receipts in both the execution record and the downloadable batch report."""
from typing import Literal

from pydantic import Field

from backend.app.evaluation.cases import Contract


class CallReceipt(Contract):
    """Link the host's request ID to the usage the provider returned for that call."""

    call_id: str
    state: Literal["measured", "no_response", "no_usage"]
    tokens: int | None = Field(ge=0)


class ModelUsage(Contract):
    """Separate evidence for individual requests from the final token total for the run."""

    calls: list[CallReceipt]
    known_tokens: int | None = Field(ge=0)
    total_tokens: int | None = Field(ge=0)
