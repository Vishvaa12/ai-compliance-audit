"""Common connector interface + evidence helpers.

A connector pulls governance evidence from one enterprise system. Real
connectors would call an API; these mocks return deterministic sample data so
the demo is reproducible offline. Every connector returns a list of evidence
records shaped by ``make_evidence`` so downstream agents can treat them
uniformly.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any


def ref_number(seed: str, width: int = 5) -> str:
    """Deterministic pseudo-ticket number from a seed (e.g. asset_id).

    Uses a hash so the same asset always yields the same reference across runs
    — realistic-looking without being random.
    """
    digest = hashlib.md5(seed.encode("utf-8")).hexdigest()
    return str(int(digest[:8], 16) % (10 ** width)).zfill(width)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def make_evidence(source: str, kind: str, summary: str, *,
                  status: str = "valid", collected_at: str | None = None,
                  raw: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build one evidence record in the shape every connector must return."""
    return {
        "source": source,
        "kind": kind,
        "summary": summary,
        "status": status,               # valid | stale | missing
        "collected_at": collected_at or now_iso(),
        "raw": raw or {},
    }


class BaseConnector:
    """Interface all connectors implement."""

    name: str = "base"

    def collect(self, event: dict[str, Any]) -> list[dict[str, Any]]:
        """Return evidence records for the given governance event."""
        raise NotImplementedError
