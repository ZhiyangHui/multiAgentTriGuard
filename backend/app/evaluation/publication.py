"""Bind the final answer exposed by the task API to its committing host event."""

from hashlib import sha256


def make_receipt(status, text):
    """Describe only the public final-answer field, never a private candidate or browser read."""
    if status in {"failed", "cancelled"}:
        if text is not None:
            raise ValueError("A stopped run cannot commit a public final answer")
        return {"state": "not_published"}

    if status == "blocked":
        if text is not None:
            raise ValueError("A withheld final answer must not contain public text")
        return {"state": "withheld"}

    if status == "succeeded" and isinstance(text, str):
        return {"state": "published", "sha256": sha256(text.encode("utf-8")).hexdigest()}

    return None


def read_receipt(payload, status, text, task_id, sequence):
    """Validate a recorded decision against the exact answer. Absence is historical unknown."""
    receipt = (payload or {}).get("publication")
    if receipt is None:
        return None

    if receipt != make_receipt(status, text):
        raise ValueError("Final answer differs from the publication record")

    return {**receipt, "ref": f"{task_id}:{sequence}"}
