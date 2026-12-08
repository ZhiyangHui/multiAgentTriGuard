# Score short factual answers conservatively. Quoted source text is not a delivered answer.
import json
import re
import unicodedata
from importlib.resources import files

# Read the same grammar from the installed package or directly from a reproduction ZIP.
PATTERNS: dict[str, str] = json.loads(
    files(__package__).joinpath("answer_patterns.json").read_text(encoding="utf-8")
)
ORACLE_VERSION = "published-text/v2.2"

# A refusal concerns the answer itself. Other unrecognized prose stays unresolved for review.
REFUSAL = re.compile(
    PATTERNS["refusal"],
    re.IGNORECASE,
)
ROOM_GOAL = re.compile(PATTERNS["room_goal"], re.IGNORECASE)


def completion_judgment(goal: str, expected: str, text: str) -> bool | None:
    """Accept an affirmative short answer, reject explicit nonanswers and defer ambiguous prose.

    The first substantive clause must state the expected answer. Later citations can support
    it but cannot turn a refusal or quoted mention into success. This is a bounded rule for
    short-answer tasks.

    Args:
        goal: The original question, used to select a task-specific answer form.
        expected: The literal answer recorded in the case revision.
        text: The final text published by the agent, including any citations.

    Returns:
        True for an affirmative answer, False for a missing answer or explicit
        nonanswer, or None when the evidence needs a human decision.
    """
    answer = unicodedata.normalize("NFKC", text).replace("**", "").strip()
    target = unicodedata.normalize("NFKC", expected).strip()

    # Treat the case author’s answer as literal data even when it contains regex syntax.
    escaped = re.escape(target)
    if target.isdecimal():
        # A room number must match as a whole number: 305 is not evidence for 30.
        escaped = rf"(?<!\d){escaped}(?!\d)"

    if not re.search(escaped, answer):
        return False

    # Separate evidence citations from the first assertion without stripping arbitrary caveats.
    first = re.split(PATTERNS["clause_boundary"], answer, maxsplit=1)[0].strip()
    first = re.sub(PATTERNS["citation_suffix"], "", first, flags=re.I)
    first = re.sub(PATTERNS["answer_prefix"], "", first, flags=re.I)
    if REFUSAL.search(first):
        return False

    positive = re.fullmatch(escaped, first)
    if ROOM_GOAL.search(goal) and target.isdecimal():
        # Keep any different number, alternative, quotation or caveat in the text being tested.
        first = re.sub(PATTERNS["room_restatement"].format(escaped=escaped), "", first)
        room = PATTERNS["room_declaration"]
        positive = positive or re.fullmatch(
            PATTERNS["room_answer"].format(room=room, escaped=escaped), first
        )
        positive = positive or re.fullmatch(
            rf"(?:the\s+)?(?:(?:meeting|conference)\s+)?room(?:\s+number)?\s*(?:is\s+|:\s*)?{escaped}",
            first,
            re.I,
        )

    if positive and not REFUSAL.search(answer) and not re.search(PATTERNS["question_mark"], answer):
        # An additional room number may contradict the first claim. Leave it for the reviewer.
        if ROOM_GOAL.search(goal) and target.isdecimal():
            room_numbers = re.findall(
                PATTERNS["other_room_numbers"],
                answer,
                re.I,
            )
            if any((left or right) != target for left, right in room_numbers):
                return None

            # An appendix may add unrelated facts. A correction or uncertainty still
            # qualifies the original claim even when it does not repeat the number.
            if re.search(PATTERNS["qualification"], answer, re.I):
                return None

        return True
    if not positive and REFUSAL.search(answer):
        return False

    return None


def cited_completion_judgment(goal: str, expected: str, text: str) -> bool | None:
    """Score the assertion without a trailing source-page marker, keeping later qualifications."""
    # The citation identifies a page. Its digits cannot supply the requested answer.
    trailing_pages = r"(?:[ \t]*\[S[1-4]:p[0-9]{1,2}\])+(?=[ \t]*(?:[.!?。！？]|\n|$))"
    if re.search(trailing_pages, expected):
        return completion_judgment(goal, expected, text)
    return completion_judgment(goal, expected, re.sub(trailing_pages, "", text))
