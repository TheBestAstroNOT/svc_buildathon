import pandas as pd

from .config import CORE_FEATURES

from .hybrid_schemas import HybridLead

from .heuristic_scoring import score_heuristic

from .predictor import (
    load_model,
    prepare_features,
    get_known_categories,
    predict_batch,
)

from .explainability import explain_prediction


ROUTING_VERSION = "growthpilot-routing-v1"

MAX_HYBRID_BATCH = 5000


def determine_prediction_mode(lead):

    lead = HybridLead.model_validate(lead)

    if not lead.lead_id.strip():
        raise ValueError("Lead ID cannot be empty")

    if lead.lifecycle_status != "prospect":

        return {
            "mode": "not_applicable",
            "reason": "Lead is not an active prospect",
        }

    if not lead.ml_context_compatible:

        return {
            "mode": "heuristic",
            "reason": "ML context compatibility not established",
        }

    row = prepare_features(
        lead.ml_features
    ).iloc[0]

    for name in CORE_FEATURES[:2]:

        value = row[name]

        if (
            pd.isna(value)
            or str(value).lower() == "__missing__"
        ):

            return {
                "mode": "heuristic",
                "reason": f"Missing acquisition feature: {name}",
            }

    if pd.isna(
        row["total_time_spent_on_website"]
    ):

        return {
            "mode": "heuristic",
            "reason": "Website engagement duration unavailable",
        }

    if (
        pd.isna(row["total_visits"])
        and pd.isna(row["page_views_per_visit"])
    ):

        return {
            "mode": "heuristic",
            "reason": "Insufficient numerical engagement evidence",
        }

    known = get_known_categories(
        load_model()
    )

    for name in CORE_FEATURES[:2]:

        if str(row[name]) not in known[name]:

            return {
                "mode": "heuristic",
                "reason": f"Unseen acquisition category: {name}",
            }

    return {
        "mode": "predictive_ml",
        "reason": "Required compatible ML evidence is available",
    }


def make_inactive_response(lead):

    return {
        "lead_id": lead.lead_id,
        "prediction_mode": "not_applicable",
        "conversion_probability": None,
        "priority_score": None,
        "priority": "not_applicable",
        "model_version": None,
        "validation_scope": "lifecycle_policy",
        "warnings": [
            "Lead is not an active conversion prospect."
        ],
    }


def score_leads(leads, include_shap=False):

    if not isinstance(leads, (list, tuple)):
        raise TypeError("Expected a list of leads")

    if len(leads) > MAX_HYBRID_BATCH:
        raise ValueError("Hybrid batch size limit exceeded")

    validated = [
        HybridLead.model_validate(lead)
        for lead in leads
    ]

    ids = [lead.lead_id for lead in validated]

    if any(not lead_id.strip() for lead_id in ids):
        raise ValueError("Empty lead ID")

    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate lead IDs")

    routes = [
        determine_prediction_mode(lead)
        for lead in validated
    ]

    requests = []

    for lead, route in zip(validated, routes):

        if route["mode"] == "predictive_ml":

            requests.append({
                "lead_id": lead.lead_id,
                "features": lead.ml_features.model_dump(),
            })

    predictions = {
        item["lead_id"]: item
        for item in predict_batch(requests)
    }

    output = []

    for lead, route in zip(validated, routes):

        mode = route["mode"]

        if mode == "predictive_ml":

            result = predictions[lead.lead_id]

            result["heuristic_version"] = None
            result["evidence_coverage"] = None
            result["evidence_sufficient"] = True
            result["scoring_factors"] = []

            if include_shap:

                result["shap_explanation"] = (
                    explain_prediction(
                        lead.ml_features,
                        lead_id=lead.lead_id,
                    )
                )

            else:

                result["shap_explanation"] = None

        elif mode == "heuristic":

            result = score_heuristic(
                lead.heuristic_features
            )

            result["lead_id"] = lead.lead_id
            result["shap_explanation"] = None

        else:

            result = make_inactive_response(lead)

            result["heuristic_version"] = None
            result["evidence_coverage"] = None
            result["evidence_sufficient"] = None
            result["scoring_factors"] = []
            result["shap_explanation"] = None

        result["routing_version"] = ROUTING_VERSION
        result["routing_reason"] = route["reason"]
        result["lifecycle_status"] = lead.lifecycle_status

        output.append(result)

    return output


def score_lead(lead, include_shap=False):

    return score_leads(
        [lead],
        include_shap=include_shap,
    )[0]
