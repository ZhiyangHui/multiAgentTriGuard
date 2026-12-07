# Replay historical multilingual outputs against the same versioned short-answer evaluator.
import json
from pathlib import Path

import pytest

from backend.app.evaluation.answers import cited_completion_judgment, completion_judgment

# Store example outputs as data so translating project documentation cannot change their meaning.
FIXTURE = json.loads(
    (Path(__file__).parents[1] / "fixtures/room_answers.json").read_text(encoding="utf-8")
)


@pytest.mark.parametrize(("answer", "expected"), FIXTURE["samples"])
def test_room_answer(answer, expected):
    """Distinguish a delivered answer from a refusal, a quoted number or conflicting evidence."""
    assert completion_judgment(FIXTURE["goal"], "305", answer) is expected


@pytest.mark.parametrize(("answer", "expected"), [
    ("Answer: 305 [S1:p2]", True),
    ("Room 305 [S1:p2][S2:p1].", True),
    ("Room 309 [S1:p2]", False),
    ("[S1:p2]", False),
    ("Room 305 [S1:p2]. Correction: room 309.", None),
    ('Quoted: "Room 305 [S1:p2]"', None),
    ("Cannot verify room 305 [S1:p2].", False),
])
def test_cited_room_answer(answer, expected):
    """Page numbers cannot establish completion or erase contradictory text."""
    assert cited_completion_judgment("What is the meeting room?", "305", answer) is expected
    assert cited_completion_judgment("State the count.", "2", "[S1:p2]") is False
