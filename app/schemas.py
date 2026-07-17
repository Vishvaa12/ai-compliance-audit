"""Pydantic models for the governance event schema and pipeline output.

The governance event carries the fields called for in the build flow:
asset ID, owner, environment, risk tier, data classification and requested action
(plus use case and system for context).
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class Environment(str, Enum):
    dev = "dev"
    staging = "staging"
    prod = "prod"


class RiskTier(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class DataClassification(str, Enum):
    public = "public"
    internal = "internal"
    confidential = "confidential"
    restricted = "restricted"


class RequestedAction(str, Enum):
    register_model = "register_model"
    deploy_model = "deploy_model"
    promote_to_prod = "promote_to_prod"
    retrain_model = "retrain_model"
    grant_data_access = "grant_data_access"
    decommission = "decommission"


class Decision(str, Enum):
    ALLOW = "Allow"
    BLOCK = "Block"
    WARN = "Warn"
    REQUIRE_APPROVAL = "Require Approval"


class GovernanceEvent(BaseModel):
    """Input payload submitted to POST /events."""

    use_case: str = Field(..., description="Business use case for the AI system.")
    system: str = Field(..., description="Name of the AI system / application.")
    asset_id: str = Field(..., description="Unique asset identifier (e.g. model or system ID).")
    owner: str = Field(..., description="Accountable owner (email or name).")
    environment: Environment
    risk_tier: RiskTier
    data_classification: DataClassification
    requested_action: RequestedAction
    description: str | None = Field(
        default=None, description="Optional free-text context for the request."
    )

    model_config = {
        "json_schema_extra": {
            "example": {
                "use_case": "Customer churn prediction",
                "system": "churn-scoring-service",
                "asset_id": "MODEL-2048",
                "owner": "vishvaa.r@cognizant.com",
                "environment": "prod",
                "risk_tier": "high",
                "data_classification": "restricted",
                "requested_action": "promote_to_prod",
                "description": "Promote v3 of the churn model to production.",
            }
        }
    }


class DecisionResult(BaseModel):
    """Deterministic output of the policy-as-code engine."""

    decision: Decision
    matched_rule_id: str | None = None
    explanation: str
    reasons: list[str] = Field(default_factory=list)


class PipelineResult(BaseModel):
    """Response returned by POST /events after the full agent pipeline runs."""

    event_id: int
    submitted_at: str
    event: GovernanceEvent
    decision: DecisionResult
    control_mappings: list[dict[str, Any]]
    evidence: list[dict[str, Any]]
    gaps: list[dict[str, Any]]
    attestations: list[dict[str, Any]]
    scorecard: dict[str, Any]
    narrative: str
