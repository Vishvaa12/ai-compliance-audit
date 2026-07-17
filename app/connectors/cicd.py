"""Mock CI/CD connector: build, test, scan, and model-evaluation logs."""

from __future__ import annotations

from typing import Any

from .base import BaseConnector, make_evidence, ref_number


class CICDConnector(BaseConnector):
    name = "CI/CD"

    def collect(self, event: dict[str, Any]) -> list[dict[str, Any]]:
        asset = event["asset_id"]
        run = ref_number(asset + "ci", width=4)

        return [
            make_evidence(
                self.name, "pipeline_log",
                f"Pipeline #{run} passed: unit tests, dependency scan, and "
                f"model evaluation for {asset}.",
                raw={"run_id": run, "stages": ["test", "scan", "model_eval"],
                     "result": "passed"},
            ),
        ]
