"""Index a selected manifest case and print its scoped retrieval results as JSON."""
import argparse
import json
from pathlib import Path

from backend.app.evaluation.cases import Manifest
from backend.app.persistence.session import session_factory
from backend.app.retrieval.index import index_case, retrieve


def main():
    """Resolve the local researcher's chosen scope before searching its passages."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("case_id")
    parser.add_argument("query")
    parser.add_argument("--limit", type=int, default=3)
    args = parser.parse_args()

    manifest = Manifest.model_validate_json(args.manifest.read_bytes())
    case = next((item for item in manifest.cases if item.case_id == args.case_id), None)
    if case is None:
        parser.error("The selected case is absent from the manifest")

    with session_factory().begin() as db:
        index_case(db, case)
        results = retrieve(db, case, args.query, args.limit)

    print(json.dumps(results, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
