import itertools
import json

import pytest

from backend.intelligence.campaign_schemas import (
    CampaignConfig,
)

from backend.intelligence.response_model import (
    calculate_uplift,
    calculate_action_economics,
    money_to_paise,
)

from backend.intelligence.campaign_optimizer import (
    optimize_campaign,
    prepare_campaign_candidates,
    evaluate_allocation,
)


PRODUCT = {
    "product_id": "ai_ml",
    "name": "AI/ML Professional",
    "price_inr": 24999,
    "contribution_margin_inr": 12000,
}


COSTS = {
    "send_email": 5,
    "phone_call": 120,
    "webinar_invite": 40,
}


def candidate(
    lead_id="test-001",
    action="send_email",
    intent="high",
    probability=0.4,
):

    return {
        "lead_id": lead_id,
        "product_id": "ai_ml",
        "segment_id": "medium_priority",
        "prediction_mode": "predictive_ml",
        "conversion_probability": probability,
        "priority_score": probability * 100,
        "priority": (
            "high"
            if probability >= 0.7
            else "medium"
            if probability >= 0.4
            else "low"
        ),
        "purchase_intent": intent,
        "action_id": action,
        "channel": (
            "phone"
            if action == "phone_call"
            else "email"
        ),
        "cost_inr": COSTS[action],
        "eligible": True,
        "requires_approval": True,
        "evaluated_at": "2026-12-14T00:00:00+00:00",
        "policy_version": "growthpilot-action-policy-v1",
    }


def config(**changes):

    settings = {
        "budget_inr": 500.0,
        "email_capacity": 10,
        "phone_capacity": 10,
        "webinar_capacity": 10,
        "max_selected_leads": 10,
    }

    settings.update(changes)

    return settings


def small_problem():

    return [
        candidate("a", "send_email"),
        candidate("a", "phone_call"),
        candidate("a", "webinar_invite"),
        candidate("b", "send_email", "medium"),
        candidate("b", "phone_call", "medium"),
        candidate("c", "send_email", "low"),
        candidate("c", "webinar_invite", "low"),
    ]


def brute_force_objective(
    candidates,
    products,
    settings,
):

    prepared = prepare_campaign_candidates(
        candidates,
        products,
    )

    cfg = CampaignConfig.model_validate(
        settings
    )

    scenario = cfg.objective_scenario

    best = 0

    for size in range(len(prepared) + 1):

        for subset in itertools.combinations(
            prepared,
            size,
        ):

            try:

                result = evaluate_allocation(
                    list(subset),
                    cfg,
                    prepared,
                )

            except ValueError:

                continue

            value = result[
                "scenario_results"
            ][scenario][
                "expected_net_contribution_paise"
            ]

            best = max(best, value)

    return best


def test_integer_monetary_conversion():

    assert money_to_paise(5.25) == 525

    assert money_to_paise(0) == 0


def test_excessive_monetary_precision_rejected():

    with pytest.raises(ValueError):

        money_to_paise(5.001)


def test_high_intent_email_economics():

    report = calculate_action_economics(
        candidate(),
        PRODUCT,
    )

    expected = report["scenarios"]["expected"]

    assert expected[
        "incremental_conversion_probability"
    ] == 0.04

    assert expected[
        "expected_net_contribution_inr"
    ] == 475


def test_high_intent_phone_economics():

    report = calculate_action_economics(
        candidate(action="phone_call"),
        PRODUCT,
    )

    assert report["scenarios"]["expected"][
        "expected_net_contribution_inr"
    ] == 1320


def test_probability_headroom_cap():

    row = candidate(
        action="phone_call",
        probability=0.98,
    )

    assert float(
        calculate_uplift(row)
    ) == pytest.approx(0.02)


def test_zero_probability_headroom():

    row = candidate(
        probability=1.0
    )

    assert float(
        calculate_uplift(row)
    ) == 0


def test_heuristic_not_probability():

    row = candidate()

    row["prediction_mode"] = "heuristic"
    row["conversion_probability"] = None
    row["priority_score"] = 70.0
    row["priority"] = "high"

    report = calculate_action_economics(
        row,
        PRODUCT,
    )

    assert report[
        "conversion_probability"
    ] is None

    assert report["scenarios"]["expected"][
        "incremental_conversion_probability"
    ] == 0.04


def test_invalid_heuristic_probability_rejected():

    row = candidate()

    row["prediction_mode"] = "heuristic"

    with pytest.raises(ValueError):

        calculate_action_economics(
            row,
            PRODUCT,
        )


def test_scenario_ordering():

    report = calculate_action_economics(
        candidate(),
        PRODUCT,
    )

    scenarios = report["scenarios"]

    assert (
        scenarios["pessimistic"][
            "expected_net_contribution_paise"
        ]
        <= scenarios["expected"][
            "expected_net_contribution_paise"
        ]
        <= scenarios["optimistic"][
            "expected_net_contribution_paise"
        ]
    )


def test_ineligible_candidate_rejected():

    row = candidate()

    row["eligible"] = False

    with pytest.raises(ValueError):

        optimize_campaign(
            [row],
            [PRODUCT],
        )


def test_missing_approval_rejected():

    row = candidate()

    row["requires_approval"] = False

    with pytest.raises(ValueError):

        optimize_campaign(
            [row],
            [PRODUCT],
        )


def test_tampered_cost_rejected():

    row = candidate(
        action="phone_call"
    )

    row["cost_inr"] = 1

    with pytest.raises(ValueError):

        optimize_campaign(
            [row],
            [PRODUCT],
        )


def test_tampered_channel_rejected():

    row = candidate()

    row["channel"] = "phone"

    with pytest.raises(ValueError):

        optimize_campaign(
            [row],
            [PRODUCT],
        )


def test_duplicate_candidate_rejected():

    with pytest.raises(ValueError):

        optimize_campaign(
            [candidate(), candidate()],
            [PRODUCT],
        )


def test_unknown_product_rejected():

    row = candidate()

    row["product_id"] = "unknown"

    with pytest.raises(ValueError):

        optimize_campaign(
            [row],
            [PRODUCT],
        )


def test_duplicate_products_rejected():

    with pytest.raises(ValueError):

        optimize_campaign(
            [candidate()],
            [PRODUCT, PRODUCT],
        )


def test_inconsistent_lead_attributes_rejected():

    rows = [
        candidate("a", "send_email"),
        candidate("a", "phone_call"),
    ]

    rows[1]["purchase_intent"] = "low"

    with pytest.raises(ValueError):

        optimize_campaign(
            rows,
            [PRODUCT],
        )


def test_mixed_snapshots_rejected():

    rows = [
        candidate("a"),
        candidate("b"),
    ]

    rows[1]["evaluated_at"] = (
        "2026-12-15T00:00:00+00:00"
    )

    with pytest.raises(ValueError):

        optimize_campaign(
            rows,
            [PRODUCT],
        )


def test_empty_candidate_population():

    result = optimize_campaign(
        [],
        [PRODUCT],
    )

    assert result["solver_status"] == "OPTIMAL"

    assert result["objective_value_paise"] == 0

    assert result["selected_actions"] == []


def test_zero_budget():

    result = optimize_campaign(
        small_problem(),
        [PRODUCT],
        config(budget_inr=0.0),
    )

    assert result["selected_actions"] == []

    assert result["objective_value_paise"] == 0


def test_all_non_positive_candidates_excluded():

    rows = [
        candidate(
            "a",
            "send_email",
            "none",
        ),
        candidate(
            "b",
            "phone_call",
            "none",
        ),
    ]

    result = optimize_campaign(
        rows,
        [PRODUCT],
    )

    assert result[
        "non_positive_candidates_excluded"
    ] == 2

    assert result["selected_actions"] == []


def test_one_action_per_lead():

    result = optimize_campaign(
        small_problem(),
        [PRODUCT],
    )

    ids = [
        item["lead_id"]
        for item in result["selected_actions"]
    ]

    assert len(ids) == len(set(ids))


def test_budget_enforced():

    result = optimize_campaign(
        small_problem(),
        [PRODUCT],
        config(budget_inr=50.0),
    )

    assert result["allocation"][
        "total_cost_inr"
    ] <= 50


def test_email_shared_capacity():

    rows = [
        candidate("a", "send_email"),
        candidate("b", "webinar_invite"),
    ]

    result = optimize_campaign(
        rows,
        [PRODUCT],
        config(email_capacity=1),
    )

    assert result["allocation"][
        "selected_action_count"
    ] == 1


def test_phone_capacity():

    rows = [
        candidate("a", "phone_call"),
        candidate("b", "phone_call"),
    ]

    result = optimize_campaign(
        rows,
        [PRODUCT],
        config(phone_capacity=1),
    )

    assert result["allocation"][
        "action_counts"
    ]["phone_call"] == 1


def test_webinar_capacity():

    rows = [
        candidate("a", "webinar_invite"),
        candidate("b", "webinar_invite"),
    ]

    result = optimize_campaign(
        rows,
        [PRODUCT],
        config(webinar_capacity=1),
    )

    assert result["allocation"][
        "action_counts"
    ]["webinar_invite"] == 1


def test_maximum_selected_leads():

    result = optimize_campaign(
        small_problem(),
        [PRODUCT],
        config(max_selected_leads=1),
    )

    assert result["allocation"][
        "selected_leads"
    ] == 1


@pytest.mark.parametrize(
    "budget",
    [0.0, 5.0, 45.0, 125.0, 250.0, 500.0],
)
def test_cpsat_matches_brute_force(budget):

    rows = small_problem()

    settings = config(
        budget_inr=budget,
        email_capacity=2,
        phone_capacity=1,
        webinar_capacity=1,
    )

    expected = brute_force_objective(
        rows,
        [PRODUCT],
        settings,
    )

    result = optimize_campaign(
        rows,
        [PRODUCT],
        settings,
    )

    assert result["solver_status"] == "OPTIMAL"

    assert result["objective_value_paise"] == expected

    assert result["optimality_gap_pct"] == 0


def test_independent_validator_detects_violation():

    prepared = prepare_campaign_candidates(
        small_problem(),
        [PRODUCT],
    )

    with pytest.raises(ValueError):

        evaluate_allocation(
            prepared,
            config(),
            prepared,
        )


def test_independent_validator_detects_tampering():

    prepared = prepare_campaign_candidates(
        [candidate()],
        [PRODUCT],
    )

    altered = dict(
        prepared[0]
    )

    altered["cost_paise"] = 0

    with pytest.raises(ValueError):

        evaluate_allocation(
            [altered],
            config(),
            prepared,
        )


def test_no_action_execution():

    result = optimize_campaign(
        small_problem(),
        [PRODUCT],
    )

    assert result["outreach_executed"] is False

    assert all(
        not row["execution_authorized"]
        for row in result["selected_actions"]
    )


def test_fixed_allocation_scenario_costs():

    result = optimize_campaign(
        small_problem(),
        [PRODUCT],
    )

    scenarios = result[
        "allocation"
    ]["scenario_results"]

    costs = {
        report["marketing_cost_inr"]
        for report in scenarios.values()
    }

    assert len(costs) == 1


def test_result_json_serializable():

    result = optimize_campaign(
        small_problem(),
        [PRODUCT],
    )

    assert json.dumps(
        result,
        allow_nan=False,
    )
