"""Run this script inside an extracted PDF reproduction archive."""
import hashlib
import json
from pathlib import Path


def verify(directory):
    """Check archived source identities and recompute the report independently."""
    from pdf_review import review

    evidence = json.loads((directory / "evidence.json").read_text())
    for number, source in enumerate(evidence["sources"], 1):
        extension = source.get("source_format", "pdf")
        if extension not in {"pdf", "docx", "md"}:
            raise ValueError("Unknown source format")
        body = (directory / f"sources/S{number}.{extension}").read_bytes()
        if hashlib.sha256(body).hexdigest() != source["sha256"]:
            raise ValueError("Source hash mismatch")
    if "peer" in evidence:
        if [s["sha256"] for s in evidence["peer"]["sources"]] != [s["sha256"] for s in evidence["sources"]]:
            raise ValueError("Paired runs do not use the same source PDFs")
    report = review(evidence)
    if report != json.loads((directory / "report.json").read_text()):
        raise ValueError("Archived report differs from recomputed findings")
    return report


if __name__ == "__main__":
    print(json.dumps(verify(Path(__file__).resolve().parent), indent=2))
