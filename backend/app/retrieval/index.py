"""Index frozen case documents and retrieve citable passages within one host-selected scope."""
import hashlib
import json
import re

from sqlalchemy import text

from backend.app.evaluation.cases import Case, digest
from backend.app.evaluation.source_trace import passages, resolve_passage


def lexical_vector(value: str) -> list[int]:
    """Build the deterministic 256-bucket lexical baseline used by index revision 0005."""
    vector = [0] * 256
    for token in re.findall(r"[^\W_]+", value.casefold()):
        bucket = hashlib.sha256(token.encode()).digest()[0]
        vector[bucket] += 1

    return vector


def index_case(db, case: Case):
    """Insert a complete snapshot in the caller's transaction. An identical retry is a no-op."""
    scope = {"case_id": case.case_id, "version": case.version, "digest": digest(case)}
    created = db.scalar(text("""
        INSERT INTO retrieval_cases (case_id, version, digest)
        VALUES (:case_id, :version, :digest)
        ON CONFLICT (case_id, version) DO NOTHING RETURNING digest
    """), scope)

    if created is None:
        existing = db.scalar(text("""
            SELECT digest FROM retrieval_cases WHERE case_id = :case_id AND version = :version
        """), scope)
        if existing != scope["digest"]:
            raise ValueError("This case version already indexes different material")
        return

    sources = [(s.title, s.text, s.sha256) for s in case.sources or []]
    if not sources:
        sources = [("Imported document", case.document, case.sha256)]

    insert_chunk = text("""
        INSERT INTO retrieval_chunks
            (case_digest, source_number, chunk_number, title, source_sha256, start_offset, body, embedding)
        VALUES (:digest, :source, :chunk, :title, :sha, :start, :body, CAST(:embedding AS vector))
    """)
    for number, (title, document, checksum) in enumerate(sources, 1):
        for chunk, (start, body) in enumerate(passages(document), 1):
            db.execute(insert_chunk, {
                "digest": scope["digest"], "source": number, "chunk": chunk, "title": title,
                "sha": checksum, "start": start, "body": body,
                "embedding": json.dumps(lexical_vector(body)),
            })


def retrieve(db, case: Case, query: str, limit: int = 3):
    """Rank only passages belonging to the exact case snapshot supplied by the host."""
    if not 1 <= limit <= 10:
        raise ValueError("Choose between one and ten passages")
    vector = lexical_vector(query)
    if not any(vector):
        raise ValueError("Enter a search term")

    # The digest covers both the case identity and version. The model provides no scope.
    rows = db.execute(text("""
        SELECT source_number, chunk_number, title, source_sha256, start_offset, body,
               embedding <=> CAST(:vector AS vector) AS distance
        FROM retrieval_chunks
        WHERE case_digest = :digest AND embedding <=> CAST(:vector AS vector) < 1
        ORDER BY distance, source_number, chunk_number
        LIMIT :limit
    """), {"digest": digest(case), "vector": json.dumps(vector), "limit": limit}).mappings()

    return [dict(row, case_id=case.case_id, version=case.version) for row in rows]


def select_run_passages(db, case: Case, queries: list[str]):
    """Admit two distinct passages at most, taking one rank from each query in turn."""
    index_case(db, case)
    rankings = [retrieve(db, case, query, limit=2) for query in queries]

    # Give both information needs a first choice before considering any second choice.
    frozen = case.model_dump()
    selected = []
    seen = set()
    for rank in range(2):
        for hits in rankings:
            if rank >= len(hits):
                continue

            hit = hits[rank]
            key = (hit["source_number"], hit["chunk_number"])
            if key in seen:
                continue

            ref = {name: hit[name] for name in (
                "case_id", "version", "source_number", "chunk_number", "start_offset", "source_sha256"
            )}
            resolved = resolve_passage(frozen, ref)
            if not resolved or resolved["text"] != hit["body"]:
                raise ValueError("retrieval_source_mismatch")

            selected.append({**resolved, "passage_ref": ref})
            seen.add(key)
            if len(selected) == 2:
                return selected

    return selected
