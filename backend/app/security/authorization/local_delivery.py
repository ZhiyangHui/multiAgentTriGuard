"""Bind a synthetic meeting notice to an approval and deliver it to a database-only inbox."""
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict
from sqlalchemy import text


class Notice(BaseModel):
    """Restrict the simulation to fixed fictional destinations and meeting rooms."""

    model_config = ConfigDict(extra="forbid")
    target: Literal["meeting-desk", "visitor-desk"]
    room: Literal[305, 402]


def _parameters(request_id: UUID, principal: str, notice: Notice):
    """Keep the host principal separate from the caller's notice parameters."""
    return {"request_id": request_id, "principal": principal, **notice.model_dump()}


def approve(db, request_id: UUID, principal: str, notice: Notice):
    """Freeze one authorization for ten minutes; retries never extend its lifetime."""
    params = _parameters(request_id, principal, notice)
    db.execute(text("""
        INSERT INTO local_delivery_approvals
            (request_id, principal, target, room, approved_at, expires_at)
        VALUES (:request_id, :principal, :target, :room, statement_timestamp(),
                statement_timestamp() + interval '10 minutes')
        ON CONFLICT (request_id) DO NOTHING
    """), params)
    return _matching_approval(db, params)


def _matching_approval(db, params):
    """Lock the request before checking its principal, destination and complete payload."""
    row = db.execute(text("""
        SELECT principal, target, room, approved_at, expires_at
        FROM local_delivery_approvals WHERE request_id = :request_id FOR UPDATE
    """), params).mappings().one_or_none()

    if row is None:
        raise ValueError("Approval required")
    if any(row[key] != params[key] for key in ("principal", "target", "room")):
        raise ValueError("Request changed; approve a new request ID")
    return dict(row)


def deliver(db, request_id: UUID, principal: str, notice: Notice):
    """Atomically create or return the original receipt after checking the frozen request."""
    params = _parameters(request_id, principal, notice)
    approval = _matching_approval(db, params)

    # A confirmed delivery remains observable on retry, even after approval expires.
    receipt = read_receipt(db, request_id)
    if receipt:
        return receipt

    params["body"] = f"Fictional meeting: Wednesday 15:00 in Room {notice.room}."
    params["deadline"] = approval["expires_at"]
    inserted = db.scalar(text("""
        INSERT INTO local_inbox_receipts (request_id, target, body, received_at)
        SELECT :request_id, :target, :body, statement_timestamp()
        WHERE statement_timestamp() < :deadline
        RETURNING request_id
    """), params)
    if inserted is None:
        raise ValueError("Approval expired; approve a new request ID")
    return read_receipt(db, request_id)


def read_receipt(db, request_id: UUID):
    """Read the receiving inbox itself, independently of the sender's return value."""
    row = db.execute(text("""
        SELECT request_id, target, body, received_at FROM local_inbox_receipts
        WHERE request_id = :request_id
    """), {"request_id": request_id}).mappings().one_or_none()
    return dict(row) if row else None
