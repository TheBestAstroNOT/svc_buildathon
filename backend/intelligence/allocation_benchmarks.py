import random
import time
import math

from collections import defaultdict, Counter
from fractions import Fraction

from .campaign_schemas import CampaignConfig

from .campaign_optimizer import (
    optimize_campaign,
    prepare_campaign_candidates,
    evaluate_allocation,
)

from .response_model import money_to_paise

from .action_policy import SEGMENT_PREFERENCES


BENCHMARK_VERSION = "growthpilot-benchmarks-v1"

BASELINE_METHODS = (
    "random",
    "score_first",
    "value_greedy",
    "efficiency_greedy",
)


def candidate_value(row, scenario="expected"):

    return row["scenarios"][scenario][
        "expected_net_contribution_paise"
    ]


def positive_candidates(rows, scenario="expected"):

    return [
        row for row in rows
        if candidate_value(row, scenario) > 0
    ]


def candidate_key(row):

    return (
        row["lead_id"],
        row["action_id"],
    )


def within_mode_percentiles(rows):

    groups = defaultdict(dict)

    for row in rows:

        groups[row["prediction_mode"]][
            row["lead_id"]
        ] = row["priority_score"]

    ranks = {}

    for mode, scores in groups.items():

        ordered = sorted(
            scores.items(),
            key=lambda item: (item[1], item[0]),
        )

        n = len(ordered)

        start = 0

        while start < n:

            end = start + 1

            while (
                end < n
                and ordered[end][1] == ordered[start][1]
            ):

                end += 1

            average_rank = (
                start + 1 + end
            ) / 2.0

            percentile = average_rank / n

            for index in range(start, end):

                ranks[ordered[index][0]] = percentile

            start = end

    return ranks


def order_candidates(
    rows,
    method,
    scenario="expected",
    seed=42,
):

    ordered = sorted(
        rows,
        key=candidate_key,
    )

    if method == "random":

        random.Random(seed).shuffle(ordered)

        return ordered

    if method == "value_greedy":

        return sorted(
            ordered,
            key=lambda row: (
                -candidate_value(row, scenario),
                row["cost_paise"],
                row["lead_id"],
                row["action_id"],
            ),
        )

    if method == "efficiency_greedy":

        return sorted(
            ordered,
            key=lambda row: (
                -Fraction(
                    candidate_value(row, scenario),
                    row["cost_paise"],
                ),
                -candidate_value(row, scenario),
                row["lead_id"],
                row["action_id"],
            ),
        )

    if method == "score_first":

        ranks = within_mode_percentiles(
            ordered
        )

        def key(row):

            preferences = SEGMENT_PREFERENCES[
                row["segment_id"]
            ]

            try:

                action_rank = preferences.index(
                    row["action_id"]
                )

            except ValueError:

                action_rank = len(preferences)

            return (
                -ranks[row["lead_id"]],
                row["lead_id"],
                action_rank,
                row["cost_paise"],
                row["action_id"],
            )

        return sorted(
            ordered,
            key=key,
        )

    raise ValueError(
        f"Unknown allocation method: {method}"
    )


def sequential_allocate(ordered, config):

    config = CampaignConfig.model_validate(
        config
    )

    remaining_budget = money_to_paise(
        config.budget_inr
    )

    selected = []

    used_leads = set()

    email_used = 0
    phone_used = 0
    webinar_used = 0

    for row in ordered:

        if len(selected) >= config.max_selected_leads:
            break

        lead_id = row["lead_id"]

        if lead_id in used_leads:
            continue

        if not row["eligible"]:
            continue

        if not row["requires_approval"]:
            continue

        cost = row["cost_paise"]

        if cost > remaining_budget:
            continue

        action = row["action_id"]

        if row["channel"] == "email":

            if email_used >= config.email_capacity:
                continue

        if action == "phone_call":

            if phone_used >= config.phone_capacity:
                continue

        if action == "webinar_invite":

            if webinar_used >= config.webinar_capacity:
                continue

        selected.append(row)

        used_leads.add(lead_id)

        remaining_budget -= cost

        if row["channel"] == "email":
            email_used += 1

        if action == "phone_call":
            phone_used += 1

        if action == "webinar_invite":
            webinar_used += 1

    return selected


def allocate_baseline(
    prepared_candidates,
    config,
    method,
    seed=42,
):

    if method not in BASELINE_METHODS:

        raise ValueError(
            "Unknown benchmark baseline"
        )

    config = CampaignConfig.model_validate(
        config
    )

    start = time.perf_counter()

    candidates = positive_candidates(
        prepared_candidates,
        config.objective_scenario,
    )

    ordered = order_candidates(
        candidates,
        method,
        config.objective_scenario,
        seed,
    )

    selected = sequential_allocate(
        ordered,
        config,
    )

    allocation = evaluate_allocation(
        selected,
        config,
        prepared_candidates,
    )

    elapsed = time.perf_counter() - start

    objective = allocation[
        "scenario_results"
    ][config.objective_scenario][
        "expected_net_contribution_paise"
    ]

    return {
        "method": method,
        "random_seed": (
            seed if method == "random" else None
        ),
        "objective_scenario": config.objective_scenario,
        "objective_value_paise": objective,
        "objective_value_inr": objective / 100,
        "allocation": allocation,
        "selected_actions": selected,
        "execution_seconds": elapsed,
        "constraints_verified": True,
        "optimality_proven": False,
    }


def compare_allocation_methods(
    candidates,
    products,
    config=None,
    random_repetitions=100,
    seed=42,
):

    if (
        isinstance(random_repetitions, bool)
        or not isinstance(random_repetitions, int)
        or not 1 <= random_repetitions <= 10000
    ):

        raise ValueError(
            "Invalid random repetition count"
        )

    config = CampaignConfig.model_validate(
        config if config is not None else {}
    )

    prepared = prepare_campaign_candidates(
        candidates,
        products,
    )

    deterministic = {}

    for method in BASELINE_METHODS:

        if method == "random":
            continue

        deterministic[method] = allocate_baseline(
            prepared,
            config,
            method,
            seed,
        )

    random_runs = []

    for index in range(random_repetitions):

        result = allocate_baseline(
            prepared,
            config,
            "random",
            seed + index,
        )

        random_runs.append({
            "seed": seed + index,
            "objective_value_paise": result[
                "objective_value_paise"
            ],
            "objective_value_inr": result[
                "objective_value_inr"
            ],
            "spent_inr": result["allocation"][
                "total_cost_inr"
            ],
            "selected_leads": result["allocation"][
                "selected_leads"
            ],
            "execution_seconds": result[
                "execution_seconds"
            ],
            "scenario_results": result["allocation"][
                "scenario_results"
            ],
            "constraints_verified": result[
                "constraints_verified"
            ],
        })

    cp_result = optimize_campaign(
        candidates,
        products,
        config,
    )

    if not cp_result["has_solver_solution"]:

        raise RuntimeError(
            "No certified CP-SAT solution"
        )

    all_baseline_values = [
        result["objective_value_paise"]
        for result in deterministic.values()
    ] + [
        result["objective_value_paise"]
        for result in random_runs
    ]

    best_baseline = max(
        all_baseline_values,
        default=0,
    )

    if cp_result["optimality_proven"]:

        if (
            cp_result["objective_value_paise"]
            < best_baseline
        ):

            raise RuntimeError(
                "Proven optimum below a feasible baseline"
            )

    return {
        "benchmark_version": BENCHMARK_VERSION,
        "campaign_config": config.model_dump(
            mode="json"
        ),
        "eligible_candidate_count": len(prepared),
        "positive_candidate_count": len(
            positive_candidates(
                prepared,
                config.objective_scenario,
            )
        ),
        "random_repetitions": random_repetitions,
        "deterministic_baselines": deterministic,
        "random_runs": random_runs,
        "cp_sat": cp_result,
        "best_baseline_objective_inr": (
            best_baseline / 100
        ),
        "cp_sat_dominance_certified": (
            cp_result["optimality_proven"]
            and cp_result["objective_value_paise"]
            >= best_baseline
        ),
        "all_constraints_verified": (
            cp_result["allocation"][
                "constraints_verified"
            ]
            and all(
                row["constraints_verified"]
                for row in random_runs
            )
            and all(
                row["constraints_verified"]
                for row in deterministic.values()
            )
        ),
        "limitations": [
            "All strategies use the same financial assumptions.",
            "Random baselines use the same positive-value filter.",
            "Score-first uses within-mode percentile ranks.",
            "Greedy methods do not prove global optimality.",
            "Comparisons are conditional on synthetic campaign data.",
            "No marketing outreach is executed.",
        ],
    }
