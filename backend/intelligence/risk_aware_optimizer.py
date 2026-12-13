from .campaign_schemas import CampaignConfig

from .campaign_optimizer import optimize_campaign

from .financial_risk import (
    simulate_campaign,
    break_even_response_multiplier,
)


def compare_risk_strategies(
    candidates,
    products,
    config=None,
    trials=20000,
    seed=42,
):

    base = CampaignConfig.model_validate(
        config if config is not None else {}
    )

    strategies = {}

    for strategy, objective in [
        ("balanced", "expected"),
        ("conservative", "pessimistic"),
    ]:

        settings = base.model_dump()

        settings["objective_scenario"] = objective

        optimized = optimize_campaign(
            candidates,
            products,
            settings,
        )

        if not optimized["has_solver_solution"]:

            raise RuntimeError(
                f"No certified allocation for {strategy}"
            )

        selected = optimized["selected_actions"]

        expected_risk = simulate_campaign(
            selected,
            scenario="expected",
            trials=trials,
            seed=seed,
        )

        stress_risk = simulate_campaign(
            selected,
            scenario="expected",
            trials=trials,
            seed=seed,
            shared_uncertainty=True,
        )

        strategies[strategy] = {
            "optimization_objective": objective,
            "optimization_result": optimized,
            "expected_response_risk": expected_risk,
            "shared_uncertainty_risk": stress_risk,
            "break_even": break_even_response_multiplier(
                selected
            ),
        }

    balanced = strategies["balanced"]

    conservative = strategies["conservative"]

    b_scenarios = balanced[
        "optimization_result"
    ]["allocation"]["scenario_results"]

    c_scenarios = conservative[
        "optimization_result"
    ]["allocation"]["scenario_results"]

    b_expected = b_scenarios["expected"][
        "expected_net_contribution_inr"
    ]

    c_expected = c_scenarios["expected"][
        "expected_net_contribution_inr"
    ]

    b_pessimistic = b_scenarios["pessimistic"][
        "expected_net_contribution_inr"
    ]

    c_pessimistic = c_scenarios["pessimistic"][
        "expected_net_contribution_inr"
    ]

    both_optimal = all(
        strategy["optimization_result"][
            "optimality_proven"
        ]
        for strategy in strategies.values()
    )

    if both_optimal:

        if b_expected + 0.01 < c_expected:

            raise RuntimeError(
                "Expected objective consistency violated"
            )

        if c_pessimistic + 0.01 < b_pessimistic:

            raise RuntimeError(
                "Pessimistic objective consistency violated"
            )

    b_keys = {
        (row["lead_id"], row["action_id"])
        for row in balanced[
            "optimization_result"
        ]["selected_actions"]
    }

    c_keys = {
        (row["lead_id"], row["action_id"])
        for row in conservative[
            "optimization_result"
        ]["selected_actions"]
    }

    union = b_keys | c_keys

    comparison = {
        "balanced_expected_net_inr": b_expected,
        "conservative_expected_net_inr": c_expected,
        "balanced_pessimistic_net_inr": b_pessimistic,
        "conservative_pessimistic_net_inr": c_pessimistic,
        "expected_return_sacrifice_inr": (
            b_expected - c_expected
        ),
        "pessimistic_return_improvement_inr": (
            c_pessimistic - b_pessimistic
        ),
        "allocation_overlap_count": len(
            b_keys & c_keys
        ),
        "allocation_jaccard_similarity": (
            len(b_keys & c_keys) / len(union)
            if union else 1.0
        ),
        "both_strategies_optimal": both_optimal,
    }

    return {
        "comparison_method": (
            "expected_vs_pessimistic_objective_optimization"
        ),
        "common_campaign_config": base.model_dump(
            mode="json"
        ),
        "strategies": strategies,
        "comparison": comparison,
        "simulation_trials": trials,
        "simulation_seed": seed,
        "limitations": [
            "Conservative optimization maximizes pessimistic expected contribution.",
            "It does not directly optimize VaR or CVaR.",
            "Conservative allocation is not guaranteed to minimize simulated loss probability.",
            "Financial outcomes depend on unvalidated response assumptions.",
        ],
    }
