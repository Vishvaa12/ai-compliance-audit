"""Agent 3 — Gap Analysis.

Rule-based detection: a mapped control is a gap when no *valid* evidence covers
it. Missing entirely = higher severity; present-but-stale = lower severity.
Severity is also lifted for high/critical-risk events.

Also produces the narrative summary. Claude writes it when a key is present;
otherwise a deterministic template is used so the output is identical in shape
whether online or offline.
"""

from __future__ import annotations

from typing import Any

from .. import llm

_SEVERITY_BY_RISK = {"low": "low", "medium": "medium", "high": "high",
                     "critical": "high"}


def find_gaps(event: dict[str, Any], mappings: list[dict[str, Any]],
              evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return a list of gap records for controls lacking valid evidence."""
    gaps: list[dict[str, Any]] = []
    base_severity = _SEVERITY_BY_RISK.get(event["risk_tier"], "medium")

    for mapping in mappings:
        kinds = mapping["evidence_kinds"]
        matching = [e for e in evidence if e["kind"] in kinds]
        valid = [e for e in matching if e["status"] == "valid"]
        if valid:
            continue  # control is covered

        if not matching:
            gaps.append({
                "control_id": mapping["control_id"],
                "severity": base_severity,
                "description": (
                    f"No evidence found for '{mapping['title']}' "
                    f"({mapping['standard']} {mapping['control_id']})."
                ),
                "recommendation": (
                    f"Collect {' or '.join(kinds)} evidence, or request an "
                    f"attestation from {event['owner']}."
                ),
            })
        else:
            gaps.append({
                "control_id": mapping["control_id"],
                "severity": "low" if base_severity == "low" else "medium",
                "description": (
                    f"Evidence for '{mapping['title']}' "
                    f"({mapping['control_id']}) exists but is stale."
                ),
                "recommendation": "Refresh the stale evidence and re-submit.",
            })
    return gaps


def build_narrative(event: dict[str, Any], decision: dict[str, Any],
                    mappings: list[dict[str, Any]],
                    evidence: list[dict[str, Any]],
                    gaps: list[dict[str, Any]]) -> str:
    """Narrative summary — Claude if available, deterministic template if not."""
    system = (
        "You are an AI governance auditor. Write a concise, factual gap-analysis "
        "narrative (max ~150 words) for an auditor. Do not change the decision; "
        "it is fixed by policy. No preamble."
    )
    prompt = (
        f"Event: {event['requested_action']} on {event['asset_id']} "
        f"({event['system']}) in {event['environment']}, risk={event['risk_tier']}, "
        f"data={event['data_classification']}.\n"
        f"Policy decision: {decision['decision']} "
        f"(rule {decision['matched_rule_id']}). {decision['explanation']}\n"
        f"Controls mapped: {len(mappings)}. Evidence items: {len(evidence)}. "
        f"Gaps: {len(gaps)}.\n"
        f"Gap details: {[g['description'] for g in gaps] or 'none'}.\n"
        "Summarize the compliance posture and the top remediation steps."
    )

    generated = llm.generate(system, prompt)
    if generated:
        return generated

    return _fallback_narrative(event, decision, mappings, evidence, gaps)


def _fallback_narrative(event: dict[str, Any], decision: dict[str, Any],
                        mappings: list[dict[str, Any]],
                        evidence: list[dict[str, Any]],
                        gaps: list[dict[str, Any]]) -> str:
    """Deterministic offline narrative (used when no API key / on API error)."""
    covered = len(mappings) - len(gaps)
    lines = [
        f"Policy decision: {decision['decision']}. {decision['explanation']}",
        f"The request to {event['requested_action']} {event['asset_id']} in "
        f"{event['environment']} was mapped to {len(mappings)} controls across "
        f"ISO/IEC 42001, SOC 2, ISO/IEC 27001, and NIST AI RMF. "
        f"{covered} of {len(mappings)} controls are supported by collected "
        f"evidence ({len(evidence)} items).",
    ]
    if gaps:
        gap_ids = ", ".join(g["control_id"] for g in gaps)
        lines.append(
            f"{len(gaps)} gap(s) require attention ({gap_ids}); attestation "
            f"requests have been raised to the owner where automated evidence "
            f"is unavailable."
        )
    else:
        lines.append("No control gaps were detected for this event.")
    lines.append("(Narrative generated offline — set ANTHROPIC_API_KEY for a "
                 "Claude-authored summary.)")
    return " ".join(lines)
