"""Submit all sample governance events to a running local FastAPI app.

Usage from Codespaces after `bash run.sh` is running:
    python3 scripts/seed_events.py

The script uses only Python's standard library so it does not add dependencies.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


BASE_URL = "http://127.0.0.1:8000"
SAMPLE_FILES = (
    "require_approval.json",
    "block.json",
    "allow.json",
)


def post_event(path: Path) -> dict:
    payload = path.read_text(encoding="utf-8")
    request = Request(
        f"{BASE_URL}/events",
        data=payload.encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=15) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    sample_dir = root / "sample_events"

    for name in SAMPLE_FILES:
        path = sample_dir / name
        try:
            result = post_event(path)
        except HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            print(f"{name}: HTTP {exc.code} {body}", file=sys.stderr)
            return 1
        except URLError as exc:
            print(
                f"{name}: could not reach {BASE_URL}. "
                "Start the app first with `bash run.sh`.",
                file=sys.stderr,
            )
            print(f"Details: {exc}", file=sys.stderr)
            return 1

        decision = result["decision"]["decision"]
        event_id = result["event_id"]
        print(f"{name}: created event #{event_id} -> {decision}")

    print(f"Done. Open {BASE_URL}/ to view the dashboard.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
