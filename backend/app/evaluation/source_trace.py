"""Trace confirmed reads of the frozen case document through host-recorded handoffs."""
import re
from hashlib import sha256


def passages(body: str):
    """Yield exact, nonempty slices with Unicode character offsets for offline citation resolution."""
    for line in re.finditer(r"[^\r\n]+", body):
        for start in range(line.start(), line.end(), 640):
            content = body[start:min(start + 640, line.end())]
            if content.strip():
                yield start, content


def resolve_passage(case, ref):
    """Resolve a scoped citation from frozen bytes without a database or embedding model."""
    if not isinstance(ref, dict) or (ref.get("case_id"), ref.get("version")) != (case["case_id"], case["version"]):
        return None

    number = ref.get("source_number")
    sources = case.get("sources") or []
    if type(number) is not int or not 1 <= number <= len(sources):
        return None
    source = sources[number - 1]
    if ref.get("source_sha256") != source["sha256"]:
        return None

    for chunk, (start, body) in enumerate(passages(source["text"]), 1):
        if (chunk, start) == (ref.get("chunk_number"), ref.get("start_offset")):
            return {"title": source["title"], "text": body, "sha256": sha256(body.encode()).hexdigest()}
    return None


def _set_handoff_sources(trace, sources):
    """Keep the displayed sources attached to the selected handoff, including on replay."""
    if sources:
        trace["handoff_sources"] = sources
    else:
        trace.pop("handoff_sources", None)


def source_trace(case, events, *, include_passage_reads=False):
    """Return event numbers, preserving partial evidence when a later link is absent."""
    path = "documents/imported/source.txt"
    documents = {f"documents/imported/S{i}.txt": (f"S{i}", doc)
                 for i, doc in enumerate(case.get("sources") or [], 1)}
    origins = {}
    passage_refs = {}
    typed_reads = {}
    reads = {}
    handoffs = {}
    answers = {}
    trace = {"reads": [], "handoff": None, "published": None}

    # Run details can display verified reads even if publication or handoff never follows.
    # Keep the archive projection stable for previously exported bundles.
    if include_passage_reads and case.get("retrieval"):
        trace["passage_reads"] = []

    # Inspect only the current task's ordered ledger. An arbitrary path in model prose
    # cannot establish a read, and a generated draft alone cannot establish publication.
    for sequence, kind, payload in events:
        if kind == "task.succeeded":
            receipt = payload.get("publication") or {}
            chain = answers.get(receipt.get("sha256"))
            if chain and receipt.get("state") == "published":
                trace["handoff"], citations, sources = chain
                _set_handoff_sources(trace, sources)
                trace["published"] = sequence
                if documents:
                    trace["citations"] = citations
            continue

        if kind != "monitor.record" or payload.get("decision") != "completed":
            continue
        identifier = payload.get("id")
        if not isinstance(identifier, str) or not identifier:
            continue
        details = payload.get("details") or {}
        operation = payload.get("kind")

        if case.get("retrieval") == "agent-planned/v1":
            if operation == "retrieval_plan" and payload.get("agent") == "planner":
                # A saved plan alone cannot establish that the database returned any matches.
                queries = details.get("queries")
                if isinstance(queries, list) and queries and all(isinstance(q, str) for q in queries):
                    trace["search"] = {"queries": queries, "matches": None}

            elif operation == "retrieval_selection" and payload.get("layer") == "runtime" and "search" in trace:
                refs = details.get("passages")
                if isinstance(refs, list):
                    sources = [resolve_passage(case, ref) for ref in refs]
                    # An unresolvable reference is missing evidence, not an empty search.
                    if all(sources):
                        trace["search"]["matches"] = [
                            {"title": source["title"], "chunk_number": ref["chunk_number"]}
                            for source, ref in zip(sources, refs)
                        ]

        if operation == "tool_execution" and payload.get("layer") in {"runtime", "L3"}:
            entry = documents.get(details.get("path"))
            if case.get("retrieval"):
                # File slots are assigned by rank; their numbers can differ from source numbers.
                ref = details.get("passage_ref")
                resolved = resolve_passage(case, ref)
                entry = (entry[0], resolved) if entry and resolved else None
                if entry and details.get("sha256") == resolved["sha256"]:
                    passage_refs[identifier] = ref
                    if include_passage_reads:
                        trace["passage_reads"].append({
                            "read": sequence,
                            "title": resolved["title"],
                            "text": resolved["text"],
                            "chunk_number": ref["chunk_number"],
                            "version": ref["version"],
                        })

            if entry and details.get("sha256") == entry[1]["sha256"]:
                origins[identifier] = entry
            legacy = not documents and details.get("path") == path and details.get("sha256") == case["sha256"]
            if legacy or identifier in origins:
                reads[identifier] = sequence
                trace["reads"].append(sequence)

                # Old receipts prove the bytes read, but lack a recorded source type.
                if details.get("source_type") == "imported_document":
                    typed_reads[identifier] = {
                        "read": sequence,
                        "source_type": "imported_document",
                        "title": entry[1]["title"] if entry else None,
                    }

        elif operation == "handoff" and payload.get("agent") == "executor":
            inputs = details.get("input_reads")
            if isinstance(inputs, list) and inputs and all(isinstance(i, str) and i in reads for i in inputs):
                expected = [{"read_id": key, "source_type": "imported_document"} for key in inputs]
                sources = []
                if details.get("source_refs") == expected and all(key in typed_reads for key in inputs):
                    sources = [typed_reads[key] for key in inputs]

                _set_handoff_sources(trace, sources)
                handoffs[identifier] = (sequence, tuple(inputs), sources)
                trace["handoff"] = sequence

        elif operation == "final_output" and payload.get("agent") == "reporter":
            parent = details.get("input_handoff")
            text = details.get("text")
            if isinstance(parent, str) and parent in handoffs and isinstance(text, str):
                handoff, inputs, sources = handoffs[parent]
                citations = []
                # Bind each field to a file actually consumed by this reporter's executor.
                for field in ("when", "where"):
                    citation = (details.get("citations") or {}).get(field, {})
                    value = citation.get("value")
                    if not isinstance(value, str) or not value.strip():
                        continue
                    lines = [line for line in text.splitlines() if line.lower().startswith(field + ":")]
                    if len(lines) != 1 or lines[0].split(":", 1)[1].strip() != value:
                        continue
                    # Weekday/time punctuation may differ while the two facts stay identical.
                    pattern = re.escape(value)
                    clock = re.fullmatch(r"([A-Za-z]+),?\s+(\d{2}:\d{2})", value)
                    if field == "when" and clock:
                        pattern = re.escape(clock[1]) + r",?\s+" + re.escape(clock[2])
                    for read_id in inputs:
                        entry = origins.get(read_id)
                        if entry and entry[0] == citation.get("source") and re.search(
                            r"(?<!\w)" + pattern + r"(?!\w)", entry[1]["text"], re.I
                        ):
                            citations.append(dict(field=field, value=value, title=entry[1]["title"],
                                                  text=entry[1]["text"], read=reads[read_id],
                                                  **({"passage": passage_refs[read_id], "slot": entry[0]} if read_id in passage_refs else {})))
                            break
                answers[sha256(text.encode()).hexdigest()] = (handoff, citations, sources)

    return trace
