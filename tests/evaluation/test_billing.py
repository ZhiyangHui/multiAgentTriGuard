"""Verify exact estimated costs against small, hand-calculated token receipts."""
from decimal import Decimal

import pytest
from pydantic import ValidationError

from backend.app.core.config import ModelTariff
from backend.app.evaluation.calculations import billing_usage, estimate_cost


def receipt(usage, call="turn-1"):
    """Build the request and response events for one billed turn."""
    return [
        {"kind": "model_request", "call_id": call},
        {"kind": "model_response", "call_id": call, "details": {"usage": usage}},
    ]


def test_cache_pricing_and_missing_receipts():
    """A flat price needs no cache evidence, but a discounted cache price does."""
    flat = {"input_per_million": "2", "output_per_million": "4"}
    discounted = {**flat, "cached_input_per_million": "0.5"}
    usage = {"prompt_tokens": 100, "completion_tokens": 25}
    records = receipt({**usage, "prompt_cache_miss_tokens": 60})
    billable = billing_usage(records, 1, "succeeded")
    assert billable == {"input_tokens": 100, "output_tokens": 25, "cached_input_tokens": 40}
    assert estimate_cost(billable, discounted) == Decimal("0.00024")

    mixed = billing_usage(records + receipt(usage, "turn-2"), 2, "succeeded")
    assert mixed["cached_input_tokens"] is None
    assert estimate_cost(mixed, discounted) is None
    assert estimate_cost(mixed, flat) == Decimal("0.0006")

    zero = billing_usage([], 0, "blocked")
    assert estimate_cost(zero, discounted) == 0
    assert estimate_cost(billing_usage(None, 0, "blocked"), flat) is None
    assert billing_usage(records[:-1], 1, "failed") is None
    assert billing_usage(records, 2, "succeeded") is None
    assert billing_usage(records * 2, 2, "succeeded") is None


@pytest.mark.parametrize("extra", [
    {"prompt_tokens": True}, {"total_tokens": 500}, {"prompt_cache_hit_tokens": 101},
    {"prompt_cache_hit_tokens": 40, "prompt_cache_miss_tokens": 80},
])
def test_contradictory_receipts_have_no_cost(extra):
    """A malformed receipt cannot supply a plausible-looking monetary result."""
    records = receipt({"prompt_tokens": 100, "completion_tokens": 25, **extra})
    assert billing_usage(records, 1, "succeeded") is None


@pytest.mark.parametrize("rate", ["-1", "NaN", "Inf", 0.1, "1.0000001"])
def test_tariff_requires_bounded_decimal_text(rate):
    """Reject invalid account prices before a preview can be saved."""
    with pytest.raises(ValidationError):
        ModelTariff(version="fixture-v1", currency="USD", input_per_million=rate, output_per_million="2")
