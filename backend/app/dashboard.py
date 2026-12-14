"""Workspace dashboard projections from CRM and attributed campaign events."""

from collections import Counter, defaultdict
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from .campaigns import metrics
from .crm import Origin, Stage
from .database import DB

router = APIRouter(tags=["Analytics"])
Period = Literal["30d", "6m", "12m"]


class PeriodSummary(BaseModel):
    start: date
    end: date
    contacted: int
    converted_among_contacted: int
    conversion_rate: float | None
    recorded_revenue: Decimal | None
    recorded_cost: Decimal | None
    revenue_to_spend: Decimal | None = Field(
        description="Recorded conversion revenue divided by recorded campaign spend."
    )


class RevenuePoint(BaseModel):
    start: date
    previous_start: date
    revenue: Decimal | None
    previous: Decimal | None


class Source(BaseModel):
    name: str
    leads: int
    share_percent: float


class Dashboard(BaseModel):
    period: Period
    event_origin: Origin
    currency: str
    current: PeriodSummary
    previous: PeriodSummary
    revenue_series: list[RevenuePoint]
    workspace_leads: int
    active_leads: int
    stages: dict[Stage, int]
    sources: list[Source]


def bucket_starts(period: Period, today: date) -> list[date]:
    if period == "30d":
        return [today - timedelta(days=i) for i in reversed(range(60))]
    months = 12 if period == "6m" else 24
    index = today.year * 12 + today.month - 1
    return [date(i // 12, i % 12 + 1, 1) for i in range(index - months + 1, index + 1)]


def summarize(start, end, events):
    outcomes = metrics(events)
    revenue = outcomes["recorded_revenue"]
    cost = outcomes["recorded_cost"]
    ratio = None
    if revenue is not None and cost is not None and Decimal(cost) > 0:
        ratio = round(Decimal(revenue) / Decimal(cost), 4)
    return PeriodSummary(start=start, end=end, revenue_to_spend=ratio, **outcomes)


@router.get("/analytics/dashboard")
def dashboard(db: DB, period: Period = "12m", origin: Origin = "OBSERVED") -> Dashboard:
    """Compare UTC event periods through now. Monthly charts include the partial
    current month. Lead stages and source shares cover the entire workspace."""
    now = datetime.now(UTC)
    starts = bucket_starts(period, now.date())
    middle = len(starts) // 2
    buckets = defaultdict(list)
    current, previous = [], []
    for event in db.rows(
        "campaign_events",
        select="event_kind,target_uuid,amount,occurred_at",
        order="event_uuid",
        origin="eq." + origin,
        occurred_at=f"gte.{starts[0]}T00:00:00Z",
    ):
        instant = datetime.fromisoformat(event["occurred_at"]).astimezone(UTC)
        day = instant.date()
        if instant > now or day < starts[0]:
            continue
        bucket = day if period == "30d" else day.replace(day=1)
        buckets[bucket].append(event)
        if day >= starts[middle]:
            current.append(event)
        else:
            previous.append(event)

    leads = db.rows("leads", select="status,lead_source", order="lead_uuid")
    stages = Counter(row["status"] for row in leads)
    sources = Counter(row["lead_source"] or "Unknown" for row in leads)
    return Dashboard(
        period=period,
        event_origin=origin,
        currency=db.one("business_profiles")["currency"],
        current=summarize(starts[middle], now.date(), current),
        previous=summarize(starts[0], starts[middle] - timedelta(days=1), previous),
        revenue_series=[
            RevenuePoint(
                start=new,
                previous_start=old,
                revenue=metrics(buckets[new])["recorded_revenue"],
                previous=metrics(buckets[old])["recorded_revenue"],
            )
            for old, new in zip(starts[:middle], starts[middle:], strict=True)
        ],
        workspace_leads=len(leads),
        active_leads=len(leads) - stages["CONVERTED"] - stages["LOST"],
        stages=stages,
        sources=[
            Source(
                name=name, leads=count, share_percent=round(100 * count / len(leads), 2)
            )
            for name, count in sources.most_common()
        ],
    )
