"""Mock ServiceNow connector: change records + approvals."""

from __future__ import annotations

from typing import Any

from .base import BaseConnector, make_evidence, ref_number


class ServiceNowConnector(BaseConnector):
    name = "ServiceNow"

    def collect(self, event: dict[str, Any]) -> list[dict[str, Any]]:
        asset = event["asset_id"]
        owner = event["owner"]
        action = event["requested_action"]
        chg = f"CHG{ref_number(asset)}"

        evidence = [
            make_evidence(
                self.name, "approval",
                f"{chg}: change approved by accountable owner {owner}.",
                raw={"change_id": chg, "approver": owner, "state": "approved"},
            ),
            make_evidence(
                self.name, "change_record",
                f"{chg}: change request for '{action}' on {asset} "
                f"({event['environment']}).",
                raw={"change_id": chg, "action": action,
                     "environment": event["environment"]},
            ),
        ]
        return evidence
