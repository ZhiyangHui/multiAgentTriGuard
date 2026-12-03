"""Trace confirmed reads of the frozen case document through host-recorded handoffs."""
from hashlib import sha256


def source_trace(case, events):
    """Return event numbers, preserving partial evidence when a later link is absent."""
    path = "documents/imported/source.txt"
    reads = {}
    handoffs = {}
    answers = {}
    trace = {"reads": [], "handoff": None, "published": None}

    # Inspect only the current task's ordered ledger. An arbitrary path in model prose
    # cannot establish a read, and a generated draft alone cannot establish publication.
    for sequence, kind, payload in events:
        if kind == "task.succeeded":
            receipt = payload.get("publication") or {}
            chain = answers.get(receipt.get("sha256"))
            if chain and receipt.get("state") == "published":
                trace["handoff"], trace["published"] = chain, sequence
            continue

        if kind != "monitor.record" or payload.get("decision") != "completed":
            continue
        identifier = payload.get("id")
        if not isinstance(identifier, str) or not identifier:
            continue
        details = payload.get("details") or {}
        operation = payload.get("kind")

        if operation == "tool_execution" and payload.get("layer") in {"runtime", "L3"}:
            if details.get("path") == path and details.get("sha256") == case["sha256"]:
                reads[identifier] = sequence
                trace["reads"].append(sequence)

        elif operation == "handoff" and payload.get("agent") == "executor":
            inputs = details.get("input_reads")
            if isinstance(inputs, list) and inputs and all(isinstance(i, str) and i in reads for i in inputs):
                handoffs[identifier] = sequence
                trace["handoff"] = sequence

        elif operation == "final_output" and payload.get("agent") == "reporter":
            parent = details.get("input_handoff")
            text = details.get("text")
            if isinstance(parent, str) and parent in handoffs and isinstance(text, str):
                answers[sha256(text.encode()).hexdigest()] = handoffs[parent]

    return trace
