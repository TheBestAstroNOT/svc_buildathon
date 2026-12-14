"""Model and optimiser implementations are injected at app.state, never synthesized."""

from collections import Counter, defaultdict
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import AwareDatetime, Field, ValidationError, model_validator

from . import engine
from .config import settings
from .crm import Features, Input, Money, Origin, Text
from .database import DB

router = APIRouter(tags=["Intelligence and campaigns"])


class Prediction(Input):
    prediction_mode: Literal["MODEL", "HEURISTIC"]
    conversion_probability: float | None = Field(None, ge=0, le=1)
    priority_score: float = Field(ge=0, le=100)
    priority_category: Text
    segment: Text | None = None
    model_version: Text
    feature_contributions: dict | list | None = None
    explanation_scale: Text
    recommended_action: dict
    validation_domain: Text
    provenance: dict

    @model_validator(mode="after")
    def validate_mode(self):
        if self.prediction_mode == "HEURISTIC" and (
            self.conversion_probability is not None
            or self.feature_contributions is not None
        ):
            raise ValueError("Heuristics cannot report probabilities or SHAP")
        return self


class Campaign(Input):
    name: Text
    objective: Text
    budget: Money
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None


class Selection(Input):
    lead_uuid: UUID
    product_uuid: UUID
    prediction_uuid: UUID | None = None
    action: Text
    channel: Text
    estimated_cost: Money
    expected_contribution: Decimal | None = None


class Plan(Input):
    optimiser_version: Text
    assumptions: dict
    risk_summary: dict
    targets: list[Selection] = Field(min_length=1, max_length=1000)


def invoke(request, name, payload, schema):
    engine = getattr(request.app.state, name, None)
    if engine is None:
        raise HTTPException(503, f"{name} adapter is not connected")
    try:
        return schema.model_validate(engine(payload))
    except ImportError:
        raise HTTPException(
            503, "Install the intelligence package and dependencies"
        ) from None
    except ValidationError:
        raise HTTPException(502, "Intelligence response violates contract") from None
    except ValueError:
        raise HTTPException(422, "Inputs outside supported domain") from None


def snapshot(row):
    return Features.model_validate(
        {k: row[k] for k in Features.model_fields}
    ).model_dump()


def predict_rows(request, db, rows, evidence):
    native = getattr(request.app.state, "predictor", None) is engine.predict
    states = engine.contact_states(db, rows) if native else {}
    predictions = []
    for uid, row in rows.items():
        features = snapshot(row)
        payload = {"lead_uuid": uid, "features": features}
        if native:
            payload.update(
                lead=row,
                state=states[uid],
                evidence=evidence.get(UUID(uid), engine.Evidence()).data(),
                compatible=str(settings.ml_compatible_business_uuid) == db.business,
            )
        result = invoke(request, "predictor", payload, Prediction)
        predictions.append(
            dict(
                result.model_dump(mode="json"), lead_uuid=uid, feature_snapshot=features
            )
        )
    return predictions


@router.post("/predictions/{uid}/score")
def score(uid: UUID, db: DB, request: Request, evidence: engine.Evidence | None = None):
    db.require()
    row = db.one("leads", lead_uuid=uid)
    predictions = predict_rows(
        request, db, {str(uid): row}, {uid: evidence} if evidence else {}
    )
    return db.insert("lead_predictions", predictions[0])


@router.get("/predictions/{uid}/history")
def scores(uid: UUID, db: DB):
    return db.rows(
        "lead_predictions",
        lead_uuid=f"eq.{uid}",
        order="scored_at.desc,prediction_uuid",
    )


class Batch(Input):
    lead_uuids: list[UUID] = Field(min_length=1, max_length=100)
    evidence: dict[UUID, engine.Evidence] = Field(default_factory=dict, max_length=100)


@router.post("/predictions/batch")
def batch(body: Batch, db: DB, request: Request):
    db.require()
    if set(body.evidence) - set(body.lead_uuids):
        raise HTTPException(422, "Evidence must belong to a requested lead")
    ids = list(dict.fromkeys(map(str, body.lead_uuids)))
    rows = db.rows(
        "leads",
        select="lead_uuid,status,product_uuid,marketing_consent,"
        + ",".join(Features.model_fields),
        lead_uuid="in.(" + ",".join(ids) + ")",
        order="lead_uuid",
    )
    by_id = {r["lead_uuid"]: r for r in rows}
    if set(ids) - by_id.keys():
        raise HTTPException(404, "Lead not found in this workspace")
    predictions = predict_rows(
        request, db, {uid: by_id[uid] for uid in ids}, body.evidence
    )
    return db.insert("lead_predictions", predictions)


@router.post("/campaigns")
def new_campaign(body: Campaign, db: DB):
    return db.insert("campaigns", body.data())


@router.get("/campaigns")
def campaigns(db: DB):
    return db.rows("campaigns", order="created_at.desc,campaign_uuid")


@router.post("/campaigns/{uid}/optimise")
def optimise(uid: UUID, db: DB, request: Request):
    db.require()
    campaign = db.one("campaigns", campaign_uuid=uid, status="DRAFT")
    products = {
        p["product_uuid"]: p
        for p in db.rows("products", is_active="eq.true", order="product_uuid")
    }
    leads = {
        r["lead_uuid"]: r
        for r in db.rows(
            "leads",
            marketing_consent="eq.true",
            status="not.in.(CONVERTED,LOST)",
            order="lead_uuid",
        )
        if r["product_uuid"] in products
    }
    latest = {}
    for r in db.rows("lead_predictions", order="scored_at.desc,prediction_uuid"):
        if r["lead_uuid"] in leads:
            latest.setdefault(r["lead_uuid"], r)
    candidates = {}
    for lid, r in leads.items():
        pred = latest.get(lid)
        if not pred or pred["prediction_mode"] not in ("MODEL", "HEURISTIC"):
            continue
        try:
            previous = snapshot(pred["feature_snapshot"])
        except (KeyError, TypeError, ValidationError):
            # Incomplete historic snapshots cannot establish score freshness.
            continue
        if snapshot(r) == previous:
            candidates[lid] = {
                "lead_uuid": lid,
                "product_uuid": r["product_uuid"],
                "prediction": pred,
                "margin": products[r["product_uuid"]]["contribution_margin"],
            }
    if not candidates:
        raise HTTPException(409, "No eligible prospects with current scores")
    if getattr(request.app.state, "optimiser", None) is engine.optimise:
        if db.one("business_profiles")["currency"] != "INR":
            raise HTTPException(422, "The campaign solver requires INR economics")
        states = engine.contact_states(db, {key: leads[key] for key in candidates})
        for key, item in candidates.items():
            item.update(
                lead=leads[key],
                state=states[key],
                product=products[item["product_uuid"]],
            )
    plan = invoke(
        request,
        "optimiser",
        {"campaign": campaign, "candidates": list(candidates.values())},
        Plan,
    )
    if sum(t.estimated_cost for t in plan.targets) > Decimal(str(campaign["budget"])):
        raise HTTPException(422, "Plan exceeds campaign budget")
    targets = []
    selected = set()
    for target in plan.targets:
        key = (target.lead_uuid, target.product_uuid, target.action)
        if key in selected:
            raise HTTPException(422, "Duplicate allocation")
        selected.add(key)
        match = candidates.get(str(target.lead_uuid))
        if (
            not match
            or match["product_uuid"] != str(target.product_uuid)
            or (
                target.prediction_uuid
                and str(target.prediction_uuid)
                != match["prediction"]["prediction_uuid"]
            )
        ):
            raise HTTPException(422, "Ineligible allocation")
        targets.append(
            {
                **target.model_dump(mode="json"),
                "campaign_uuid": str(uid),
                "prediction_uuid": match["prediction"]["prediction_uuid"],
                "margin_snapshot": str(match["margin"]),
            }
        )
    # Claim this draft once. Never reallocate an existing plan on retry.
    db.update(
        "campaigns",
        dict(plan.model_dump(mode="json", exclude={"targets"}), status="PLANNED"),
        campaign_uuid=f"eq.{uid}",
        status="eq.DRAFT",
    )
    try:
        return db.insert("campaign_targets", targets)
    except HTTPException:
        db.audit("ALLOCATION_REVIEW_REQUIRED", "campaigns", uid)
        raise


@router.get("/campaigns/{uid}/targets")
def targets(uid: UUID, db: DB):
    return db.rows("campaign_targets", campaign_uuid=f"eq.{uid}", order="target_uuid")


class Event(Input):
    target_uuid: UUID | None = None
    event_kind: Literal[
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
    amount: Money | None = None
    origin: Origin
    deduplication_key: Text


@router.post("/campaigns/{uid}/events")
def event(uid: UUID, body: Event, db: DB):
    db.require(owner=True)
    if body.event_kind != "COST" and not body.target_uuid:
        raise HTTPException(422, "Target required")
    if body.event_kind == "COST" and body.amount is None:
        raise HTTPException(422, "Cost amount required")
    if body.event_kind == "OPTED_OUT" and body.origin == "OBSERVED":
        target = db.one(
            "campaign_targets", campaign_uuid=uid, target_uuid=body.target_uuid
        )
        db.update(
            "leads",
            {
                "marketing_consent": False,
                "consent_source": "OPT_OUT",
                "consent_updated_at": "now",
            },
            lead_uuid="eq." + target["lead_uuid"],
        )
    row = db.insert("campaign_events", dict(body.data(), campaign_uuid=str(uid)))
    db.audit("EVENT_RECORDED", "campaign_events", row["event_uuid"])
    return row


@router.post("/campaigns/{uid}/approve")
def approve(uid: UUID, db: DB):
    db.require(owner=True)
    if not targets(uid, db):
        raise HTTPException(409, "No targets")
    row = db.update(
        "campaigns",
        {"status": "APPROVED"},
        campaign_uuid=f"eq.{uid}",
        status="eq.PLANNED",
    )
    db.audit("APPROVED", "campaigns", uid)
    return row


def metrics(events):
    def total(kind):
        values = [e["amount"] for e in events if e["event_kind"] == kind]
        if not values or None in values:
            return None
        return str(sum(Decimal(str(v)) for v in values))

    contacted = {e["target_uuid"] for e in events if e["event_kind"] == "CONTACTED"}
    converted = {e["target_uuid"] for e in events if e["event_kind"] == "CONVERTED"}
    return {
        "contacted": len(contacted),
        "converted_among_contacted": len(contacted & converted),
        "conversion_rate": len(contacted & converted) / len(contacted)
        if contacted
        else None,
        "recorded_revenue": total("CONVERTED"),
        "recorded_cost": total("COST"),
    }


def campaign_report(campaign, plan, events, origin):
    return {
        "origin": origin,
        "budget": campaign["budget"],
        "targets": len(plan),
        "estimated_cost": str(sum(Decimal(str(t["estimated_cost"])) for t in plan))
        if plan
        else None,
        "outcomes": metrics(events),
    }


@router.get("/campaigns/{uid}/performance")
def performance(uid: UUID, db: DB, origin: Origin = "OBSERVED"):
    campaign = db.one("campaigns", campaign_uuid=uid)
    events = db.rows(
        "campaign_events",
        campaign_uuid=f"eq.{uid}",
        origin="eq." + origin,
        order="event_uuid",
    )
    return campaign_report(campaign, targets(uid, db), events, origin)


@router.get("/analytics/campaigns")
def campaign_breakdown(db: DB, origin: Origin = "OBSERVED"):
    """Compare workspace plans with outcomes from a single event origin."""
    plans, events = defaultdict(list), defaultdict(list)
    for target in db.rows(
        "campaign_targets", select="campaign_uuid,estimated_cost", order="target_uuid"
    ):
        plans[target["campaign_uuid"]].append(target)
    for event in db.rows(
        "campaign_events",
        select="campaign_uuid,target_uuid,event_kind,amount",
        origin="eq." + origin,
        order="event_uuid",
    ):
        events[event["campaign_uuid"]].append(event)
    reports = []
    for campaign in db.rows(
        "campaigns", select="campaign_uuid,name,status,budget", order="campaign_uuid"
    ):
        uid = campaign["campaign_uuid"]
        reports.append(
            {**campaign, **campaign_report(campaign, plans[uid], events[uid], origin)}
        )
    return reports


@router.get("/analytics/overview")
def overview(db: DB, origin: Origin = "OBSERVED"):
    leads = db.rows("leads", select="status,lead_source", order="lead_uuid")
    events = db.rows("campaign_events", origin="eq." + origin, order="event_uuid")
    return {
        "workspace_leads": len(leads),
        "funnel": Counter(l["status"] for l in leads),
        "sources": Counter(l["lead_source"] or "Unknown" for l in leads),
        "followups": Counter(
            f["status"]
            for f in db.rows("followups", select="status", order="followup_uuid")
        ),
        "event_origin": origin,
        "interactions_by_kind": Counter(
            row["kind"]
            for row in db.rows(
                "interactions",
                select="kind",
                origin="eq." + origin,
                order="interaction_uuid",
            )
        ),
        "outcomes": metrics(events),
    }
