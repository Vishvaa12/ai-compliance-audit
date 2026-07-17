"""Pipeline orchestrator.

Runs the five agents plus the policy engine for a submitted governance event,
persists every artifact to SQLite in a single transaction, and seals the result
into the hash-chained audit log. Also loads a stored event back for the detail
and export views.

Pipeline order:
    control mapping -> evidence collection -> POLICY DECISION -> gap analysis
    -> attestation requests -> narrative + scorecard -> persist + seal.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any

from . import audit_log, db
from .agents import (attestation, audit_pack, control_mapping,
                     evidence_collector, gap_analysis)
from .policy import engine
from .schemas import DecisionResult, GovernanceEvent, PipelineResult


def run_pipeline(event: GovernanceEvent) -> PipelineResult:
    """Execute the full pipeline for one event and return the result."""
    event_dict = event.model_dump(mode="json")  # enums -> plain strings
    submitted_at = datetime.now(timezone.utc).isoformat()

    # --- Agents + policy engine (pure, no DB writes yet) ---
    mappings = control_mapping.map_controls(event_dict)
    evidence = evidence_collector.collect_evidence(event_dict, mappings)
    decision = engine.evaluate(event_dict, evidence)
    gaps = gap_analysis.find_gaps(event_dict, mappings, evidence)
    attestations = attestation.request_attestations(event_dict, gaps)
    narrative = gap_analysis.build_narrative(
        event_dict, decision, mappings, evidence, gaps)
    scorecard = audit_pack.build_scorecard(mappings, gaps, evidence, decision)

    # --- Persist everything in one transaction, then seal ---
    conn = db.get_conn()
    try:
        audit_log.append(conn, None, "event_received", event_dict)

        cur = conn.execute(
            "INSERT INTO events (submitted_at, use_case, system, asset_id, owner, "
            "environment, risk_tier, data_classification, requested_action, "
            "description, decision, matched_rule_id, explanation, narrative, "
            "scorecard_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (submitted_at, event_dict["use_case"], event_dict["system"],
             event_dict["asset_id"], event_dict["owner"],
             event_dict["environment"], event_dict["risk_tier"],
             event_dict["data_classification"], event_dict["requested_action"],
             event_dict.get("description"), decision["decision"],
             decision["matched_rule_id"], decision["explanation"], narrative,
             json.dumps(scorecard)),
        )
        event_id = cur.lastrowid

        for m in mappings:
            conn.execute(
                "INSERT INTO control_mappings (event_id, standard, control_id, "
                "title, rationale) VALUES (?,?,?,?,?)",
                (event_id, m["standard"], m["control_id"], m["title"],
                 m["rationale"]),
            )
        for e in evidence:
            conn.execute(
                "INSERT INTO evidence (event_id, control_id, source, kind, "
                "summary, status, collected_at, raw_json) VALUES (?,?,?,?,?,?,?,?)",
                (event_id, ",".join(e["control_ids"]), e["source"], e["kind"],
                 e["summary"], e["status"], e["collected_at"],
                 json.dumps(e["raw"])),
            )
        for g in gaps:
            conn.execute(
                "INSERT INTO gaps (event_id, control_id, severity, description, "
                "recommendation) VALUES (?,?,?,?,?)",
                (event_id, g["control_id"], g["severity"], g["description"],
                 g["recommendation"]),
            )
        for a in attestations:
            conn.execute(
                "INSERT INTO attestations (event_id, control_id, owner, status, "
                "requested_at, confirmed_at, rationale) VALUES (?,?,?,?,?,?,?)",
                (event_id, a["control_id"], a["owner"], a["status"],
                 a["requested_at"], a["confirmed_at"], a["rationale"]),
            )

        # Seal only the immutable audit scope: final decision, evidence, gaps.
        # Attestations are intentionally excluded because owners confirm them
        # after the initial pipeline run.
        snapshot = db.build_sealed_event_snapshot(conn, event_id)
        audit_log.append(conn, event_id, "pipeline_complete", snapshot)
        conn.commit()
    finally:
        conn.close()

    return PipelineResult(
        event_id=event_id,
        submitted_at=submitted_at,
        event=event,
        decision=DecisionResult(**decision),
        control_mappings=mappings,
        evidence=evidence,
        gaps=gaps,
        attestations=attestations,
        scorecard=scorecard,
        narrative=narrative,
    )


def load_full(conn: sqlite3.Connection, event_id: int) -> dict[str, Any] | None:
    """Load a stored event and all its artifacts for detail / export views."""
    snapshot = db.build_event_snapshot(conn, event_id)
    if not snapshot:
        return None

    event_row = snapshot["event"]
    return {
        "event": event_row,
        "decision": {
            "decision": event_row["decision"],
            "matched_rule_id": event_row["matched_rule_id"],
            "explanation": event_row["explanation"],
        },
        "narrative": event_row["narrative"],
        "scorecard": json.loads(event_row["scorecard_json"]),
        "control_mappings": snapshot["control_mappings"],
        "evidence": snapshot["evidence"],
        "gaps": snapshot["gaps"],
        "attestations": snapshot["attestations"],
        # Rebuilt from stored rows so the export shows the traceability matrix.
        "traceability": _traceability_from_rows(snapshot),
    }


def _traceability_from_rows(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    """Rebuild the control->evidence matrix from persisted rows."""
    gap_by_control = {g["control_id"]: g for g in snapshot["gaps"]}
    matrix: list[dict[str, Any]] = []
    for m in snapshot["control_mappings"]:
        cid = m["control_id"]
        supporting = [
            {"source": e["source"], "kind": e["kind"], "summary": e["summary"],
             "status": e["status"]}
            for e in snapshot["evidence"]
            if cid in (e["control_id"].split(",") if e["control_id"] else [])
        ]
        gap = gap_by_control.get(cid)
        matrix.append({
            "control_id": cid,
            "standard": m["standard"],
            "title": m["title"],
            "status": "gap" if gap else "satisfied",
            "severity": gap["severity"] if gap else None,
            "evidence": supporting,
        })
    return matrix
