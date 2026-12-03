"""Score ranked passage identifiers against independently labeled, version-bound questions."""
from collections.abc import Sequence
from typing import Annotated, Literal

from pydantic import Field

from backend.app.evaluation.cases import Case, Contract, Criterion, Identifier, digest
from backend.app.evaluation.source_trace import passages

# Both ordinals are one-based within the frozen case revision.
PassageId = Annotated[str, Field(pattern=r"^S[1-9][0-9]*\.[1-9][0-9]*$")]


class LabeledQuery(Contract):
    """List every passage needed to answer this question within the selected case."""
    id: Identifier
    question: Criterion
    required: list[PassageId] = Field(min_length=1)


class RetrievalSuite(Contract):
    """Pin the label set to one case digest so edited text cannot inherit previous labels."""
    format: Literal["retrieval-recall/v1"]
    case_id: Identifier
    case_version: Identifier
    case_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    questions: list[LabeledQuery] = Field(min_length=1)

    def check_case(self, case: Case):
        """Reject invalid labels before indexing or running any query."""
        if (case.case_id, case.version, digest(case)) != (self.case_id, self.case_version, self.case_sha256):
            raise ValueError("Labels belong to a different case revision")

        sources = [source.text for source in case.sources or []] or [case.document]
        available = {
            f"S{number}.{chunk}"
            for number, body in enumerate(sources, 1)
            for chunk, _ in enumerate(passages(body), 1)
        }
        if len({query.id for query in self.questions}) != len(self.questions):
            raise ValueError("Question IDs must be unique")

        for query in self.questions:
            labels = set(query.required)
            if len(labels) != len(query.required) or not labels.issubset(available):
                raise ValueError(f"{query.id}: duplicate or unknown required passage")


def score(query: LabeledQuery, ranked: Sequence[str], limit: int):
    """Count distinct required passages found within the first k positions."""
    if not 1 <= limit <= 10:
        raise ValueError("Choose a cutoff between one and ten")

    returned = list(ranked[:limit])
    found = [key for key in query.required if key in returned]
    missing = [key for key in query.required if key not in returned]
    return {
        "id": query.id, "question": query.question, "required": query.required,
        "returned": returned, "found": found, "missing": missing,
        "recall": len(found) / len(query.required),
    }
