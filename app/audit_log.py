"""Append-only, hash-chained audit log (tamper-evidence).

Each entry stores ``entry_hash = sha256(payload_hash + prev_hash + ts + action
+ event_id)`` where ``payload_hash`` is the hash of a canonical snapshot of the
event at write time. Because every entry commits to the previous entry's hash,
you cannot alter or delete a historical entry without breaking every entry
after it — that is the "immutable log" property auditors want.

``verify_chain`` re-walks the chain two ways:
  1. recomputes each ``entry_hash`` and checks it links to the prior entry
     (detects tampering with the log itself), and
  2. recomputes the sealed event snapshot from the *current* DB and compares it
     to the stored ``payload_hash`` (detects tampering with evidence / gap /
     decision rows after the fact).
"""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone
from typing import Any

from . import db

GENESIS = "GENESIS"  # prev_hash of the very first entry


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _last_entry_hash(conn: sqlite3.Connection) -> str:
    row = conn.execute(
        "SELECT entry_hash FROM audit_log ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return row["entry_hash"] if row else GENESIS


def _entry_hash(payload_hash: str, prev_hash: str, ts: str, action: str,
                event_id: int | None) -> str:
    return _sha256(f"{payload_hash}|{prev_hash}|{ts}|{action}|{event_id}")


def append(conn: sqlite3.Connection, event_id: int | None, action: str,
           payload: dict[str, Any]) -> str:
    """Append one chained entry. Returns the new entry_hash.

    The caller is responsible for committing the surrounding transaction.
    """
    ts = datetime.now(timezone.utc).isoformat()
    payload_hash = _sha256(db.canonical_json(payload))
    prev_hash = _last_entry_hash(conn)
    entry_hash = _entry_hash(payload_hash, prev_hash, ts, action, event_id)
    conn.execute(
        "INSERT INTO audit_log (ts, event_id, action, payload_hash, prev_hash, "
        "entry_hash) VALUES (?, ?, ?, ?, ?, ?)",
        (ts, event_id, action, payload_hash, prev_hash, entry_hash),
    )
    return entry_hash


def verify_chain(conn: sqlite3.Connection) -> dict[str, Any]:
    """Re-verify the whole chain. Returns an integrity report."""
    entries = conn.execute("SELECT * FROM audit_log ORDER BY id").fetchall()
    problems: list[dict[str, Any]] = []
    prev_hash = GENESIS

    for entry in entries:
        # 1. Chain linkage + entry-hash integrity.
        expected = _entry_hash(
            entry["payload_hash"], prev_hash, entry["ts"], entry["action"],
            entry["event_id"],
        )
        if entry["prev_hash"] != prev_hash:
            problems.append({
                "log_id": entry["id"],
                "issue": "broken_chain",
                "detail": "prev_hash does not match the prior entry's hash.",
            })
        if entry["entry_hash"] != expected:
            problems.append({
                "log_id": entry["id"],
                "issue": "tampered_entry",
                "detail": "Recomputed entry hash does not match stored value.",
            })

        # 2. Does the current DB still match what was hashed at write time?
        if entry["action"] == "pipeline_complete" and entry["event_id"] is not None:
            snapshot = db.build_sealed_event_snapshot(conn, entry["event_id"])
            current_hash = _sha256(db.canonical_json(snapshot))
            if current_hash != entry["payload_hash"]:
                problems.append({
                    "log_id": entry["id"],
                    "event_id": entry["event_id"],
                    "issue": "evidence_modified",
                    "detail": "Stored evidence no longer matches the sealed hash.",
                })

        prev_hash = entry["entry_hash"]

    return {
        "entries": len(entries),
        "intact": len(problems) == 0,
        "problems": problems,
    }
