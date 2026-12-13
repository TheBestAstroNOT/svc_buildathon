from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .schemas import LeadFeatures


class HeuristicFeatures(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        allow_inf_nan=False,
    )

    purchase_intent: Literal[
        "high", "medium", "low", "none"
    ] | None = None

    engagement_level: Literal[
        "high", "medium", "low", "none"
    ] | None = None

    product_suitability: Literal[
        "strong", "moderate", "weak", "none"
    ] | None = None

    days_since_last_interaction: int | None = Field(
        default=None,
        ge=0,
    )

    response_behavior: Literal[
        "positive", "neutral", "negative", "no_response"
    ] | None = None


class HybridLead(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        allow_inf_nan=False,
    )

    lead_id: str = Field(min_length=1, max_length=128)

    ml_features: LeadFeatures = Field(
        default_factory=LeadFeatures
    )

    heuristic_features: HeuristicFeatures = Field(
        default_factory=HeuristicFeatures
    )

    ml_context_compatible: bool = False

    lifecycle_status: Literal[
        "prospect", "converted", "closed_lost"
    ] = "prospect"

    email_consent: bool | None = None
    phone_consent: bool | None = None

    product_id: str | None = None


