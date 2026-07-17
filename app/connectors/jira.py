"""Mock Jira connector: AI risk assessment tickets.

Risk assessments are stale for a small set of assets so the WARN policy path
can be demonstrated with a custom event.
"""

from __future__ import annotations

from typing import Any

from .base import BaseConnector, make_evidence, ref_number

# Assets whose risk assessment is out of date (drives the WARN rule).
STALE_RISK_ASSESSMENTS = {"MODEL-7777"}


class JiraConnector(BaseConnector):
    name = "Jira"

    def collect(self, event: dict[str, Any]) -> list[dict[str, Any]]:
        asset = event["asset_id"]
        tier = event["risk_tier"]
        ticket = f"RISK-{ref_number(asset, width=4)}"
        is_stale = asset in STALE_RISK_ASSESSMENTS

        return [
            make_evidence(
                self.name, "risk_assessment",
                f"{ticket}: AI risk assessment "
                f"({'OUTDATED' if is_stale else 'current'}); "
                f"residual risk tier '{tier}'.",
                status="stale" if is_stale else "valid",
                # A deliberately old timestamp when stale.
                collected_at="2024-01-15T09:00:00+00:00" if is_stale else None,
                raw={"ticket": ticket, "residual_risk": tier},
            ),
        ]
