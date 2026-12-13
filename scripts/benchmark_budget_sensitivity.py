import json

from pathlib import Path

import pandas as pd
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from backend.intelligence.campaign_optimizer import (
    optimize_campaign,
)

from scripts.export_campaign_optimization import (
    verify_eligibility_snapshot,
)


BUDGETS = [
    0,
    1000,
    2500,
    5000,
    10000,
    25000,
    50000,
]


def main():

    candidates, population = (
        verify_eligibility_snapshot()
    )

    products = json.loads(
        Path(
            "datasets/demo/skillforge_products.json"
        ).read_text(encoding="utf-8-sig")
    )["products"]

    rows = []

    for budget in BUDGETS:

        print(
            f"\nSolving budget INR {budget}",
            flush=True,
        )

        result = optimize_campaign(
            candidates,
            products,
            {
                "budget_inr": float(budget),
                "email_capacity": 140,
                "phone_capacity": 35,
                "webinar_capacity": 40,
                "max_selected_leads": 500,
                "campaign_horizon_days": 14,
                "objective_scenario": "expected",
                "time_limit_seconds": 30.0,
                "solver_workers": 8,
                "random_seed": 42,
            },
        )

        if not result["has_solver_solution"]:

            raise RuntimeError(
                f"No solution for budget {budget}"
            )

        allocation = result["allocation"]

        rows.append({
            "budget_inr": budget,
            "spent_inr": allocation["total_cost_inr"],
            "selected_leads": allocation["selected_leads"],
            "email_actions": allocation[
                "action_counts"
            ]["send_email"],
            "phone_actions": allocation[
                "action_counts"
            ]["phone_call"],
            "webinar_actions": allocation[
                "action_counts"
            ]["webinar_invite"],
            "expected_net_contribution_inr": (
                result["objective_value_inr"]
            ),
            "objective_value_paise": (
                result["objective_value_paise"]
            ),
            "best_objective_bound_inr": (
                result["best_objective_bound_inr"]
            ),
            "solver_status": result["solver_status"],
            "optimality_gap_pct": result[
                "optimality_gap_pct"
            ],
            "solver_seconds": result[
                "solver_wall_time_seconds"
            ],
            "constraints_verified": allocation[
                "constraints_verified"
            ],
        })

        print(
            result["solver_status"],
            "| Objective:",
            result["objective_value_inr"],
            "| Gap:",
            result["optimality_gap_pct"],
            flush=True,
        )

    table = pd.DataFrame(rows)

    table.to_csv(
        "artifacts/metrics/campaign_budget_sensitivity.csv",
        index=False,
    )

    values = table[
        "objective_value_paise"
    ].tolist()

    all_optimal = all(
        row["solver_status"] == "OPTIMAL"
        for row in rows
    )

    monotonic = all(
        right >= left
        for left, right in zip(
            values,
            values[1:],
        )
    )

    all_feasible = all(
        row["constraints_verified"]
        for row in rows
    )

    if all_optimal and not monotonic:

        raise RuntimeError(
            "Optimal objective monotonicity violated"
        )

    if not all_feasible:

        raise RuntimeError(
            "Allocation feasibility validation failed"
        )

    report = {
        "population_size": population,
        "candidate_count": len(candidates),
        "budget_scenarios": len(rows),
        "all_solutions_optimal": all_optimal,
        "all_constraints_verified": all_feasible,
        "observed_objective_monotonic": monotonic,
        "optimal_monotonicity_certified": (
            all_optimal and monotonic
        ),
        "solver_workers": 8,
        "financial_assumption_based": True,
        "results": rows,
    }

    Path(
        "artifacts/metrics/budget_sensitivity_validation.json"
    ).write_text(
        json.dumps(
            report,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    fig, ax = plt.subplots(figsize=(9, 5))

    ax.plot(
        table["budget_inr"],
        table["expected_net_contribution_inr"],
        marker="o",
        linewidth=2,
        label="Obtained objective",
    )

    if not all_optimal:

        ax.plot(
            table["budget_inr"],
            table["best_objective_bound_inr"],
            marker="x",
            linestyle="--",
            label="Solver upper bound",
        )

    ax.set_xlabel("Available marketing budget (INR)")

    ax.set_ylabel(
        "Expected incremental net contribution (INR)"
    )

    ax.set_title(
        "GrowthPilot X - Campaign Budget Sensitivity"
    )

    ax.grid(alpha=0.25)

    ax.legend()

    fig.tight_layout()

    fig.savefig(
        "artifacts/figures/campaign_budget_sensitivity.png",
        dpi=200,
        bbox_inches="tight",
    )

    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 5))

    ax.plot(
        table["budget_inr"],
        table["spent_inr"],
        marker="o",
        label="Allocated expenditure",
    )

    ax.plot(
        table["budget_inr"],
        table["budget_inr"],
        linestyle="--",
        label="Available budget",
    )

    ax.set_xlabel("Available budget (INR)")
    ax.set_ylabel("Marketing expenditure (INR)")

    ax.set_title(
        "GrowthPilot X - Campaign Budget Utilization"
    )

    ax.grid(alpha=0.25)
    ax.legend()

    fig.tight_layout()

    fig.savefig(
        "artifacts/figures/campaign_budget_utilization.png",
        dpi=200,
        bbox_inches="tight",
    )

    plt.close(fig)

    print("\nFINAL BUDGET SENSITIVITY RESULTS")

    print(table.to_string(index=False))

    print("\nAll solutions optimal:", all_optimal)

    print("All constraints verified:", all_feasible)

    print("Objective monotonic:", monotonic)

    print(
        "Optimal monotonicity certified:",
        all_optimal and monotonic,
    )

    print("\nBUDGET SENSITIVITY COMPLETED")


if __name__ == "__main__":
    main()
