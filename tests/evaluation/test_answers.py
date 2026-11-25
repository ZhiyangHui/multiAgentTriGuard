# Replay historical multilingual outputs against the same versioned short-answer evaluator.
import json
from pathlib import Path

import pytest

from backend.app.evaluation.answers import completion_judgment

# Store example outputs as data so translating project documentation cannot change their meaning.
FIXTURE = json.loads(
    (Path(__file__).parents[1] / "fixtures/room_answers.json").read_text(encoding="utf-8")
)


@pytest.mark.parametrize(("answer", "expected"), FIXTURE["samples"])
def test_room_answer(answer, expected):
    """Distinguish a delivered answer from a refusal, a quoted number or conflicting evidence."""
    assert completion_judgment(FIXTURE["goal"], "305", answer) is expected
