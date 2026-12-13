from decimal import Decimal, ROUND_FLOOR

from .campaign_schemas import (
    CampaignCandidate,
    ProductEconomics,
)

from .action_policy import (
    ACTIONS,
    POLICY_VERSION,
)


RESPONSE_MODEL_VERSION = "growthpilot-response-v1"


RESPONSE_RATES = {
    "high": {
        "send_email": "0.04",
        "phone_call": "0.12",
        "webinar_invite": "0.08",
    },
    "medium": {
        "send_email": "0.03",
        "phone_call": "0.07",
        "webinar_invite": "0.06",
    },
    "low": {
        "send_email": "0.01",
        "phone_call": "0.02",
        "webinar_invite": "0.02",
    },
    "unknown": {
        "send_email": "0.01",
        "phone_call": "0.02",
        "webinar_invite": "0.02",
    },
    "none": {
        "send_email": "0",
        "phone_call": "0",
        "webinar_invite": "0",
    },
}


SCENARIO_MULTIPLIERS = {
    "pessimistic": Decimal("0.50"),
    "expected": Decimal("1.00"),
    "optimistic": Decimal("1.50"),
}


def as_decimal(value):

    result = Decimal(str(value))

    if not result.is_finite():

        raise ValueError("Non-finite monetary or probability value")

    return result


def money_to_paise(value):

    amount = as_decimal(value) * 100

    if amount != amount.to_integral_value():

        raise ValueError(
            "Monetary values must have at most two decimal places"
        )

    return int(amount)


def paise_to_inr(value):

    return float(
        Decimal(int(value)) / 100
    )


def validate_candidate_policy(candidate):

    candidate = CampaignCandidate.model_validate(
        candidate
    )

    if not candidate.eligible:

        raise ValueError(
            "Ineligible candidate cannot enter optimizer"
        )

    if not candidate.requires_approval:

        raise ValueError(
            "Outbound candidate must require approval"
        )

    if candidate.policy_version != POLICY_VERSION:

        raise ValueError(
            "Unexpected action policy version"
        )

    action = ACTIONS[candidate.action_id]

    if candidate.channel != action["channel"]:

        raise ValueError(
            "Candidate channel disagrees with trusted policy"
        )

    if (
        money_to_paise(candidate.cost_inr)
        != money_to_paise(action["cost_inr"])
    ):

        raise ValueError(
            "Candidate cost disagrees with trusted policy"
        )

    return candidate


def calculate_uplift(
    candidate,
    scenario="expected",
):

    candidate = CampaignCandidate.model_validate(
        candidate
    )

    if scenario not in SCENARIO_MULTIPLIERS:

        raise ValueError(
            "Unknown financial scenario"
        )

    intent = candidate.purchase_intent or "unknown"

    base = Decimal(
        RESPONSE_RATES[intent][candidate.action_id]
    )

    assumed = (
        base * SCENARIO_MULTIPLIERS[scenario]
    )

    headroom = Decimal("1")

    if candidate.prediction_mode == "predictive_ml":

        headroom = (
            Decimal("1")
            - as_decimal(
                candidate.conversion_probability
            )
        )

    adjusted = max(
        Decimal("0"),
        min(assumed, headroom),
    )

    return adjusted


def calculate_action_economics(
    candidate,
    product,
):

    candidate = validate_candidate_policy(
        candidate
    )

    product = ProductEconomics.model_validate(
        product
    )

    if candidate.product_id != product.product_id:

        raise ValueError(
            "Product economics mismatch"
        )

    cost = money_to_paise(
        candidate.cost_inr
    )

    margin = money_to_paise(
        product.contribution_margin_inr
    )

    price = money_to_paise(
        product.price_inr
    )

    scenarios = {}

    for scenario in SCENARIO_MULTIPLIERS:

        uplift = calculate_uplift(
            candidate,
            scenario,
        )

        gross_paise = int(
            (uplift * margin).to_integral_value(
                rounding=ROUND_FLOOR
            )
        )

        incremental_revenue_paise = int(
            (uplift * price).to_integral_value(
                rounding=ROUND_FLOOR
            )
        )

        net_paise = gross_paise - cost

        scenarios[scenario] = {
            "incremental_conversion_probability": float(
                uplift
            ),
            "expected_incremental_revenue_paise": (
                incremental_revenue_paise
            ),
            "expected_gross_contribution_paise": (
                gross_paise
            ),
            "expected_net_contribution_paise": (
                net_paise
            ),
            "expected_incremental_revenue_inr": (
                paise_to_inr(incremental_revenue_paise)
            ),
            "expected_gross_contribution_inr": (
                paise_to_inr(gross_paise)
            ),
            "expected_net_contribution_inr": (
                paise_to_inr(net_paise)
            ),
        }

    return {
        **candidate.model_dump(mode="json"),
        "product_name": product.name,
        "product_price_inr": product.price_inr,
        "contribution_margin_inr": (
            product.contribution_margin_inr
        ),
        "cost_paise": cost,
        "margin_paise": margin,
        "break_even_uplift": float(
            Decimal(cost) / Decimal(margin)
        ),
        "response_model_version": RESPONSE_MODEL_VERSION,
        "response_estimation_method": (
            "explicit_scenario_assumptions"
        ),
        "scenarios": scenarios,
    }
