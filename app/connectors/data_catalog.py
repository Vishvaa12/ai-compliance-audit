"""Mock Data Catalog connector: data classification records."""

from __future__ import annotations

from typing import Any

from .base import BaseConnector, make_evidence, ref_number


class DataCatalogConnector(BaseConnector):
    name = "Data Catalog"

    def collect(self, event: dict[str, Any]) -> list[dict[str, Any]]:
        asset = event["asset_id"]
        classification = event["data_classification"]
        record = f"DC-{ref_number(asset + 'dc', width=4)}"

        return [
            make_evidence(
                self.name, "data_classification",
                f"{record}: data used by {asset} is classified "
                f"'{classification}' and handled per policy.",
                raw={"record": record, "classification": classification},
            ),
        ]
