"""Agent 5 — Audit Pack.

Assembles the auditor-facing artifacts from the pipeline results: a compliance
scorecard (coverage % + gap counts by severity) and a traceability matrix that
links every mapped control to its status and supporting evidence. Consumed by
the dashboard and the exported evidence pack.
"""

from __future__ import annotations

from typing import Any


def build_scorecard(mappings: list[dict[str, Any]], gaps: list[dict[str, Any]],
                    evidence: list[dict[str, Any]],
                    decision: dict[str, Any]) -> dict[str, Any]:
    """Summary metrics for the compliance posture of one event."""
    total = len(mappings)
    gap_control_ids = {g["control_id"] for g in gaps}
    satisfied = total - len(gap_control_ids)

    severity_counts = {"high": 0, "medium": 0, "low": 0}
    for gap in gaps:
        severity_counts[gap["severity"]] = severity_counts.get(gap["severity"], 0) + 1

    coverage = round((satisfied / total) * 100) if total else 100
    return {
        "decision": decision["decision"],
        "controls_total": total,
        "controls_satisfied": satisfied,
        "controls_gap": len(gap_control_ids),
        "coverage_pct": coverage,
        "evidence_count": len(evidence),
        "gaps_by_severity": severity_counts,
    }


def build_traceability(mappings: list[dict[str, Any]],
                       evidence: list[dict[str, Any]],
                       gaps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per mapped control: status + the evidence supporting it."""
    gap_by_control = {g["control_id"]: g for g in gaps}
    matrix: list[dict[str, Any]] = []

    for mapping in mappings:
        cid = mapping["control_id"]
        supporting = [
            {"source": e["source"], "kind": e["kind"], "summary": e["summary"],
             "status": e["status"]}
            for e in evidence
            if cid in e.get("control_ids", [])
        ]
        gap = gap_by_control.get(cid)
        matrix.append({
            "control_id": cid,
            "standard": mapping["standard"],
            "title": mapping["title"],
            "status": "gap" if gap else "satisfied",
            "severity": gap["severity"] if gap else None,
            "evidence": supporting,
        })
    return matrix
