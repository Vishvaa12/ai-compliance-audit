"""Agent 1 — Control Mapping.

Reads the YAML control catalog and works out which controls apply to a
governance event: a baseline set that always applies, plus sets keyed by the
requested action, risk tier, and data classification. Emits a mapping per
control with a rationale explaining why it applies.
"""

from __future__ import annotations

import os
from typing import Any

import yaml

CATALOG_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "controls", "catalog.yaml",
)


def _load_catalog() -> dict[str, Any]:
    with open(CATALOG_PATH, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


CATALOG = _load_catalog()
CONTROLS_BY_ID: dict[str, dict[str, Any]] = {c["id"]: c for c in CATALOG["controls"]}


def map_controls(event: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the list of applicable control mappings for an event."""
    mappings = CATALOG["mappings"]

    # Collect (control_id, reason) pairs from each applicable dimension.
    selected: list[tuple[str, str]] = []
    for cid in mappings["baseline"]:
        selected.append((cid, "baseline governance control"))
    for cid in mappings["by_action"].get(event["requested_action"], []):
        selected.append((cid, f"requested action '{event['requested_action']}'"))
    for cid in mappings["by_risk_tier"].get(event["risk_tier"], []):
        selected.append((cid, f"risk tier '{event['risk_tier']}'"))
    for cid in mappings["by_data_classification"].get(
            event["data_classification"], []):
        selected.append((cid, f"data classification '{event['data_classification']}'"))

    # Dedupe by control id, keeping the first reason and preserving order.
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for cid, reason in selected:
        if cid in seen:
            continue
        seen.add(cid)
        control = CONTROLS_BY_ID[cid]
        result.append({
            "control_id": cid,
            "standard": control["standard"],
            "title": control["title"],
            "rationale": f"Mapped due to {reason}.",
            # carried in-memory for downstream agents (not persisted directly)
            "evidence_kinds": control["evidence_kinds"],
        })
    return result
