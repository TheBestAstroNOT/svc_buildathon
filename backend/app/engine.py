"""Boundary between workspace records and the team's intelligence package."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import HTTPException
from pydantic import Field

from .config import settings
from .crm import Input


class Evidence(Input):
    purchase_intent: Literal["high", "medium", "low", "none"] | None = None
    engagement_level: Literal["high", "medium", "low", "none"] | None = None
    product_suitability: Literal["strong", "moderate", "weak", "none"] | None = None
    response_behavior: (
        Literal["positive", "neutral", "negative", "no_response"] | None
    ) = None
    days_since_last_interaction: int | None = Field(None, ge=0, strict=True)


def contact_states(db, leads, exclude=None):
    """Use a common policy snapshot. Unverified or ambiguous history blocks outreach."""
    instant = datetime.now(UTC)
    verified = str(settings.verified_history_business_uuid) == db.business
    states = {
        key: {
            "lead_id": key,
            "as_of": instant,
            "global_opt_out": not row["marketing_consent"],
            "history_verified": verified,
            "pending_outreach": False,
            "completed_contacts": [],
        }
        for key, row in leads.items()
    }
    if not verified:
        return states
    scope = {"lead_uuid": "in.(" + ",".join(leads) + ")"} if len(leads) <= 100 else {}
    jobs = db.rows(
        "followups",
        order="followup_uuid",
        select="lead_uuid,followup_uuid,status,target_uuid,sent_at",
        status="in.(PENDING_APPROVAL,APPROVED,SCHEDULED,SENDING,SENT)",
        **scope,
    )
    sent = set()
    actions = {}
    if any(j["status"] == "SENT" and j["target_uuid"] for j in jobs):
        actions = {
            r["target_uuid"]: r["action"]
            for r in db.rows(
                "campaign_targets",
                select="target_uuid,action",
                order="target_uuid",
                **scope,
            )
        }

    def record(state, event, action, at):
        if action not in ("send_email", "webinar_invite", "phone_call") or not at:
            state["history_verified"] = False
        else:
            state["completed_contacts"].append(
                {"event_id": event, "action": action, "occurred_at": at}
            )

    for job in jobs:
        state = states.get(job["lead_uuid"])
        if not state or job["followup_uuid"] == exclude:
            continue
        if job["status"] != "SENT":
            state["pending_outreach"] = True
            continue
        sent.add(job["followup_uuid"])
        record(
            state,
            job["followup_uuid"],
            actions.get(job["target_uuid"]) if job["target_uuid"] else "send_email",
            job["sent_at"],
        )
    for row in db.rows(
        "interactions",
        direction="eq.OUTBOUND",
        order="interaction_uuid",
        select="interaction_uuid,lead_uuid,kind,followup_uuid,occurred_at",
        **scope,
    ):
        state = states.get(row["lead_uuid"])
        if state and row["followup_uuid"] not in sent:
            record(
                state, row["interaction_uuid"], row["kind"].lower(), row["occurred_at"]
            )
    # CONTACTED can also be recorded without an interaction. Apply the longest
    # policy window and avoid counting a linked sent follow-up a second time.
    events = db.rows(
        "campaign_events",
        order="event_uuid",
        event_kind="eq.CONTACTED",
        occurred_at="gte." + (instant - timedelta(days=14)).isoformat(),
        select="target_uuid,followup_uuid",
    )
    unmatched = {e["target_uuid"] for e in events if e["followup_uuid"] not in sent}
    if unmatched:
        for t in db.rows(
            "campaign_targets",
            order="target_uuid",
            select="target_uuid,lead_uuid",
            **scope,
        ):
            if t["target_uuid"] in unmatched and t["lead_uuid"] in states:
                states[t["lead_uuid"]]["history_verified"] = False
    return states


def hybrid(row, evidence, features=None):
    return {
        "lead_id": row["lead_uuid"],
        "product_id": row["product_uuid"],
        "lifecycle_status": {"CONVERTED": "converted", "LOST": "closed_lost"}.get(
            row["status"], "prospect"
        ),
        "email_consent": row["marketing_consent"],
        "phone_consent": None,
        "ml_features": features or {},
        "heuristic_features": evidence,
    }


def predict(payload):
    from intelligence.hybrid_scoring import score_lead
    from intelligence.next_best_action import recommend_next_action

    lead = hybrid(payload["lead"], payload["evidence"], payload["features"])
    lead["ml_context_compatible"] = payload["compatible"]
    if lead["lifecycle_status"] != "prospect":
        raise HTTPException(422, "Only active prospects can be scored")
    try:
        result = score_lead(lead, include_shap=True)
    except (OSError, KeyError, RuntimeError, ValueError, EOFError):
        raise HTTPException(
            503, "Check the trusted model bundle, metadata and input compatibility"
        ) from None
    action = recommend_next_action(lead, payload["state"], scoring=result)
    mode = {"predictive_ml": "MODEL", "heuristic": "HEURISTIC"}[
        result["prediction_mode"]
    ]
    explanation = result["shap_explanation"] or {}
    provenance = {
        k: result[k]
        for k in (
            "warnings",
            "routing_version",
            "routing_reason",
            "evidence_sufficient",
            "evidence_coverage",
            "scoring_factors",
        )
    }
    provenance.update(
        evidence=payload["evidence"],
        product_uuid=lead["product_id"],
        explanation={
            k: explanation[k]
            for k in ("method", "base_value", "calibration_method", "raw_model_output")
            if k in explanation
        },
    )
    return {
        "prediction_mode": mode,
        "conversion_probability": result["conversion_probability"],
        "priority_score": result["priority_score"],
        "priority_category": result["priority"],
        "segment": action["segment_id"],
        "model_version": result["model_version"] or result["heuristic_version"],
        "feature_contributions": explanation.get("contributions"),
        "explanation_scale": explanation["output_scale"]
        if mode == "MODEL"
        else "heuristic_points",
        "recommended_action": action,
        "validation_domain": result["validation_scope"],
        "provenance": provenance,
    }


def eligible(row, state, pred):
    from intelligence.action_eligibility import enumerate_action_candidates

    details = pred.get("provenance") or {}
    if (
        not details.get("evidence_sufficient")
        or details.get("product_uuid") != row["product_uuid"]
        or not isinstance(details.get("evidence"), dict)
    ):
        return []
    lead = hybrid(row, details["evidence"])
    return [
        a
        for a in enumerate_action_candidates(lead, state, pred["segment"])
        if a["eligible"] and a["channel"] == "email" and a["requires_approval"]
    ]


def optimise(payload):
    from intelligence.campaign_optimizer import optimize_campaign
    from intelligence.financial_risk import RISK_MODEL_VERSION, analytical_risk

    products = {}
    candidates = []
    for item in payload["candidates"]:
        pred = item["prediction"]
        row = item["lead"]
        product = item["product"]
        for action in eligible(row, item["state"], pred):
            products[item["product_uuid"]] = {
                "product_id": item["product_uuid"],
                "name": product["name"],
                "price_inr": float(product["price"]),
                "contribution_margin_inr": float(item["margin"]),
            }
            fields = {
                k: action[k]
                for k in (
                    "lead_id",
                    "action_id",
                    "channel",
                    "cost_inr",
                    "eligible",
                    "requires_approval",
                    "evaluated_at",
                    "policy_version",
                )
            }
            candidates.append(
                dict(
                    **fields,
                    product_id=item["product_uuid"],
                    segment_id=pred["segment"],
                    prediction_mode="predictive_ml"
                    if pred["prediction_mode"] == "MODEL"
                    else "heuristic",
                    conversion_probability=pred["conversion_probability"],
                    priority_score=pred["priority_score"],
                    priority=pred["priority_category"],
                    purchase_intent=pred["provenance"]["evidence"].get(
                        "purchase_intent"
                    ),
                )
            )
    if not candidates:
        raise HTTPException(
            409,
            "No eligible email actions. Check history verification, evidence, pending jobs and consent.",
        )
    plan = optimize_campaign(
        candidates,
        list(products.values()),
        {"budget_inr": float(payload["campaign"]["budget"]), "phone_capacity": 0},
    )
    selected = plan["selected_actions"]
    if not plan["has_solver_solution"] or not selected:
        raise HTTPException(409, "No funded, profitable allocation found")
    assumptions = {
        k: plan[k]
        for k in (
            "policy_version",
            "response_model_version",
            "solver_status",
            "campaign_config",
            "limitations",
            "eligibility_snapshot",
        )
    }
    return {
        "optimiser_version": plan["optimizer_version"],
        "assumptions": assumptions,
        "risk_summary": dict(version=RISK_MODEL_VERSION, **analytical_risk(selected)),
        "targets": [
            {
                "lead_uuid": r["lead_id"],
                "product_uuid": r["product_id"],
                "action": r["action_id"],
                "channel": r["channel"].upper(),
                "estimated_cost": Decimal(r["cost_paise"]) / 100,
                "expected_contribution": Decimal(
                    r["scenarios"]["expected"]["expected_net_contribution_paise"]
                )
                / 100,
            }
            for r in selected
        ],
    }
