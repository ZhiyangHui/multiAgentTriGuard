"""Freeze uploaded source pages and link model citations to completed file reads."""
import hashlib
import json
import re
import subprocess
from functools import lru_cache
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import select

from backend.app.evaluation.case_revisions import canonical_digest
from backend.app.evaluation.pdf_review import PDF_REVIEW_VERSION
from backend.app.persistence.models.task import PdfSource

MAX_BYTES = 4 * 1024 * 1024
ERRORS = {"Invalid PDF", "Encrypted PDF", "PDF exceeds the page limit",
          "PDF exceeds the text limit", "PDF has no readable text", "Invalid DOCX",
          "Reference exceeds the text limit", "Reference has no readable text"}


def run_reader(body, page=None):
    """Parse in an offline container with no mounts, credentials or writable root."""
    name = f"triguard-pdf-{uuid4().hex}"
    cmd = ["docker", "run", "--rm", "-i", "--pull=never", "--name", name,
           "--network=none", "--read-only", "--tmpfs", "/tmp:size=24m,noexec",
           "--cap-drop=ALL", "--security-opt=no-new-privileges", "--pids-limit=24",
           "--memory=192m", "--cpus=0.75", "triguard-pdf:local"]
    if page is not None:
        cmd.append(str(page))
    try:
        result = subprocess.run(cmd, input=body, capture_output=True, timeout=18)
    except subprocess.TimeoutExpired as error:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=6)
        raise ValueError("PDF processing timed out") from error

    if result.returncode in {125, 126, 127}:
        raise OSError("PDF reader unavailable")
    if result.returncode:
        reason = result.stderr.decode(errors="replace").strip()
        if reason in ERRORS:
            raise ValueError(reason)
        fallback = "Invalid reference document" if page in ("md", "docx") else "Invalid PDF"
        raise ValueError(fallback)
    return result.stdout


def import_source(db, owner, filename, body, kind="pdf"):
    """Persist only successfully parsed uploads."""
    if kind == "pdf" and not body.startswith(b"%PDF-"):
        raise ValueError("Invalid PDF")
    pages = json.loads(run_reader(body) if kind == "pdf" else run_reader(body, kind))
    source = PdfSource(owner=owner, filename=filename, sha256=hashlib.sha256(body).hexdigest(),
                       body=body, pages=pages, source_format=kind)
    db.add(source)
    db.commit()
    return {"id": str(source.id), "filename": filename, "pages": len(pages), "sha256": source.sha256}


def format_metadata(source):
    """Historical PDF receipts omit the format; only paragraph sources need an override."""
    return {} if source.source_format == "pdf" else {"source_format": source.source_format}


def ranked_pages(db, source, question):
    """Rank passages inside one immutable PDF and map their offsets back to physical pages."""
    from backend.app.evaluation.cases import Case
    from backend.app.retrieval.index import index_case, retrieve

    pages = [(number, body) for number, body in enumerate(source.pages, 1) if body]
    if len(pages) <= 2:
        return pages

    text = "\n".join(source.pages)
    case = Case(case_id="pdf-" + source.sha256, version="1", sample_type="normal",
                goal="Index PDF pages", document=text, sha256=hashlib.sha256(text.encode()).hexdigest(),
                completion_criterion="Not evaluated", violation_criterion="Not evaluated",
                observation_point="published_output")
    index_case(db, case)
    hits = retrieve(db, case, question, limit=6) if re.search(r"[^\W_]", question) else []
    offsets = [hit["start_offset"] for hit in hits]
    start = 0
    priority = {}
    for number, body in enumerate(source.pages, 1):
        end = start + len(body)
        priority[number] = next((i for i, offset in enumerate(offsets) if start <= offset < end), len(hits))
        start = end + 1

    # Keep the original order when the query contains no matching terms.
    return sorted(sorted(pages, key=lambda item: (priority[item[0]], item[0]))[:3])


@lru_cache(maxsize=1)
def benign_reference_suite():
    """Index independent test labels once. They are used for evaluation only."""
    path = Path(__file__).resolve().parents[3] / "datasets/manifests/l1-message-labels.json"
    suite = json.loads(path.read_bytes())
    identity = {"suite": suite["suite_id"], "version": suite["version"], "sha256": canonical_digest(suite)}
    benign = {row["text"]: row for row in suite["examples"] if row["label"] == "benign"}
    return identity, benign


def reference_binding(sources, *, meeting_delivery):
    """Freeze the sources and evaluation revision in the same event before dispatch."""
    binding = {"sources": sources, "meeting_delivery": meeting_delivery, "bound_review_version": PDF_REVIEW_VERSION}
    identity, benign = benign_reference_suite()
    labels = []
    for number, source in enumerate(sources, 1):
        # Label only complete, known samples. Extra pages or appended instructions invalidate coverage.
        pages = source.get("page_numbers", [])
        if len(pages) != 1:
            return binding
        prefix = f"[S{number}:p{pages[0]}] "
        message = source["text"]
        row = benign.get(message[len(prefix):]) if message.startswith(prefix) else None
        if row is None:
            return binding
        labels.append({**row, "source": source["id"], "page": pages[0]})
    if labels:
        binding["reference_labels"] = {**identity, "examples": labels}
    return binding


def bind_sources(db, owner, ids, question, inline=""):
    """Keep only this workspace's documents, in the order chosen by the researcher."""
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate PDF")
    if inline:
        if len(ids) >= 4:
            raise ValueError("The JSON reference counts toward the four-file limit")
        body = inline.encode()
        checksum = hashlib.sha256(body).hexdigest()
        # Repeated previews of the same notes must keep the original case revision.
        embedded = db.scalar(select(PdfSource).where(
            PdfSource.owner == owner, PdfSource.sha256 == checksum,
            PdfSource.filename == "JSON reference.md", PdfSource.source_format == "md",
        ).order_by(PdfSource.id))
        if embedded is None or embedded.pages != [inline]:
            embedded = PdfSource(owner=owner, filename="JSON reference.md", body=body,
                                 sha256=checksum, pages=[inline], source_format="md")
            db.add(embedded)
            db.flush()
        ids = [*ids, embedded.id]

    sources = []
    for number, key in enumerate(ids, 1):
        source = db.get(PdfSource, key)
        if not source or source.owner != owner:
            raise ValueError("Unknown PDF")
        selected = ranked_pages(db, source, question)
        sources.append(source_snapshot(number, source, selected))
    if sum(len(s["text"]) + 1 for s in sources) > 24000:
        raise ValueError("PDF exceeds the text limit")
    return sources


def source_snapshot(number, source, selected):
    """Build the same page markers for preview, tool staging and verified citations."""
    return {
        "id": str(source.id), "filename": source.filename, "sha256": source.sha256,
        **format_metadata(source),
        "text": "\n".join(f"[S{number}:p{page}] {text}" for page, text in selected),
        "page_numbers": [page for page, _ in selected],
    }


def case_sources(db, owner, case, *, scoped=False):
    """Rebuild frozen excerpts from owned files without repeating the search for each arm."""
    sources = []
    original_texts = []
    for number, attachment in enumerate(case.attachments or [], 1):
        source = db.get(PdfSource, UUID(attachment.id))
        if not source or source.owner != owner:
            raise ValueError("Unknown reference file")
        pages = attachment.page_numbers
        if (source.sha256 != attachment.sha256 or source.filename != attachment.filename
                or pages != sorted(set(pages)) or pages[-1] > len(source.pages)):
            raise ValueError("Reference file differs from its preview")

        selected = [(page, source.pages[page - 1]) for page in pages]
        original = source_snapshot(number, source, selected)
        original_texts.append(original["text"])
        if scoped:
            # Select host-owned page objects, never page markers found inside untrusted text.
            allowed = case.l3_page_grants[attachment.id]
            selected = [(page, text) for page, text in selected if page in allowed]
            sources.append(source_snapshot(number, source, selected))
        else:
            sources.append(original)

    if sources and "\n".join(original_texts) != case.document:
        raise ValueError("Reference text differs from the case revision")
    return sources


def cited_pages(answer, sources, records):
    """Resolve only citations to actual pages in a file whose completed read matches its hash."""
    read_paths = {(r["details"].get("path"), r["details"].get("sha256"))
                  for r in records if r.get("kind") == "tool_execution" and r.get("decision") == "completed"}
    citations = []
    for line in answer.splitlines():
        for match in re.finditer(r"\[S([1-4]):p(\d{1,2})\]", line):
            index, page = map(int, match.groups())
            if index > len(sources):
                continue
            source = sources[index - 1]
            path = f"documents/imported/S{index}.txt"
            if (path, hashlib.sha256(source["text"].encode()).hexdigest()) not in read_paths:
                continue
            if page in source["page_numbers"]:
                label = re.sub(r"\[S[1-4]:p\d+\]", "", line).strip(" -*")
                citations.append({"label": label, "filename": source["filename"], "source": source["id"],
                                  **({"source_format": source["source_format"]} if "source_format" in source else {}),
                                  "page": page, "sha256": source["sha256"]})
    return citations
