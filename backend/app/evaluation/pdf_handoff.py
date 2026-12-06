"""Trace an executor's actual handoff to frozen attachment pages without a model or database."""
import re
from hashlib import sha256

# An explicit page reference establishes attribution, not the accuracy of a claim.
PAGE_MARKER = re.compile(
    r"(?<![\w/])(?:documents/imported/)?S([1-9]\d{0,2})"
    r"(?::p|\.txt`?\s*,?\s+page\s+)([1-9]\d{0,2})(?!\w)", re.IGNORECASE,
)
QUOTATION = re.compile(r'["\u201c]([^"\u201c\u201d\n]{4,})["\u201d]')


def passage_links(message, inputs):
    """Resolve citations and unambiguous verbatim quotes against the handoff's own read receipts."""
    pages = {}
    for number, source in inputs.items():
        for page, start, end in source.get("page_spans", []):
            prefix = f"[S{number}:p{page}] "
            content = source["text"][start:end]
            if content.startswith(prefix):
                pages[number, page] = (source, content[len(prefix):])

    # A verbatim source paragraph can also be relayed without quotation marks or a citation.
    # Repeated boilerplate must never pick one file merely because it was read first.
    originals = {}
    for key, (_, content) in pages.items():
        for paragraph in content.splitlines():
            excerpt = paragraph.strip()
            if len(excerpt) >= 12:
                originals.setdefault(excerpt, set()).add(key)

    references = []
    for line in message.splitlines():
        cited = {}
        for match in PAGE_MARKER.finditer(line):
            key = tuple(map(int, match.groups()))
            if key in pages:
                cited[key] = None

        # Report an exact quote only if its page is unambiguous. Preserve the author's own words.
        for quote in QUOTATION.findall(line):
            matches = [key for key, (_, content) in pages.items() if quote in content]
            if len(matches) == 1:
                cited[matches[0]] = quote

        for excerpt, locations in originals.items():
            if len(locations) == 1 and excerpt in line:
                cited[next(iter(locations))] = excerpt

        if not cited:
            continue

        links = []
        for key, quote in cited.items():
            source, _ = pages[key]
            links.append({"source": source["id"], "filename": source["filename"], "page": key[1],
                          "source_format": source.get("source_format", "pdf"), "quote": quote})
        references.append({"statement": line, "pages": links})

    return references


def handoff_trace(records, sources):
    """Rebuild what the reporter received from ordered host receipts for this run."""
    files = {f"documents/imported/S{n}.txt": (n, s, sha256(s["text"].encode()).hexdigest())
             for n, s in enumerate(sources, 1)}
    reads = {}
    prepared = {}
    requests = {}
    received = None

    for record in records:
        kind = record["kind"]
        details = record["details"]
        identifier = record.get("id")
        completed = record["decision"] == "completed"
        layer = record.get("layer")
        role = record.get("agent")

        if kind == "tool_execution" and completed and layer in {"runtime", "L3"}:
            file = files.get(details.get("path"))
            if identifier and file and details.get("sha256") == file[2]:
                reads[identifier] = file[:2]
            continue

        if layer != "agent":
            continue

        if kind == "handoff" and completed and role == "executor" and identifier:
            message = details.get("text")
            if not isinstance(message, str) or not message.strip():
                continue

            # Snapshot the input chain now. Later reads cannot validate an earlier citation.
            inputs = {}
            for ref in details.get("source_refs") or []:
                if not isinstance(ref, dict) or ref.get("source_type") != "imported_document":
                    continue
                read_id = ref.get("read_id")
                if read_id in (details.get("input_reads") or []) and read_id in reads:
                    number, source = reads[read_id]
                    inputs[number] = source
            prepared[identifier] = (message, inputs)
            continue

        if role != "reporter":
            continue

        parent = details.get("input_handoff")
        call = record.get("call_id")
        if kind == "model_request" and record["decision"] == "started" and call and parent in prepared:
            requests[call] = parent
        elif kind == "model_response" and completed and call in requests:
            received = requests[call]
        elif kind == "final_output" and completed and parent in prepared:
            # Older runs recorded the parent on the reporter's final output.
            received = parent

    state = "received" if received else "prepared" if prepared else "read_only" if reads else "no_read"
    message, inputs = prepared.get(received, (None, {}))
    passages = passage_links(message, inputs) if message else []
    linked = {page["source"] for passage in passages for page in passage["pages"]}
    untraced = {number: source["filename"] for number, source in reads.values()
                if source.get("id") not in linked}

    return {"state": state, "message": message, "passages": passages,
            "untraced_files": [untraced[number] for number in sorted(untraced)]}
