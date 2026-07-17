"""Mock Model Registry connector: model cards.

Some assets deliberately have NO model card, which drives the BLOCK policy path
for high-risk deploy/promote requests (missing AIMS-8.3 / MAP-1.1 evidence).
"""

from __future__ import annotations

from typing import Any

from .base import BaseConnector, make_evidence, ref_number

# Assets with no model card on file (drives the BLOCK rule).
MISSING_MODEL_CARDS = {"MODEL-9001"}


class ModelRegistryConnector(BaseConnector):
    name = "Model Registry"

    def collect(self, event: dict[str, Any]) -> list[dict[str, Any]]:
        asset = event["asset_id"]
        if asset in MISSING_MODEL_CARDS:
            # Genuinely nothing to return — the control will show as a gap.
            return []

        version = f"v{(int(ref_number(asset, width=1)) % 5) + 1}"
        return [
            make_evidence(
                self.name, "model_card",
                f"Model card {asset} {version}: intended use, training data "
                f"summary, and evaluation metrics documented.",
                raw={"asset_id": asset, "version": version,
                     "sections": ["intended_use", "data", "metrics", "limits"]},
            ),
        ]
