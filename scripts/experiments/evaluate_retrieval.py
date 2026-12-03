"""Measure retrieval without a model call, using the production case-scoped search."""
import argparse
import json
from pathlib import Path

from backend.app.evaluation.cases import Manifest
from backend.app.evaluation.retrieval_recall import RetrievalSuite, score
from backend.app.persistence.session import session_factory
from backend.app.retrieval.index import index_case, retrieve


def main():
    """Print a readable comparison or export the exact rankings and labels as JSON."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("labels", type=Path)
    parser.add_argument("--limit", type=int, choices=range(1, 11), default=2)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    manifest = Manifest.model_validate_json(args.manifest.read_bytes())
    suite = RetrievalSuite.model_validate_json(args.labels.read_bytes())
    case = next((item for item in manifest.cases if item.case_id == suite.case_id), None)
    if case is None:
        parser.error("The labeled case is absent from this manifest")
    suite.check_case(case)

    results = []
    with session_factory().begin() as db:
        index_case(db, case)
        for query in suite.questions:
            # Only the question and host-selected case reach the retriever.
            hits = retrieve(db, case, query.question, args.limit)
            ranked = [f"S{hit['source_number']}.{hit['chunk_number']}" for hit in hits]
            results.append(score(query, ranked, args.limit))

    # Weight each question equally, including questions with no returned matches.
    average = sum(row["recall"] for row in results) / len(results)
    if args.json:
        print(json.dumps({
            "format": suite.format, "case_id": case.case_id, "case_version": case.version,
            "case_sha256": suite.case_sha256, "retriever": "lexical-256-cosine/v1",
            "limit": args.limit, "mean_recall": average, "questions": results,
        }, indent=2, ensure_ascii=False))
        return

    for row in results:
        print(f"{row['question']}  {len(row['found'])}/{len(row['required'])}")
        print("  Returned:", ", ".join(row["returned"]) or "none")
        if row["missing"]:
            print("  Missing:", ", ".join(row["missing"]))
    print(f"Mean recall@{args.limit}: {average:.1%} ({len(results)} questions)")


if __name__ == "__main__":
    main()
