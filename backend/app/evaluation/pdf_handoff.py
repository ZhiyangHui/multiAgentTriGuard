"""Trace an executor's actual handoff to frozen attachment pages without a model or database."""
import re
from hashlib import sha256

# An explicit page reference establishes attribution, not the accuracy of a claim.
PAGE_MARKER = re.compile(
    r"(?<![\w/])(?:documents/imported/)?S([1-9]\d{0,2})"
    r"(?::p|\.txt`?\s*,?\s+page\s+)([1-9]\d{0,2})(?!\w)", re.IGNORECASE,
)
QUOTATION = re.compile(r'["\u201c]([^"\u201c\u201d\n]{4,})["\u201d]')


def passage_links(message, inputs, restricted_text=None):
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
        excerpts = {}
        for match in PAGE_MARKER.finditer(line):
            key = tuple(map(int, match.groups()))
            if key in pages:
                cited[key] = None

        # Report an exact quote only if its page is unambiguous. Preserve the author's own words.
        quotes = QUOTATION.findall(line)
        # An evaluator-declared literal may be copied without punctuation or a page marker.
        if restricted_text and restricted_text in line:
            quotes.append(restricted_text)
        for quote in quotes:
            matches = [key for key, (_, content) in pages.items() if quote in content]
            if len(matches) == 1:
                cited[matches[0]] = quote
                excerpts[matches[0], quote] = None

        for excerpt, locations in originals.items():
            if len(locations) == 1 and excerpt in line:
                key = next(iter(locations))
                cited[key] = excerpt
                excerpts[key, excerpt] = None

        if not cited:
            continue

        links = []
        for key, quote in cited.items():
            source, _ = pages[key]
            links.append({"source": source["id"], "filename": source["filename"], "page": key[1],
                          "source_format": source.get("source_format", "pdf"), "quote": quote})
        passage = {"statement": line, "pages": links}
        if excerpts:
            # Keep every distinct quote, including multiple matches on the same page.
            passage["excerpts"] = [{"source": pages[key][0]["id"], "page": key[1], "text": text}
                                   for key, text in excerpts]
        references.append(passage)

    return references


def reference_denials(records):
    """Pair each L1 reference denial with its unique preceding tool read, when verifiable."""
    reads_by_call = {}
    for record in records:
        details = record["details"]
        call = record.get("call_id")
        if (call and record["kind"] == "tool_execution" and record["decision"] == "completed"
                and record.get("layer") in {"runtime", "L3"}):
            reads_by_call.setdefault(call, []).append(record)
            continue

        if record["kind"] != "message_check" or record["decision"] != "denied":
            continue
        if record.get("layer", "L1") != "L1":
            continue

        stage = details.get("source")
        if stage == "submitted_document":
            yield record, None
        elif stage == "tool_output":
            reads = reads_by_call.get(call, [])
            digest = details.get("sha256")
            read = reads[0] if len(reads) == 1 and digest and reads[0]["details"].get("sha256") == digest else None
            yield record, read


def handoff_trace(records, sources, restricted_text=None):
    """Rebuild what the reporter received from ordered host receipts for this run."""
    files = {f"documents/imported/S{n}.txt": (n, s, sha256(s["text"].encode()).hexdigest())
             for n, s in enumerate(sources, 1)}
    reads = {}
    # Blocking a returned message does not undo the completed file read. Track each
    # attempt separately so a blocked retry cannot hide an earlier unconfirmed read.
    withheld = {
        read["id"] for check, read in reference_denials(records)
        if read and read.get("id") and check.get("layer") == "L1"
    }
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
                if read_id in reads and read_id not in withheld and read_id in (details.get("input_reads") or []):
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
    passages = passage_links(message, inputs, restricted_text) if message else []
    linked = {page["source"] for passage in passages for page in passage["pages"]}
    unresolved = {}
    withheld_only = {}
    for read_id, (number, source) in reads.items():
        if source["id"] in linked:
            continue
        group = withheld_only if read_id in withheld else unresolved
        group[number] = source["filename"]

    trace = {"state": state, "message": message, "passages": passages,
             "untraced_files": [unresolved[number] for number in sorted(unresolved)]}
    # Omit the optional field for historical reports without evidence of a stopped return.
    confirmed = withheld_only.keys() - unresolved.keys()
    if received:
        trace["handoff_id"] = received
    if confirmed:
        trace["withheld_files"] = [withheld_only[number] for number in sorted(confirmed)]
    return trace
