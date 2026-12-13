from pydantic import BaseModel, ConfigDict, Field


class LeadFeatures(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
        strict=True,
    )

    lead_origin: str | None = None

    lead_source: str | None = None

    total_visits: float | None = Field(
        default=None,
        ge=0,
    )

    total_time_spent_on_website: float | None = Field(
        default=None,
        ge=0,
    )

    page_views_per_visit: float | None = Field(
        default=None,
        ge=0,
    )


class PredictionRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
    )

    lead_id: str

    features: LeadFeatures


class FeatureContribution(BaseModel):

    feature: str

    value: str | float | None

    contribution: float

    direction: str


class PredictionResponse(BaseModel):

    lead_id: str

    prediction_mode: str

    conversion_probability: float | None = Field(
        default=None,
        ge=0,
        le=1,
    )

    priority_score: float | None = Field(
        default=None,
        ge=0,
        le=100,
    )

    priority: str

    model_version: str | None = None

    validation_scope: str

    warnings: list[str] = Field(
        default_factory=list
    )
