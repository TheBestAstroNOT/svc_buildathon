import pytest

from backend.intelligence.allocation_benchmarks import (
    allocate_baseline,
    compare_allocation_methods,
    within_mode_percentiles,
    order_candidates,
    positive_candidates,
    BASELINE_METHODS,
)

from backend.intelligence.campaign_optimizer import (
    prepare_campaign_candidates,
    optimize_campaign,
)


PRODUCT = {
    "product_id": "ai_ml",
    "name": "AI/ML Professional",
    "price_inr": 24999,
    "contribution_margin_inr": 12000,
}


def candidate(
    lead_id,
    action="send_email",
    intent="high",
    probability=0.4,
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
        "cost_inr": costs[action],
        "eligible": True,
        "requires_approval": True,
        "evaluated_at": "2026-12-14T00:00:00+00:00",
        "policy_version": "growthpilot-action-policy-v1",
    }


def small_population():

    return [
        candidate("a", "send_email"),
        candidate("a", "phone_call"),
        candidate("b", "send_email", "medium"),
        candidate("b", "webinar_invite", "medium"),
        candidate("c", "send_email", "low"),
        candidate("c", "phone_call", "low"),
        candidate("d", "send_email", "none"),
    ]


def settings(**changes):

    config = {
        "budget_inr": 125.0,
        "email_capacity": 2,
        "phone_capacity": 1,
        "webinar_capacity": 1,
        "max_selected_leads": 10,
        "solver_workers": 1,
    }

    config.update(changes)

    return config


@pytest.mark.parametrize(
    "method",
    BASELINE_METHODS,
)
def test_all_baselines_feasible(method):

    prepared = prepare_campaign_candidates(
        small_population(),
        [PRODUCT],
    )

    result = allocate_baseline(
        prepared,
        settings(),
        method,
    )

    assert result["constraints_verified"] is True

    assert result["allocation"]["total_cost_inr"] <= 125

    ids = [
        row["lead_id"]
        for row in result["selected_actions"]
    ]

    assert len(ids) == len(set(ids))


@pytest.mark.parametrize(
    "method",
    BASELINE_METHODS,
)
def test_zero_budget(method):

    prepared = prepare_campaign_candidates(
        small_population(),
        [PRODUCT],
    )

    result = allocate_baseline(
        prepared,
        settings(budget_inr=0.0),
        method,
    )

    assert result["selected_actions"] == []

    assert result["objective_value_paise"] == 0


@pytest.mark.parametrize(
    "method",
    BASELINE_METHODS,
)
def test_zero_capacities(method):

    prepared = prepare_campaign_candidates(
        small_population(),
        [PRODUCT],
    )

    result = allocate_baseline(
        prepared,
        settings(
            email_capacity=0,
            phone_capacity=0,
            webinar_capacity=0,
        ),
        method,
    )

    assert result["selected_actions"] == []


@pytest.mark.parametrize(
    "method",
    BASELINE_METHODS,
)
def test_non_positive_actions_excluded(method):

    prepared = prepare_campaign_candidates(
        [candidate("zero", intent="none")],
        [PRODUCT],
    )

    result = allocate_baseline(
        prepared,
        settings(),
        method,
    )

    assert result["selected_actions"] == []


def test_random_reproducibility():

    prepared = prepare_campaign_candidates(
        small_population(),
        [PRODUCT],
    )

    first = allocate_baseline(
        prepared,
        settings(),
        "random",
        seed=123,
    )

    second = allocate_baseline(
        prepared,
        settings(),
        "random",
        seed=123,
    )

    assert (
        first["selected_actions"]
        == second["selected_actions"]
    )


def test_value_ordering():

    prepared = prepare_campaign_candidates(
        small_population(),
        [PRODUCT],
    )

    ordered = order_candidates(
        positive_candidates(prepared),
        "value_greedy",
    )

    values = [
        row["scenarios"]["expected"][
            "expected_net_contribution_paise"
        ]
        for row in ordered
    ]

    assert values == sorted(
        values,
        reverse=True,
    )


def test_tied_percentile_ranks():

    prepared = prepare_campaign_candidates(
        small_population(),
        [PRODUCT],
    )

    ranks = within_mode_percentiles(
        prepared
    )

    assert ranks["a"] == ranks["b"]


def test_modes_ranked_separately():

    rows = [
        candidate("a", probability=0.8),
        candidate("b", probability=0.4),
        candidate("c"),
    ]

    rows[2]["prediction_mode"] = "heuristic"

    rows[2]["conversion_probability"] = None

    rows[2]["priority_score"] = 45.0

    rows[2]["priority"] = "medium"

    prepared = prepare_campaign_candidates(
        rows,
        [PRODUCT],
    )

    ranks = within_mode_percentiles(
        prepared
    )

    assert ranks["a"] == 1.0

    assert ranks["b"] == 0.5

    assert ranks["c"] == 1.0


def test_unknown_method_rejected():

    with pytest.raises(ValueError):

        allocate_baseline(
            [],
            settings(),
            "unknown",
        )


def test_global_solver_dominates_baselines():

    result = compare_allocation_methods(
        small_population(),
        [PRODUCT],
        settings(),
        random_repetitions=20,
    )

    assert result[
        "cp_sat_dominance_certified"
    ] is True

    assert result[
        "all_constraints_verified"
    ] is True


def test_value_greedy_counterexample():

    rows = [
        candidate(
            "a",
            "phone_call",
            "medium",
        ),
        candidate(
            "b",
            "webinar_invite",
            "medium",
        ),
        candidate(
            "c",
            "webinar_invite",
            "medium",
        ),
    ]

    config = settings(
        budget_inr=120.0,
        webinar_capacity=2,
    )

    prepared = prepare_campaign_candidates(
        rows,
        [PRODUCT],
    )

    greedy = allocate_baseline(
        prepared,
        config,
        "value_greedy",
    )

    optimal = optimize_campaign(
        rows,
        [PRODUCT],
        config,
    )

    assert greedy["objective_value_inr"] == 720

    assert optimal["objective_value_inr"] == 1360

    assert optimal["optimality_proven"] is True


def test_empty_population():

    result = compare_allocation_methods(
        [],
        [PRODUCT],
        settings(),
        random_repetitions=5,
    )

    assert result["cp_sat"][
        "objective_value_paise"
    ] == 0

    assert result[
        "all_constraints_verified"
    ] is True


@pytest.mark.parametrize(
    "count",
    [0, -1, True, 10001],
)
def test_invalid_random_repetitions(count):

    with pytest.raises(ValueError):

        compare_allocation_methods(
            small_population(),
            [PRODUCT],
            settings(),
            random_repetitions=count,
        )
