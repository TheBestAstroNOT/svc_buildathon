from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


class StrictSchema(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        allow_inf_nan=False,
    )


class CampaignConfig(StrictSchema):

    budget_inr: float = Field(
        default=5000.0,
        ge=0,
        le=100000000,
    )

    email_capacity: int = Field(
        default=140,
        ge=0,
        le=100000,
    )

    phone_capacity: int = Field(
        default=35,
        ge=0,
        le=100000,
    )

    webinar_capacity: int = Field(
        default=40,
        ge=0,
        le=100000,
    )

    max_selected_leads: int = Field(
        default=500,
        ge=0,
        le=100000,
    )

    campaign_horizon_days: int = Field(
        default=14,
        ge=1,
        le=365,
    )

    objective_scenario: Literal[
        "pessimistic",
        "expected",
        "optimistic",
    ] = "expected"

    time_limit_seconds: float = Field(
        default=10.0,
        gt=0,
        le=120,
    )

    solver_workers: int = Field(
        default=1,
        ge=1,
        le=8,
    )

    random_seed: int = Field(
        default=42,
        ge=0,
        le=2147483647,
    )


class ProductEconomics(StrictSchema):

    product_id: str = Field(min_length=1)

    name: str = Field(min_length=1)

    price_inr: float = Field(
        gt=0,
        le=10000000,
    )

    contribution_margin_inr: float = Field(
        gt=0,
        le=10000000,
    )

    @model_validator(mode="after")
    def validate_margin(self):

        if self.contribution_margin_inr > self.price_inr:
            raise ValueError(
                "Contribution margin exceeds product price"
            )

        return self


class CampaignCandidate(StrictSchema):

    lead_id: str = Field(min_length=1)

    product_id: str = Field(min_length=1)

    segment_id: Literal[
        "high_priority",
        "medium_priority",
        "low_priority",
        "reengagement",
    ]

    prediction_mode: Literal[
        "predictive_ml",
        "heuristic",
    ]

    conversion_probability: float | None = Field(
        default=None,
        ge=0,
        le=1,
    )

    priority_score: float = Field(
        ge=0,
        le=100,
    )

    priority: Literal[
        "high",
        "medium",
        "low",
    ]

    purchase_intent: Literal[
        "high",
        "medium",
        "low",
        "none",
    ] | None = None

    action_id: Literal[
        "send_email",
        "phone_call",
        "webinar_invite",
    ]

    channel: Literal[
        "email",
        "phone",
    ]

    cost_inr: float = Field(
        gt=0,
        le=1000000,
    )

    eligible: bool

    requires_approval: bool

    evaluated_at: str = Field(min_length=1)

    policy_version: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_prediction_mode(self):

        if self.prediction_mode == "predictive_ml":

            if self.conversion_probability is None:

                raise ValueError(
                    "Predictive candidate requires probability"
                )

            if abs(
                self.priority_score
                - self.conversion_probability * 100
            ) > 1e-6:

                raise ValueError(
                    "Predictive score and probability disagree"
                )

        elif self.conversion_probability is not None:

            raise ValueError(
                "Heuristic candidate cannot have probability"
            )

        expected_priority = (
            "high"
            if self.priority_score >= 70
            else "medium"
            if self.priority_score >= 40
            else "low"
        )

        if self.priority != expected_priority:

            raise ValueError(
                "Priority label and score disagree"
            )

        return self
