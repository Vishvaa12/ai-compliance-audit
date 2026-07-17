"""Optional Claude narrative layer with a guaranteed offline fallback.

The rule engine makes every decision; Claude is used only to turn structured
findings into readable prose (gap-analysis narrative, executive summary). This
module isolates all Anthropic SDK usage so the rest of the app never has to
know whether a key is present.

Contract: ``generate()`` returns a string on success, or ``None`` when Claude
is unavailable for ANY reason (no API key, SDK missing, network/API error).
Callers must supply their own deterministic fallback text when they get None,
so the pipeline always completes — with or without a key.
"""

from __future__ import annotations

import os

MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-opus-4-8")
MAX_TOKENS = 2000


def is_enabled() -> bool:
    """True only if an API key is configured. Cheap check for callers/UI."""
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def generate(system: str, prompt: str) -> str | None:
    """Ask Claude for a short narrative. Returns None if unavailable.

    Uses adaptive thinking (the current API for claude-opus-4-8). No sampling
    params or budget_tokens — those are rejected on this model. Any exception
    is swallowed and reported as None so the offline path takes over.
    """
    if not is_enabled():
        return None

    try:
        import anthropic  # imported lazily so a missing package can't crash import
    except ImportError:
        return None

    try:
        client = anthropic.Anthropic()
        response = client.messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            thinking={"type": "adaptive"},
            system=system,
            messages=[{"role": "user", "content": prompt}],
        )
        # Concatenate the text blocks (skip any thinking blocks).
        parts = [b.text for b in response.content if b.type == "text"]
        text = "".join(parts).strip()
        return text or None
    except Exception:
        # Network error, auth error, rate limit, etc. — fall back silently.
        return None
