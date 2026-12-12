"""Append-only SHA-256 hash-chained Audit Ledger and integrity verification."""

from __future__ import annotations

import hashlib
import json
import threading
import uuid
import weakref
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import event, select, text
from sqlalchemy.orm import Session

from app.core.logging import trace_id_var
from app.models.entities import AuditEvent

GENESIS_EVENT_HASH = "0" * 64
_AUDIT_LEDGER_PG_LOCK_KEY = 4_920_261_001

_REGISTRY_LOCK = threading.Lock()
_ENGINE_SEMAPHORES: weakref.WeakKeyDictionary[Any, threading.Semaphore] = weakref.WeakKeyDictionary()
_FALLBACK_SEMAPHORE = threading.Semaphore(1)


def _release_audit_lock_on_tx_end(session: Session, transaction: Any) -> None:
    if transaction.parent is None or not session.in_transaction():
        held = session.info.pop("_audit_ledger_lock_held", None)
        if held is not None:
            held.release()


event.listen(Session, "after_transaction_end", _release_audit_lock_on_tx_end)


def _acquire_ledger_append_lock(db: Session) -> None:
    """Serialize audit-ledger tail reads and sequence allocation for the active transaction."""
    bind = db.get_bind()
    dialect_name = bind.dialect.name if bind is not None else ""
    if dialect_name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _AUDIT_LEDGER_PG_LOCK_KEY})
        return

    if db.info.get("_audit_ledger_lock_held") is not None:
        return

    engine_obj = getattr(bind, "engine", bind)
    with _REGISTRY_LOCK:
        if engine_obj is not None:
            sem = _ENGINE_SEMAPHORES.get(engine_obj)
            if sem is None:
                sem = threading.Semaphore(1)
                _ENGINE_SEMAPHORES[engine_obj] = sem
        else:
            sem = _FALLBACK_SEMAPHORE

    sem.acquire()
    db.info["_audit_ledger_lock_held"] = sem


def _normalize_utc_iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat(timespec="seconds")


def compute_canonical_event_hash(
    *,
    event_id: str,
    sequence_number: int,
    created_at_iso: str,
    actor_id: str | None,
    actor_role: str | None,
    project_id: str | None,
    migration_id: str | None,
    version_tag: str | None,
    event_type: str,
    entity_type: str,
    entity_id: str,
    outcome: str,
    correlation_id: str | None,
    artifact_hashes: dict[str, Any],
    payload: dict[str, Any],
    previous_event_hash: str,
) -> str:
    """Compute canonical SHA-256 hash over immutable audit fields + previous hash."""
    canonical_obj = {
        "id": event_id,
        "sequence_number": int(sequence_number),
        "created_at": created_at_iso,
        "actor_id": actor_id,
        "actor_role": actor_role,
        "project_id": project_id,
        "migration_id": migration_id,
        "version_tag": version_tag,
        "event_type": event_type,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "outcome": outcome,
        "correlation_id": correlation_id,
        "artifact_hashes": artifact_hashes or {},
        "payload": payload or {},
        "previous_event_hash": previous_event_hash,
    }
    encoded = json.dumps(canonical_obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def record_audit_event(
    db: Session,
    *,
    event_type: str,
    entity_type: str,
    entity_id: str,
    outcome: str = "SUCCESS",
    project_id: uuid.UUID | None = None,
    migration_id: uuid.UUID | None = None,
    version_tag: str | None = None,
    actor_id: uuid.UUID | None = None,
    actor_role: str | None = None,
    correlation_id: str | None = None,
    artifact_hashes: dict[str, Any] | None = None,
    payload: dict[str, Any] | None = None,
) -> AuditEvent:
    """Append a hash-chained AuditEvent onto the current DB session without mutating prior events."""
    _acquire_ledger_append_lock(db)
    try:
        prev_row = db.scalar(
            select(AuditEvent).order_by(AuditEvent.sequence_number.desc(), AuditEvent.created_at.desc()).limit(1)
        )
        seq = (int(prev_row.sequence_number) + 1) if prev_row is not None else 1
        prev_hash = prev_row.event_hash if (prev_row is not None and prev_row.event_hash) else GENESIS_EVENT_HASH

        ev_id = uuid.uuid4()
        created_at = datetime.now(timezone.utc).replace(microsecond=0)
        corr_id = correlation_id or trace_id_var.get()
        clean_hashes = dict(artifact_hashes or {})
        clean_payload = dict(payload or {})

        ev_hash = compute_canonical_event_hash(
            event_id=str(ev_id),
            sequence_number=seq,
            created_at_iso=_normalize_utc_iso(created_at),
            actor_id=str(actor_id) if actor_id else None,
            actor_role=actor_role,
            project_id=str(project_id) if project_id else None,
            migration_id=str(migration_id) if migration_id else None,
            version_tag=version_tag,
            event_type=event_type,
            entity_type=entity_type,
            entity_id=entity_id,
            outcome=outcome,
            correlation_id=corr_id,
            artifact_hashes=clean_hashes,
            payload=clean_payload,
            previous_event_hash=prev_hash,
        )

        row = AuditEvent(
            id=ev_id,
            sequence_number=seq,
            project_id=project_id,
            actor_id=actor_id,
            actor_role=actor_role,
            migration_id=migration_id,
            version_tag=version_tag,
            event_type=event_type,
            entity_type=entity_type,
            entity_id=entity_id,
            outcome=outcome,
            correlation_id=corr_id,
            artifact_hashes=clean_hashes,
            payload=clean_payload,
            previous_event_hash=prev_hash,
            event_hash=ev_hash,
            created_at=created_at,
        )
        db.add(row)
        db.flush()
        return row
    except Exception:
        if not db.in_transaction():
            held = db.info.pop("_audit_ledger_lock_held", None)
            if held is not None:
                held.release()
        raise


class AuditChainVerificationResult(BaseModel):
    """Detailed verification outcome across the hash-chained audit ledger."""

    valid: bool
    status: str  # VERIFIED | TAMPERED | EMPTY | LEGACY_UNHASHED_ROWS
    total_events: int
    verified_events: int
    project_events_count: int
    tampered_event_ids: list[str] = Field(default_factory=list)
    broken_link_event_ids: list[str] = Field(default_factory=list)
    missing_sequence_numbers: list[int] = Field(default_factory=list)
    latest_event_hash: str | None = None
    trust_boundary_note: str


def verify_audit_chain(
    db: Session,
    *,
    project_id: uuid.UUID | None = None,
) -> AuditChainVerificationResult:
    """Recompute every SHA-256 event hash and previous-hash link across the ledger."""
    rows = list(
        db.scalars(
            select(AuditEvent).order_by(AuditEvent.sequence_number.asc(), AuditEvent.created_at.asc())
        ).all()
    )
    proj_count = sum(1 for r in rows if project_id is None or r.project_id == project_id)
    trust_note = (
        "Hash chaining detects application-level edits, missing rows, and reordering within stored records. "
        "It does not prevent a database administrator with raw SQL write access from rewriting all rows and hashes "
        "unless external WORM/KMS log anchoring is attached."
    )

    if not rows:
        return AuditChainVerificationResult(
            valid=True,
            status="EMPTY",
            total_events=0,
            verified_events=0,
            project_events_count=0,
            latest_event_hash=None,
            trust_boundary_note=trust_note,
        )

    tampered: list[str] = []
    broken_links: list[str] = []
    missing_seqs: list[int] = []
    verified = 0

    expected_seq = 1
    expected_prev_hash = GENESIS_EVENT_HASH

    for row in rows:
        seq = int(row.sequence_number)
        if seq != expected_seq:
            if seq > expected_seq:
                missing_seqs.extend(range(expected_seq, seq))
            else:
                broken_links.append(str(row.id))
            expected_seq = seq + 1
        else:
            expected_seq += 1

        if row.previous_event_hash != expected_prev_hash:
            broken_links.append(str(row.id))

        recomputed = compute_canonical_event_hash(
            event_id=str(row.id),
            sequence_number=seq,
            created_at_iso=_normalize_utc_iso(row.created_at),
            actor_id=str(row.actor_id) if row.actor_id else None,
            actor_role=row.actor_role,
            project_id=str(row.project_id) if row.project_id else None,
            migration_id=str(row.migration_id) if row.migration_id else None,
            version_tag=row.version_tag,
            event_type=row.event_type,
            entity_type=row.entity_type,
            entity_id=row.entity_id,
            outcome=row.outcome,
            correlation_id=row.correlation_id,
            artifact_hashes=row.artifact_hashes or {},
            payload=row.payload or {},
            previous_event_hash=row.previous_event_hash,
        )

        if not row.event_hash or recomputed != row.event_hash:
            tampered.append(str(row.id))
        elif str(row.id) not in broken_links:
            verified += 1

        expected_prev_hash = row.event_hash or recomputed

    valid = not (tampered or broken_links or missing_seqs)
    return AuditChainVerificationResult(
        valid=valid,
        status="VERIFIED" if valid else "TAMPERED",
        total_events=len(rows),
        verified_events=verified,
        project_events_count=proj_count,
        tampered_event_ids=list(dict.fromkeys(tampered)),
        broken_link_event_ids=list(dict.fromkeys(broken_links)),
        missing_sequence_numbers=sorted(set(missing_seqs)),
        latest_event_hash=rows[-1].event_hash or None,
        trust_boundary_note=trust_note,
    )
