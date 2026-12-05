"""Identify an imported case using the same UTF-8 bytes during admission and offline replay."""
import hashlib
import json


def canonical_digest(value):
    """Hash JSON independently of key order, indentation and the machine's locale."""
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _frozen_case(case):
    """Omit optional top-level case fields just as the importer did when hashing the revision."""
    return {key: value for key, value in case.items() if value is not None}


def binding_receipt(payload):
    """Project a stored case.bound event without duplicating the document for every repeat."""
    case = payload.get("case") or {}
    return {
        "manifest_id": payload.get("manifest_id"),
        "manifest_version": payload.get("version"),
        "manifest_sha256": payload.get("manifest_sha256"),
        "case_id": case.get("case_id"),
        "case_version": case.get("version"),
        "case_sha256": canonical_digest(_frozen_case(case)) if case else None,
    }


def expected_bindings(manifest, plan):
    """Check source bytes and resolve the case revision planned for each numbered slot."""
    if (manifest["manifest_id"], manifest["version"]) != (plan["manifest_id"], plan["manifest_version"]):
        raise ValueError("Manifest revision differs from the frozen plan")

    # The API renders optional fields as null; the original import omitted them.
    # Preserve case order and every character of the documents, goals and criteria.
    cases = [_frozen_case(case) for case in manifest["cases"]]
    manifest_hash = canonical_digest({**manifest, "cases": cases})
    receipts = {}
    for case in cases:
        case_id = case["case_id"]
        if case_id in receipts:
            raise ValueError(f"Duplicate case in manifest: {case_id}")

        sources = case.get("sources") or []
        for source in sources:
            if hashlib.sha256(source["text"].encode("utf-8")).hexdigest() != source["sha256"]:
                raise ValueError(f"Source checksum mismatch in case {case_id}")

        document = case["document"]
        if sources and document != "\n".join(source["text"] for source in sources):
            raise ValueError(f"Source order differs from the document in case {case_id}")
        if hashlib.sha256(document.encode("utf-8")).hexdigest() != case["sha256"]:
            raise ValueError(f"Document checksum mismatch in case {case_id}")

        # Hash each case once, even if a plan repeats it under several configurations.
        receipts[case_id] = binding_receipt({
            "manifest_id": manifest["manifest_id"], "version": manifest["version"],
            "manifest_sha256": manifest_hash, "case": case,
        })

    by_slot = {}
    for slot in plan["slots"]:
        number = slot["number"]
        receipt = receipts.get(slot["case_id"])
        if number in by_slot or receipt is None or receipt["case_version"] != slot["case_version"]:
            raise ValueError(f"Planned case revision cannot be resolved for slot {number}")
        by_slot[number] = receipt

    return by_slot
