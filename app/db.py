"""SQLite evidence repository.

This module owns the database: it decides *where* the file lives, opens
connections, creates the schema on first use, and exposes a few small helpers
so the rest of the app never writes raw SQL plumbing.

Why SQLite: it ships with Python (no server, no Docker), stores everything in a
single file under ``data/``, and still gives us real SQL + transactions. The
README documents PostgreSQL as the production swap-in.
"""

from __future__ import annotations

import json
import os
import sqlite3
from typing import Any

# The database lives in ./data/compliance.db (data/ is git-ignored).
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "compliance.db")


def get_conn() -> sqlite3.Connection:
    """Open a connection with row access by column name and FK enforcement."""
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # rows behave like dicts: row["column"]
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


# --- Schema -----------------------------------------------------------------
# One table per pipeline artifact. Each child table references events(id) so a
# full event can be reassembled for dashboards and exports. The audit-log seal
# intentionally hashes only the final decision, evidence, and gaps; see
# build_sealed_event_snapshot().
SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    submitted_at        TEXT NOT NULL,
    use_case            TEXT NOT NULL,
    system              TEXT NOT NULL,
    asset_id            TEXT NOT NULL,
    owner               TEXT NOT NULL,
    environment         TEXT NOT NULL,
    risk_tier           TEXT NOT NULL,
    data_classification TEXT NOT NULL,
    requested_action    TEXT NOT NULL,
    description         TEXT,
    decision            TEXT NOT NULL,
    matched_rule_id     TEXT,
    explanation         TEXT NOT NULL,
    narrative           TEXT,
    scorecard_json      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS control_mappings (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id   INTEGER NOT NULL REFERENCES events(id),
    standard   TEXT NOT NULL,
    control_id TEXT NOT NULL,
    title      TEXT NOT NULL,
    rationale  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evidence (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id     INTEGER NOT NULL REFERENCES events(id),
    control_id   TEXT NOT NULL,
    source       TEXT NOT NULL,
    kind         TEXT NOT NULL,
    summary      TEXT NOT NULL,
    status       TEXT NOT NULL,           -- valid | stale | missing
    collected_at TEXT NOT NULL,
    raw_json     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS gaps (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id       INTEGER NOT NULL REFERENCES events(id),
    control_id     TEXT NOT NULL,
    severity       TEXT NOT NULL,
    description    TEXT NOT NULL,
    recommendation TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS attestations (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id     INTEGER NOT NULL REFERENCES events(id),
    control_id   TEXT NOT NULL,
    owner        TEXT NOT NULL,
    status       TEXT NOT NULL,           -- pending | confirmed
    requested_at TEXT NOT NULL,
    confirmed_at TEXT,
    rationale    TEXT
);

CREATE TABLE IF NOT EXISTS audit_log (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    ts           TEXT NOT NULL,
    event_id     INTEGER,
    action       TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    prev_hash    TEXT NOT NULL,
    entry_hash   TEXT NOT NULL
);
"""


def init_db() -> None:
    """Create all tables if they don't exist. Safe to call on every startup."""
    conn = get_conn()
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def build_event_snapshot(conn: sqlite3.Connection, event_id: int,
                         include_attestations: bool = True) -> dict[str, Any]:
    """Reassemble an event + its child rows into a canonical dict.

    The audit log hashes this snapshot. On /verify we rebuild it from the
    *current* database state and compare hashes — so editing any evidence row
    after the fact changes the snapshot and breaks the integrity check.

    Attestations are a mutable workflow (owners confirm them after the fact), so
    they are EXCLUDED from the sealed snapshot: pass ``include_attestations=
    False`` when sealing and verifying, ``True`` when loading for display.
    """
    event = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    if event is None:
        return {}

    def rows(table: str) -> list[dict[str, Any]]:
        cur = conn.execute(
            f"SELECT * FROM {table} WHERE event_id = ? ORDER BY id", (event_id,)
        )
        return [dict(r) for r in cur.fetchall()]

    snapshot = {
        "event": dict(event),
        "control_mappings": rows("control_mappings"),
        "evidence": rows("evidence"),
        "gaps": rows("gaps"),
    }
    if include_attestations:
        snapshot["attestations"] = rows("attestations")
    return snapshot


def build_sealed_event_snapshot(conn: sqlite3.Connection,
                                event_id: int) -> dict[str, Any]:
    """Return the immutable portion of an event for audit-log sealing.

    The PoC deliberately seals only:
      - the deterministic policy decision,
      - collected evidence, and
      - detected gaps.

    Attestations are excluded because they are a confirm-later workflow.
    Event metadata, control mappings, narratives, and scorecards remain useful
    for display/export, but are not part of the tamper-evident seal.
    """
    event = conn.execute(
        "SELECT id, decision, matched_rule_id, explanation "
        "FROM events WHERE id = ?",
        (event_id,),
    ).fetchone()
    if event is None:
        return {}

    def rows(table: str) -> list[dict[str, Any]]:
        cur = conn.execute(
            f"SELECT * FROM {table} WHERE event_id = ? ORDER BY id", (event_id,)
        )
        return [dict(r) for r in cur.fetchall()]

    return {
        "event_id": event["id"],
        "decision": {
            "decision": event["decision"],
            "matched_rule_id": event["matched_rule_id"],
            "explanation": event["explanation"],
        },
        "evidence": rows("evidence"),
        "gaps": rows("gaps"),
    }


def canonical_json(obj: Any) -> str:
    """Deterministic JSON string (sorted keys) for stable hashing."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)
