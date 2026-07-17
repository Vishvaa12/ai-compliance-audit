"""FastAPI application: REST API + served dashboard + evidence-pack export.

Routes
    GET  /                        Dashboard (recent events, scorecard, gaps).
    POST /events                  Submit a governance event; runs the pipeline.
    GET  /events/{id}             Full stored detail (JSON).
    GET  /events/{id}/pack        Auditor evidence pack (HTML; ?format=json).
    POST /attestations/{id}/confirm  Owner confirms a pending attestation.
    GET  /verify                  Audit-log integrity check.
    GET  /docs                    Auto Swagger UI (also a submit interface).
"""

from __future__ import annotations

import json
import os
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from . import audit_log, db, llm, orchestrator
from .schemas import GovernanceEvent, PipelineResult

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = FastAPI(
    title="AI Compliance & Audit Management",
    description=(
        "Audit Evidence Agent: submit an AI governance event and receive a "
        "deterministic policy decision (Allow / Block / Warn / Require "
        "Approval), collected evidence mapped to ISO/IEC 42001, SOC 2, "
        "ISO/IEC 27001 and NIST AI RMF controls, gap analysis, and a "
        "tamper-evident audit trail."
    ),
    version="0.1.0",
)

templates = Jinja2Templates(directory=os.path.join(BASE_DIR, "templates"))
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")),
          name="static")


@app.on_event("startup")
def _startup() -> None:
    db.init_db()


class AttestationConfirm(BaseModel):
    rationale: str = Field(..., description="Owner's sign-off rationale.")


# --- API --------------------------------------------------------------------
@app.post("/events", response_model=PipelineResult, tags=["events"])
def submit_event(event: GovernanceEvent) -> PipelineResult:
    """Submit a governance event and run the full agent pipeline."""
    return orchestrator.run_pipeline(event)


@app.get("/events/{event_id}", tags=["events"])
def get_event(event_id: int) -> dict[str, Any]:
    """Return the full stored detail for one event."""
    conn = db.get_conn()
    try:
        detail = orchestrator.load_full(conn, event_id)
    finally:
        conn.close()
    if detail is None:
        raise HTTPException(status_code=404, detail="Event not found")
    return detail


@app.get("/events/{event_id}/pack", tags=["events"])
def get_pack(request: Request, event_id: int, format: str = "html"):
    """Auditor-ready evidence pack. HTML by default; ?format=json to download."""
    conn = db.get_conn()
    try:
        detail = orchestrator.load_full(conn, event_id)
    finally:
        conn.close()
    if detail is None:
        raise HTTPException(status_code=404, detail="Event not found")

    if format == "json":
        return JSONResponse(
            content=detail,
            headers={
                "Content-Disposition":
                    f'attachment; filename="evidence_pack_{event_id}.json"'
            },
        )
    return templates.TemplateResponse(
        "audit_pack.html", {"request": request, "d": detail})


@app.post("/attestations/{attestation_id}/confirm", tags=["attestations"])
def confirm_attestation(attestation_id: int, body: AttestationConfirm) -> dict[str, Any]:
    """Owner confirms a pending attestation, capturing their rationale."""
    from datetime import datetime, timezone

    conn = db.get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM attestations WHERE id = ?", (attestation_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Attestation not found")

        confirmed_at = datetime.now(timezone.utc).isoformat()
        conn.execute(
            "UPDATE attestations SET status = 'confirmed', confirmed_at = ?, "
            "rationale = ? WHERE id = ?",
            (confirmed_at, body.rationale, attestation_id),
        )
        # Log the human sign-off in the audit chain (does not alter the sealed
        # evidence snapshot, which excludes attestations).
        audit_log.append(conn, row["event_id"], "attestation_confirmed",
                         {"attestation_id": attestation_id,
                          "rationale": body.rationale})
        conn.commit()
    finally:
        conn.close()

    return {"attestation_id": attestation_id, "status": "confirmed",
            "confirmed_at": confirmed_at}


@app.get("/verify", tags=["audit"])
def verify() -> dict[str, Any]:
    """Re-walk the hash-chained audit log and report integrity."""
    conn = db.get_conn()
    try:
        return audit_log.verify_chain(conn)
    finally:
        conn.close()


# --- Dashboard --------------------------------------------------------------
@app.get("/", response_class=HTMLResponse, tags=["dashboard"])
def dashboard(request: Request):
    """Served web dashboard: recent events, decisions, scorecard, gaps."""
    conn = db.get_conn()
    try:
        rows = conn.execute(
            "SELECT id, submitted_at, system, asset_id, environment, risk_tier, "
            "requested_action, decision, scorecard_json FROM events ORDER BY id DESC"
        ).fetchall()
        total_gaps = conn.execute("SELECT COUNT(*) AS c FROM gaps").fetchone()["c"]
        integrity = audit_log.verify_chain(conn)
    finally:
        conn.close()

    counts = {"Allow": 0, "Block": 0, "Warn": 0, "Require Approval": 0}
    coverage_sum = 0
    events: list[dict[str, Any]] = []
    for r in rows:
        counts[r["decision"]] = counts.get(r["decision"], 0) + 1
        scorecard = json.loads(r["scorecard_json"])
        coverage_sum += scorecard.get("coverage_pct", 0)
        events.append({
            "id": r["id"],
            "submitted_at": r["submitted_at"],
            "system": r["system"],
            "asset_id": r["asset_id"],
            "environment": r["environment"],
            "risk_tier": r["risk_tier"],
            "requested_action": r["requested_action"],
            "decision": r["decision"],
            "coverage_pct": scorecard.get("coverage_pct", 0),
        })

    avg_coverage = round(coverage_sum / len(events)) if events else 0
    summary = {
        "total_events": len(events),
        "counts": counts,
        "total_gaps": total_gaps,
        "avg_coverage": avg_coverage,
        "llm_enabled": llm.is_enabled(),
        "integrity_intact": integrity["intact"],
    }
    return templates.TemplateResponse(
        "dashboard.html",
        {"request": request, "events": events, "summary": summary},
    )
