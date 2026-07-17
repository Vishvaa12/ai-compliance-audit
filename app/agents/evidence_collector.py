"""Agent 2 — Evidence Collector.

Runs every mock connector, gathers the returned evidence, and tags each item
with the mapped controls it supports (matching the evidence's ``kind`` against
each control's ``evidence_kinds``). That linkage powers the traceability matrix
and gap analysis.
"""

from __future__ import annotations

from typing import Any

from ..connectors import ALL_CONNECTORS


def collect_evidence(event: dict[str, Any],
                     mappings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collect evidence from all connectors and link it to mapped controls."""
    # Which mapped controls does each evidence kind satisfy?
    kind_to_controls: dict[str, list[str]] = {}
    for mapping in mappings:
        for kind in mapping["evidence_kinds"]:
            kind_to_controls.setdefault(kind, []).append(mapping["control_id"])

    evidence: list[dict[str, Any]] = []
    for connector in ALL_CONNECTORS:
        for item in connector.collect(event):
            item = dict(item)
            item["control_ids"] = kind_to_controls.get(item["kind"], [])
            evidence.append(item)
    return evidence
