"""Agent 4 — Attestation.

Where a control has no automated evidence (a gap), the accountable owner can
attest to it manually. This agent raises a pending attestation request per gap;
an owner later confirms it via POST /attestations/{id}/confirm, capturing their
rationale as evidence of human sign-off.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def request_attestations(event: dict[str, Any],
                         gaps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Create a pending attestation request for each gap."""
    now = datetime.now(timezone.utc).isoformat()
    return [
        {
            "control_id": gap["control_id"],
            "owner": event["owner"],
            "status": "pending",
            "requested_at": now,
            "confirmed_at": None,
            "rationale": None,
        }
        for gap in gaps
    ]
