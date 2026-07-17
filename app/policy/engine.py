"""Deterministic policy-as-code evaluator.

Loads ``rules.yaml`` and returns the decision for an event. This is the final
authority on Allow / Block / Warn / Require Approval — the LLM never overrides
it. The result names the matched rule so the decision is fully explainable.
"""

from __future__ import annotations

import os
from typing import Any

import yaml

RULES_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rules.yaml")

# Event fields that a rule condition can match by equality / membership.
_FIELD_CONDITIONS = (
    "environment",
    "risk_tier",
    "data_classification",
    "requested_action",
)


def _load_rules() -> dict[str, Any]:
    with open(RULES_PATH, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


_RULES = _load_rules()


def _matches(condition_value: Any, event_value: Any) -> bool:
    """A condition matches if the event value equals it or is in its list."""
    if isinstance(condition_value, list):
        return event_value in condition_value
    return event_value == condition_value


def _has_valid_evidence(evidence: list[dict[str, Any]], kind: str) -> bool:
    return any(e["kind"] == kind and e["status"] == "valid" for e in evidence)


def _has_stale_evidence(evidence: list[dict[str, Any]]) -> bool:
    return any(e["status"] == "stale" for e in evidence)


def _rule_applies(rule: dict[str, Any], event: dict[str, Any],
                  evidence: list[dict[str, Any]]) -> bool:
    when = rule.get("when", {})
    for field in _FIELD_CONDITIONS:
        if field in when and not _matches(when[field], event.get(field)):
            return False
    if "missing_evidence_kind" in when:
        kind = when["missing_evidence_kind"]
        if _has_valid_evidence(evidence, kind):
            return False
    if when.get("has_stale_evidence") and not _has_stale_evidence(evidence):
        return False
    return True


def evaluate(event: dict[str, Any],
             evidence: list[dict[str, Any]]) -> dict[str, Any]:
    """Return the deterministic decision for an event.

    Returns a dict: {decision, matched_rule_id, explanation, reasons}.
    """
    for rule in _RULES.get("rules", []):
        if _rule_applies(rule, event, evidence):
            return {
                "decision": rule["decision"],
                "matched_rule_id": rule["id"],
                "explanation": " ".join(rule["description"].split()),
                "reasons": _explain(rule, event, evidence),
            }

    return {
        "decision": _RULES.get("default_decision", "Allow"),
        "matched_rule_id": None,
        "explanation": (
            "No blocking, approval, or warning rule matched; the requested "
            "action is permitted."
        ),
        "reasons": ["All applicable policy checks passed."],
    }


def _explain(rule: dict[str, Any], event: dict[str, Any],
             evidence: list[dict[str, Any]]) -> list[str]:
    """Human-readable list of why this rule fired, for the decision record."""
    when = rule.get("when", {})
    reasons: list[str] = []
    for field in _FIELD_CONDITIONS:
        if field in when:
            reasons.append(f"{field} = {event.get(field)}")
    if "missing_evidence_kind" in when:
        reasons.append(f"missing valid evidence of kind '{when['missing_evidence_kind']}'")
    if when.get("has_stale_evidence"):
        stale = [e["kind"] for e in evidence if e["status"] == "stale"]
        reasons.append(f"stale evidence: {', '.join(stale) or 'present'}")
    return reasons
