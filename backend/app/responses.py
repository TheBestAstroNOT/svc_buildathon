"""Public response fields. Keep storage-only columns out of API responses."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi.encoders import jsonable_encoder
from pydantic import (
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    JsonValue,
)

Stage = Literal["NEW", "CONTACTED", "QUALIFIED", "NEGOTIATION", "CONVERTED", "LOST"]
Origin = Literal["OBSERVED", "DEMO", "TEST"]
CampaignStatus = Literal[
    "DRAFT", "PLANNED", "APPROVED", "ACTIVE", "PAUSED", "COMPLETED", "CANCELLED"
]
FollowupStatus = Literal[
    "DRAFT",
    "PENDING_APPROVAL",
    "APPROVED",
    "SCHEDULED",
    "SENDING",
    "SENT",
    "FAILED",
    "CANCELLED",
]
EventKind = Literal[
    "CONTACTED",
    "DELIVERED",
    "OPENED",
    "CLICKED",
    "REPLIED",
    "CONVERTED",
    "COST",
    "BOUNCED",
    "OPTED_OUT",
]
# The Data API decoder returns Decimal even inside JSONB. Preserve JSON numbers.
Object = Annotated[dict[str, JsonValue], BeforeValidator(jsonable_encoder)]
AmountText = Annotated[str, Field(pattern=r"^-?\d+(?:\.\d+)?$")]


class Service(BaseModel):
    service: str
    docs: str
    health: str


class Health(BaseModel):
    status: Literal["healthy"]
    service: str
    version: str


class Issue(BaseModel):
    loc: list[str | int]
    type: str


class Error(BaseModel):
    detail: str | list[Issue]


class Record(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    business_uuid: UUID
    created_at: AwareDatetime


class MutableRecord(Record):
    updated_at: AwareDatetime


class BusinessResponse(MutableRecord):
    name: str
    description: str | None = None
    industry: str | None = None
    website: str | None = None
    target_audience: str | None = None
    brand_voice: str | None = None
    business_objective: str | None = None
    currency: str


class ProductResponse(MutableRecord):
    product_uuid: UUID
    name: str
    description: str | None = None
    price: float
    variable_cost: float
    contribution_margin: float
    cost_basis: Literal["ESTIMATED", "ACTUAL"]
    is_active: bool


class ImportedLead(BaseModel):
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    product_uuid: UUID | None = None
    status: Stage
    lead_source: str | None = None
    lead_origin: str | None = None
    total_visits: float | None = None
    total_time_spent_on_website: float | None = None
    page_views_per_visit: float | None = None


class LeadResponse(MutableRecord, ImportedLead):
    lead_uuid: UUID
    marketing_consent: bool
    consent_source: str | None = None
    consent_updated_at: AwareDatetime | None = None


class LeadPage(BaseModel):
    total: int
    items: list[LeadResponse]


class ImportIssue(BaseModel):
    row: int
    reason: Literal["invalid", "duplicate", "review similar name"]


class Preview(BaseModel):
    accepted: list[ImportedLead]
    issues: list[ImportIssue]


class Confirmation(BaseModel):
    inserted: int
    skipped: list[ImportIssue]


class InteractionResponse(Record):
    interaction_uuid: UUID
    lead_uuid: UUID
    followup_uuid: UUID | None = None
    occurred_at: AwareDatetime
    kind: str
    channel: str
    direction: Literal["INBOUND", "OUTBOUND", "INTERNAL"]
    summary: str | None = None
    intent: str | None = None
    origin: Origin
    source_reference: str | None = None


class FeatureContribution(BaseModel):
    model_config = ConfigDict(extra="forbid")
    feature: str
    value: float | str | None
    normalized_value: float | str | None
    contribution: float
    direction: str


class Prediction(Record):
    prediction_uuid: UUID
    lead_uuid: UUID
    scored_at: AwareDatetime
    feature_snapshot: Object
    prediction_mode: Literal["MODEL", "HEURISTIC", "VALIDATION_ERROR"]
    conversion_probability: float | None = Field(None, ge=0, le=1)
    priority_score: float | None = None
    priority_category: str | None = None
    segment: str | None = None
    model_version: str | None = None
    # Historic engines can return a feature map or a different list structure.
    feature_contributions: Annotated[
        list[FeatureContribution] | list[JsonValue] | dict[str, JsonValue] | None,
        BeforeValidator(jsonable_encoder),
    ] = None
    explanation_scale: str | None = None
    recommended_action: Object | None = None
    validation_domain: str | None = None
    provenance: Object
    error_message: str | None = None


class CampaignResponse(MutableRecord):
    campaign_uuid: UUID
    name: str
    objective: str
    budget: float
    status: CampaignStatus
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None
    optimiser_version: str | None = None
    assumptions: Object | None = None
    risk_summary: Object | None = None


class Target(Record):
    target_uuid: UUID
    campaign_uuid: UUID
    lead_uuid: UUID
    product_uuid: UUID
    prediction_uuid: UUID | None = None
    action: str
    channel: str
    estimated_cost: float
    margin_snapshot: float
    expected_contribution: float | None = None


class EventResponse(Record):
    event_uuid: UUID
    campaign_uuid: UUID
    target_uuid: UUID | None = None
    followup_uuid: UUID | None = None
    event_kind: EventKind
    occurred_at: AwareDatetime
    amount: float | None = None
    origin: Origin
    external_reference: str | None = None
    deduplication_key: str


class Outcomes(BaseModel):
    contacted: int
    converted_among_contacted: int
    conversion_rate: float | None
    recorded_revenue: AmountText | None
    recorded_cost: AmountText | None


class Performance(BaseModel):
    origin: Origin
    budget: float
    targets: int
    estimated_cost: AmountText | None
    outcomes: Outcomes


class CampaignReport(Performance):
    campaign_uuid: UUID
    name: str
    status: CampaignStatus


class Overview(BaseModel):
    workspace_leads: int
    funnel: dict[Stage, int]
    sources: dict[str, int]
    followups: dict[FollowupStatus, int]
    event_origin: Origin
    interactions_by_kind: dict[str, int]
    outcomes: Outcomes


class Upload(BaseModel):
    document_uuid: UUID
    characters: int


class Document(BaseModel):
    document_uuid: UUID
    title: str
    version: int
    status: Literal["PENDING", "READY", "FAILED", "ARCHIVED"]
    created_at: AwareDatetime


class Quality(BaseModel):
    model_config = ConfigDict(extra="forbid")
    flags: list[str]
    requires_human_review: bool


class Reference(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_uuid: UUID
    title: str | None
    version: int
    offset: int


class Draft(MutableRecord):
    source_references: list[Reference | Object]
    quality_report: Quality | Object | None = None
    scheduled_at: AwareDatetime | None = None


class Post(Draft):
    post_uuid: UUID
    campaign_uuid: UUID | None = None
    product_uuid: UUID | None = None
    platform: str
    content_type: str
    title: str | None = None
    content: str
    hashtags: list[str] | None = None
    published_at: AwareDatetime | None = None
    status: Literal[
        "DRAFT", "PENDING_APPROVAL", "APPROVED", "SCHEDULED", "PUBLISHED", "CANCELLED"
    ]


class Followup(Draft):
    followup_uuid: UUID
    lead_uuid: UUID
    target_uuid: UUID | None = None
    channel: Literal["EMAIL", "SMS", "WHATSAPP"]
    subject: str | None = None
    body: str
    status: FollowupStatus
    approved_by: UUID | None = None
    approved_at: AwareDatetime | None = None
    claimed_at: AwareDatetime | None = None
    attempts: int
    idempotency_key: UUID
    provider_message_id: str | None = None
    sent_at: AwareDatetime | None = None
    is_test: bool
    failure_reason: str | None = None


class BatchDrafts(BaseModel):
    created: list[Followup]
    skipped_existing: list[UUID]


class QueueSummary(BaseModel):
    checked_at: AwareDatetime
    scheduled: int
    due: int
    next_scheduled_at: AwareDatetime | None
    sending: int
    review_required: list[UUID]
    failed: int
