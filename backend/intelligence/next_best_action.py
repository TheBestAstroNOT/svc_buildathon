from .hybrid_schemas import HybridLead

from .hybrid_scoring import score_lead

from .segmentation import assign_customer_segment

from .action_schemas import ContactState

from .action_eligibility import (
    enumerate_action_candidates,
)

from .action_policy import (
    POLICY_VERSION,
    SEGMENT_PREFERENCES,
    MARKETING_ACTIONS,
)


RECOMMENDATION_VERSION = "growthpilot-nba-v1"


ACTION_REASONS = {
    "send_email": (
        "Low-cost personalized communication "
        "is preferred by the current segment policy."
    ),
    "phone_call": (
        "Direct counselling is preferred for "
        "this assessed customer segment."
    ),
    "webinar_invite": (
        "Educational engagement through a webinar "
        "is preferred by the current segment policy."
    ),
    "collect_information": (
        "Insufficient evidence is available. "
        "Review internal CRM information before outreach."
    ),
    "no_action": (
        "No preferred outbound or internal action "
        "is currently suitable."
    ),
}


def recommend_next_action(
    lead,
    contact_state,
    scoring=None,
):

    lead = HybridLead.model_validate(lead)

    state = ContactState.model_validate(
        contact_state
    )

    if lead.lead_id != state.lead_id:
        raise ValueError("Contact state lead ID mismatch")

    if scoring is None:

        scoring = score_lead(
            lead,
            include_shap=False,
        )

    segment = assign_customer_segment(
        lead,
        scoring,
    )

    segment_id = segment["segment_id"]

    candidates = enumerate_action_candidates(
        lead,
        state,
        segment_id,
    )

    lookup = {
        candidate["action_id"]: candidate
        for candidate in candidates
    }

    preferences = SEGMENT_PREFERENCES[
        segment_id
    ]

    ranked = [
        lookup[action_id]
        for action_id in preferences
        if lookup[action_id]["eligible"]
    ]

    if not ranked:
        raise RuntimeError(
            "No valid fallback action available"
        )

    selected = ranked[0]

    eligible_marketing = [
        candidate
        for candidate in candidates
        if (
            candidate["action_id"] in MARKETING_ACTIONS
            and candidate["eligible"]
        )
    ]

    blocked_marketing = [
        candidate
        for candidate in candidates
        if (
            candidate["action_id"] in MARKETING_ACTIONS
            and not candidate["eligible"]
        )
    ]

    if selected["is_outbound"]:

        execution_status = "approval_required"

    elif selected["action_id"] == "collect_information":

        execution_status = "internal_task_proposed"

    else:

        execution_status = "no_outreach"

    return {
        "lead_id": lead.lead_id,
        "segment_id": segment_id,
        "prediction_mode": scoring["prediction_mode"],
        "conversion_probability": scoring[
            "conversion_probability"
        ],
        "priority_score": scoring["priority_score"],
        "priority": scoring["priority"],
        "recommended_action": selected["action_id"],
        "recommended_action_label": selected[
            "action_label"
        ],
        "recommended_action_cost_inr": selected[
            "cost_inr"
        ],
        "recommendation_reason": ACTION_REASONS[
            selected["action_id"]
        ],
        "requires_approval": selected[
            "requires_approval"
        ],
        "execution_status": execution_status,
        "eligible_marketing_actions": eligible_marketing,
        "blocked_marketing_actions": blocked_marketing,
        "ranked_policy_actions": [
            candidate["action_id"]
            for candidate in ranked
        ],
        "all_action_candidates": candidates,
        "evaluated_at": state.as_of.isoformat(),
        "recommendation_version": RECOMMENDATION_VERSION,
        "policy_version": POLICY_VERSION,
        "estimated_incremental_conversion_probability": None,
        "expected_incremental_profit_inr": None,
        "warnings": [
            "Recommendation is a deterministic business policy.",
            "Action costs are demonstration assumptions.",
            "Conversion propensity is not causal marketing uplift.",
            "No outreach is executed by this module.",
            "Backend must recheck current eligibility before execution.",
        ],
    }
