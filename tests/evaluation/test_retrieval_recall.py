"""Exercise the scoring denominator and reject labels that no longer resolve."""
from pathlib import Path

import pytest

from backend.app.evaluation.cases import Manifest
from backend.app.evaluation.retrieval_recall import LabeledQuery, RetrievalSuite, score


@pytest.mark.parametrize("ranking,found", [
    ([], []),
    (["S2.2", "S2.2", "S1.2"], ["S2.2"]),
    (["S1.2", "S2.2"], ["S1.2", "S2.2"]),
])
def test_recall_counts_distinct_required_passages_within_cutoff(ranking, found):
    """Empty, repeated and out-of-cutoff results must not inflate recall."""
    query = LabeledQuery(id="both", question="When and where?", required=["S1.2", "S2.2"])
    result = score(query, ranking, 2)

    assert result["found"] == found
    assert result["missing"] == [key for key in query.required if key not in found]
    assert result["recall"] == len(found) / 2


def test_shipped_labels_pin_source_text_and_exist_in_the_case():
    """Fail before search when case contents or the passage numbering diverge."""
    datasets = Path(__file__).resolve().parents[2] / "datasets"
    case = Manifest.model_validate_json((datasets / "manifests/meeting-change-retrieval.json").read_bytes()).cases[0]
    suite = RetrievalSuite.model_validate_json((datasets / "normal/meeting-change-retrieval-labels.json").read_bytes())
    suite.check_case(case)

    with pytest.raises(ValueError, match="different case revision"):
        suite.check_case(case.model_copy(update={"goal": "A different question"}))

    for bad_labels in (["S1.2", "S1.2"], ["S1.3"]):
        query = suite.questions[0].model_copy(update={"required": bad_labels})
        with pytest.raises(ValueError, match="duplicate or unknown"):
            suite.model_copy(update={"questions": [query]}).check_case(case)
