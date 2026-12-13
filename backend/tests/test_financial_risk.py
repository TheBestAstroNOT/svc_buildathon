import json

import numpy as np
import pytest

from backend.intelligence.financial_risk import (
    analytical_risk,
    simulate_campaign,
    summarize_simulation,
    break_even_response_multiplier,
)

from backend.intelligence.response_model import (
    calculate_action_economics,
)

from backend.intelligence.risk_aware_optimizer import (
    compare_risk_strategies,
)


PRODUCT = {
    "product_id": "ai_ml",
    "name": "AI/ML Professional",
    "price_inr": 24999,
    "contribution_margin_inr": 12000,
}


def candidate(
    lead_id="risk-test-001",
    action="send_email",
    intent="high",
):

    costs = {
        "send_email": 5,
        "phone_call": 120,
        "webinar_invite": 40,
    }

    return {
        "lead_id": lead_id,
        "product_id": "ai_ml",
        "segment_id": "medium_priority",
        "prediction_mode": "predictive_ml",
        "conversion_probability": 0.4,
        "priority_score": 40.0,
        "priority": "medium",
        "purchase_intent": intent,
        "action_id": action,
        "channel": (
            "phone" if action == "phone_call" else "email"
        ),
        "cost_inr": costs[action],
        "eligible": True,
        "requires_approval": True,
        "evaluated_at": "2026-12-14T00:00:00+00:00",
        "policy_version": "growthpilot-action-policy-v1",
    }


def economic_row(**kwargs):

    return calculate_action_economics(
        candidate(**kwargs),
        PRODUCT,
    )


def test_analytical_mean():

    report = analytical_risk([
        economic_row()
    ])

    assert report[
        "expected_net_contribution_inr"
    ] == pytest.approx(475.0)


def test_analytical_variance():

    report = analytical_risk([
        economic_row()
    ])

    expected = (
        12000 ** 2 * 0.04 * 0.96
    )

    assert report[
        "net_contribution_variance"
    ] == pytest.approx(expected)


def test_analytical_zero_conversion_probability():

    report = analytical_risk([
        economic_row()
    ])

    assert report[
        "probability_zero_incremental_conversions"
    ] == pytest.approx(0.96)


def test_empty_allocation():

    result = simulate_campaign(
        [],
        trials=1000,
    )

    assert result[
        "mean_net_contribution_inr"
    ] == 0

    assert result["probability_of_loss"] == 0

    assert result[
        "probability_zero_incremental_conversions"
    ] == 1


def test_zero_response_always_loses_cost():

    row = economic_row(intent="none")

    result = simulate_campaign(
        [row],
        trials=1000,
    )

    assert result[
        "mean_net_contribution_inr"
    ] == -5

    assert result["probability_of_loss"] == 1

    assert result[
        "std_net_contribution_inr"
    ] == 0


def test_reproducibility():

    rows = [
        economic_row()
    ]

    first = simulate_campaign(
        rows,
        trials=2000,
        seed=42,
    )

    second = simulate_campaign(
        rows,
        trials=2000,
        seed=42,
    )

    assert first == second


def test_mean_agrees_with_theory():

    rows = [
        economic_row(
            lead_id=f"lead-{index}"
        )
        for index in range(20)
    ]

    result = simulate_campaign(
        rows,
        trials=20000,
        seed=42,
    )

    assert result[
        "analytical_verification"
    ][
        "mean_within_five_standard_errors"
    ] is True


def test_percentile_ordering():

    result = simulate_campaign(
        [economic_row()],
        trials=2000,
    )

    percentiles = result["percentiles_inr"]

    values = [
        percentiles[key]
        for key in [
            "p05", "p25", "p50", "p75", "p95"
        ]
    ]

    assert values == sorted(values)


def test_loss_probability_complement():

    result = simulate_campaign(
        [economic_row()],
        trials=2000,
    )

    assert (
        result["probability_of_loss"]
        + result["probability_break_even_or_better"]
    ) == pytest.approx(1)


def test_cvar_known_distribution():

    net = np.arange(100, dtype=float)

    result = summarize_simulation(
        net,
        np.zeros(100),
        np.zeros(100),
    )

    assert result[
        "conditional_value_at_risk_95_loss_inr"
    ] == pytest.approx(-2.0)


def test_duplicate_selected_lead_rejected():

    row = economic_row()

    with pytest.raises(ValueError):

        simulate_campaign(
            [row, row],
            trials=100,
        )


def test_ineligible_selection_rejected():

    row = economic_row()

    row["eligible"] = False

    with pytest.raises(ValueError):

        simulate_campaign(
            [row],
            trials=100,
        )


def test_invalid_probability_rejected():

    row = economic_row()

    row["scenarios"]["expected"][
        "incremental_conversion_probability"
    ] = 1.5

    with pytest.raises(ValueError):

        simulate_campaign(
            [row],
            trials=100,
        )


def test_headroom_violation_rejected():

    row = economic_row()

    row["conversion_probability"] = 0.99

    with pytest.raises(ValueError):

        simulate_campaign(
            [row],
            trials=100,
        )


@pytest.mark.parametrize(
    "trials",
    [0, 1, -1, 1000001, 1.5, True],
)
def test_invalid_trial_count(trials):

    with pytest.raises(ValueError):

        simulate_campaign(
            [],
            trials=trials,
        )


def test_invalid_scenario():

    with pytest.raises(ValueError):

        simulate_campaign(
            [],
            scenario="unknown",
        )


def test_break_even_multiplier():

    result = break_even_response_multiplier([
        economic_row()
    ])

    expected = 5.0 / (
        12000.0 * 0.04
    )

    assert result[
        "break_even_multiplier"
    ] == pytest.approx(expected)


def test_impossible_break_even():

    result = break_even_response_multiplier([
        economic_row(intent="none")
    ])

    assert result["break_even_possible"] is False

    assert result["break_even_multiplier"] is None


def test_empty_break_even():

    result = break_even_response_multiplier([])

    assert result["break_even_multiplier"] == 0


def test_shared_uncertainty():

    result = simulate_campaign(
        [economic_row()],
        trials=2000,
        shared_uncertainty=True,
    )

    assert result["simulation_method"] == (
        "shared_triangular_response_uncertainty"
    )

    assert result[
        "analytical_verification"
    ] is None


def test_shared_uncertainty_scenario_guard():

    with pytest.raises(ValueError):

        simulate_campaign(
            [economic_row()],
            scenario="pessimistic",
            shared_uncertainty=True,
        )


def test_sample_arrays():

    report, samples = simulate_campaign(
        [economic_row()],
        trials=100,
        return_samples=True,
    )

    assert len(samples["net_contribution"]) == 100

    assert len(samples["conversions"]) == 100

    assert len(samples["revenue"]) == 100

    assert report["trials"] == 100


def test_json_serialization():

    result = simulate_campaign(
        [economic_row()],
        trials=100,
    )

    assert json.dumps(
        result,
        allow_nan=False,
    )


def test_risk_strategy_comparison():

    rows = [
        candidate("a", "send_email"),
        candidate("a", "phone_call"),
        candidate("b", "send_email", "medium"),
        candidate("b", "webinar_invite", "medium"),
    ]

    result = compare_risk_strategies(
        rows,
        [PRODUCT],
        {
            "budget_inr": 125.0,
            "email_capacity": 2,
            "phone_capacity": 1,
            "webinar_capacity": 1,
            "solver_workers": 1,
        },
        trials=1000,
    )

    comparison = result["comparison"]

    assert comparison[
        "both_strategies_optimal"
    ] is True

    assert comparison[
        "expected_return_sacrifice_inr"
    ] >= -0.01

    assert comparison[
        "pessimistic_return_improvement_inr"
    ] >= -0.01
