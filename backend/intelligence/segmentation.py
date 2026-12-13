import math

from collections import Counter

import numpy as np

from .hybrid_schemas import HybridLead

from .hybrid_scoring import (
    score_lead,
    score_leads,
)


SEGMENTATION_VERSION = "growthpilot-segments-v1"

SEGMENTS = {
    "high_priority": "High-priority prospects",
    "medium_priority": "Nurture prospects",
    "low_priority": "Low-priority prospects",
    "cold_start": "Insufficient customer evidence",
    "reengagement": "Re-engagement prospects",
    "converted": "Existing customers",
    "closed_lost": "Closed-lost opportunities",
}


def assign_customer_segment(lead, scoring=None):

    lead = HybridLead.model_validate(lead)

    if scoring is None:

        scoring = score_lead(
            lead,
            include_shap=False,
        )

    if scoring["lead_id"] != lead.lead_id:
        raise ValueError("Scoring lead ID mismatch")

    if scoring["lifecycle_status"] != lead.lifecycle_status:
        raise ValueError("Scoring lifecycle mismatch")

    score = scoring["priority_score"]

    if score is not None:

        if not math.isfinite(score) or not 0 <= score <= 100:
            raise ValueError("Invalid segment priority score")

    recency = (
        lead.heuristic_features
        .days_since_last_interaction
    )

    if lead.lifecycle_status == "converted":

        segment = "converted"
        reason = "Confirmed converted customer"

    elif lead.lifecycle_status == "closed_lost":

        segment = "closed_lost"
        reason = "Opportunity explicitly closed as lost"

    elif not scoring.get("evidence_sufficient"):

        segment = "cold_start"
        reason = "Insufficient scoring evidence"

    elif recency is not None and recency >= 30:

        segment = "reengagement"
        reason = "Known inactivity of at least 30 days"

    elif score is None:

        segment = "cold_start"
        reason = "No usable priority score"

    elif score >= 70:

        segment = "high_priority"
        reason = "Operational priority score at least 70"

    elif score >= 40:

        segment = "medium_priority"
        reason = "Operational priority score from 40 to below 70"

    else:

        segment = "low_priority"
        reason = "Operational priority score below 40"

    return {
        "lead_id": lead.lead_id,
        "segment_id": segment,
        "segment_name": SEGMENTS[segment],
        "segment_reason": reason,
        "segmentation_method": "deterministic_business_rules",
        "segmentation_version": SEGMENTATION_VERSION,
        "prediction_mode": scoring["prediction_mode"],
        "conversion_probability": scoring["conversion_probability"],
        "priority_score": score,
        "priority": scoring["priority"],
        "days_since_last_interaction": recency,
        "lifecycle_status": lead.lifecycle_status,
        "email_consent": lead.email_consent,
        "phone_consent": lead.phone_consent,
        "product_id": lead.product_id,
    }


def numeric_summary(values):

    values = [
        float(value)
        for value in values
        if value is not None
    ]

    if not values:

        return {
            "known_rows": 0,
            "mean": None,
            "median": None,
            "min": None,
            "max": None,
        }

    return {
        "known_rows": len(values),
        "mean": float(np.mean(values)),
        "median": float(np.median(values)),
        "min": float(np.min(values)),
        "max": float(np.max(values)),
    }


def summarize_segments(leads, scoring_results=None):

    validated = [
        HybridLead.model_validate(lead)
        for lead in leads
    ]

    if scoring_results is None:

        scoring_results = score_leads(
            validated,
            include_shap=False,
        )

    if len(validated) != len(scoring_results):
        raise ValueError("Lead and scoring counts differ")

    ids = [lead.lead_id for lead in validated]

    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate lead IDs")

    assignments = [
        assign_customer_segment(lead, scoring)
        for lead, scoring in zip(
            validated,
            scoring_results,
        )
    ]

    lead_lookup = {
        lead.lead_id: lead
        for lead in validated
    }

    rows = []

    for segment_id, segment_name in SEGMENTS.items():

        members = [
            item for item in assignments
            if item["segment_id"] == segment_id
        ]

        predictive = [
            item for item in members
            if item["prediction_mode"] == "predictive_ml"
        ]

        heuristic = [
            item for item in members
            if item["prediction_mode"] == "heuristic"
        ]

        member_leads = [
            lead_lookup[item["lead_id"]]
            for item in members
        ]

        modes = Counter(
            item["prediction_mode"]
            for item in members
        )

        feature_distributions = {}

        for name in [
            "total_visits",
            "total_time_spent_on_website",
            "page_views_per_visit",
        ]:

            feature_distributions[name] = numeric_summary([
                getattr(lead.ml_features, name)
                for lead in member_leads
            ])

        feature_distributions["recency_days"] = numeric_summary([
            item["days_since_last_interaction"]
            for item in members
        ])

        for name in ["lead_origin", "lead_source"]:

            feature_distributions[name] = dict(
                Counter(
                    getattr(lead.ml_features, name)
                    or "unknown"
                    for lead in member_leads
                )
            )

        rows.append({
            "segment_id": segment_id,
            "segment_name": segment_name,
            "size": len(members),
            "share_pct": (
                100.0 * len(members) / len(validated)
                if validated else 0.0
            ),
            "prediction_mode_counts": dict(modes),
            "predictive_probability_summary": numeric_summary([
                item["conversion_probability"]
                for item in predictive
            ]),
            "predictive_priority_summary": numeric_summary([
                item["priority_score"]
                for item in predictive
            ]),
            "heuristic_priority_summary": numeric_summary([
                item["priority_score"]
                for item in heuristic
            ]),
            "email_consent_granted": sum(
                item["email_consent"] is True
                for item in members
            ),
            "phone_consent_granted": sum(
                item["phone_consent"] is True
                for item in members
            ),
            "feature_distributions": feature_distributions,
        })

    return {
        "segmentation_version": SEGMENTATION_VERSION,
        "method": "deterministic_business_rules",
        "total_leads": len(validated),
        "segment_count": len(SEGMENTS),
        "segments": rows,
        "assignments": assignments,
        "clustering_metrics": None,
        "limitations": [
            "Segments are operational rules, not learned clusters.",
            "Predictive and heuristic scores are summarized separately.",
            "Segment membership does not establish communication eligibility.",
            "Re-engagement inactivity threshold is a business assumption.",
        ],
    }
