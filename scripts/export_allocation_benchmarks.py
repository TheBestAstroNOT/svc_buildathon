import json
import time
import hashlib

from pathlib import Path

import numpy as np
import pandas as pd

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from backend.intelligence.allocation_benchmarks import (
    compare_allocation_methods,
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

RANDOM_REPETITIONS = 100
SEED = 42

METRICS = Path("artifacts/metrics")
INTEGRATION = Path("artifacts/integration")
FIGURES = Path("artifacts/figures")


def read_json(path):

    return json.loads(
        Path(path).read_text(
            encoding="utf-8-sig"
        )
    )


def save_json(path, data):

    Path(path).write_text(
        json.dumps(
            data,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )


def summarize_random(runs):

    values = np.asarray([
        row["objective_value_inr"]
        for row in runs
    ], dtype=float)

    return {
        "repetitions": len(runs),
        "mean_objective_inr": float(
            np.mean(values)
        ),
        "median_objective_inr": float(
            np.median(values)
        ),
        "std_objective_inr": float(
            np.std(values, ddof=1)
        ) if len(values) > 1 else 0.0,
        "minimum_objective_inr": float(
            np.min(values)
        ),
        "maximum_objective_inr": float(
            np.max(values)
        ),
        "p05_objective_inr": float(
            np.percentile(values, 5)
        ),
        "p95_objective_inr": float(
            np.percentile(values, 95)
        ),
        "mean_spent_inr": float(np.mean([
            row["spent_inr"]
            for row in runs
        ])),
        "mean_selected_leads": float(np.mean([
            row["selected_leads"]
            for row in runs
        ])),
        "mean_execution_seconds": float(np.mean([
            row["execution_seconds"]
            for row in runs
        ])),
        "mean_incremental_conversions": float(np.mean([
            row["scenario_results"]["expected"][
                "expected_incremental_conversions"
            ]
            for row in runs
        ])),
        "all_constraints_verified": all(
            row["constraints_verified"]
            for row in runs
        ),
    }


def comparison_row(
    budget,
    method,
    objective,
    spent,
    customers,
    conversions,
    execution,
    optimal,
    status,
):

    return {
        "budget_inr": budget,
        "method": method,
        "expected_net_contribution_inr": objective,
        "spent_inr": spent,
        "selected_leads": customers,
        "expected_incremental_conversions": conversions,
        "execution_seconds": execution,
        "optimality_proven": optimal,
        "solver_status": status,
        "constraints_verified": True,
    }


def plot_comparisons(table, random_table):

    labels = {
        "random": "Random (mean of 100)",
        "score_first": "Score-first",
        "value_greedy": "Value-first greedy",
        "efficiency_greedy": "Efficiency-first greedy",
        "cp_sat": "CP-SAT",
    }

    fig, ax = plt.subplots(figsize=(10, 6))

    for method, label in labels.items():

        subset = table[
            table["method"] == method
        ]

        ax.plot(
            subset["budget_inr"],
            subset["expected_net_contribution_inr"],
            marker="o",
            label=label,
        )

    ax.fill_between(
        random_table["budget_inr"],
        random_table["p05_objective_inr"],
        random_table["p95_objective_inr"],
        alpha=0.15,
        label="Random P5-P95",
    )

    ax.set_xlabel("Available budget (INR)")
    ax.set_ylabel("Expected net contribution (INR)")
    ax.set_title("Campaign Allocation Strategy Benchmark")
    ax.grid(alpha=0.2)
    ax.legend()

    fig.tight_layout()

    fig.savefig(
        FIGURES / "allocation_strategy_benchmark.png",
        dpi=200,
    )

    plt.close(fig)

    main = table[
        table["budget_inr"] == 5000
    ].copy()

    main["label"] = main["method"].map(
        labels
    )

    fig, ax = plt.subplots(figsize=(9, 5))

    ax.barh(
        main["label"],
        main["expected_net_contribution_inr"],
    )

    ax.set_xlabel("Expected net contribution (INR)")
    ax.set_title("Allocation Strategies at INR 5,000")
    ax.grid(axis="x", alpha=0.2)

    fig.tight_layout()

    fig.savefig(
        FIGURES / "allocation_main_budget_comparison.png",
        dpi=200,
    )

    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 5))

    for method, label in labels.items():

        subset = table[
            table["method"] == method
        ]

        ax.plot(
            subset["budget_inr"],
            subset["spent_inr"],
            marker="o",
            label=label,
        )

    ax.set_xlabel("Available budget (INR)")
    ax.set_ylabel("Allocated expenditure (INR)")
    ax.set_title("Strategy Budget Utilization")
    ax.grid(alpha=0.2)
    ax.legend()

    fig.tight_layout()

    fig.savefig(
        FIGURES / "allocation_strategy_expenditure.png",
        dpi=200,
    )

    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 5))

    for method, label in labels.items():

        if method == "cp_sat":
            continue

        subset = table[
            table["method"] == method
        ]

        ax.plot(
            subset["budget_inr"],
            subset["regret_to_cp_sat_inr"],
            marker="o",
            label=label,
        )

    ax.set_xlabel("Available budget (INR)")
    ax.set_ylabel("Objective shortfall versus CP-SAT (INR)")
    ax.set_title("Financial Cost of Non-optimal Allocation")
    ax.grid(alpha=0.2)
    ax.legend()

    fig.tight_layout()

    fig.savefig(
        FIGURES / "allocation_strategy_regret.png",
        dpi=200,
    )

    plt.close(fig)


def main():

    start = time.perf_counter()

    print("=" * 72)
    print("GROWTHPILOT X - COMPARATIVE ALLOCATION BENCHMARK")
    print("=" * 72)

    candidates, population = (
        verify_eligibility_snapshot()
    )

    products = read_json(
        "datasets/demo/skillforge_products.json"
    )["products"]

    prior_sensitivity = read_json(
        METRICS / "budget_sensitivity_validation.json"
    )

    reference = {
        row["budget_inr"]: row
        for row in prior_sensitivity["results"]
    }

    table_rows = []

    random_summary_rows = []

    all_random_rows = []

    budget_reports = {}

    for budget in BUDGETS:

        print(
            "\nBENCHMARK BUDGET:",
            budget,
            flush=True,
        )

        report = compare_allocation_methods(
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
                "random_seed": SEED,
            },
            random_repetitions=RANDOM_REPETITIONS,
            seed=SEED,
        )

        cp = report["cp_sat"]

        if not cp["optimality_proven"]:

            raise RuntimeError(
                f"CP-SAT optimality not proven at budget {budget}"
            )

        original = reference[budget]

        if original["solver_status"] != "OPTIMAL":

            raise ValueError(
                "Reference result not certified optimal"
            )

        if (
            cp["objective_value_paise"]
            != original["objective_value_paise"]
        ):

            raise ValueError(
                "Benchmark and reference optimum disagree"
            )

        random_summary = summarize_random(
            report["random_runs"]
        )

        random_summary_rows.append({
            "budget_inr": budget,
            **random_summary,
        })

        for row in report["random_runs"]:

            all_random_rows.append({
                "budget_inr": budget,
                "seed": row["seed"],
                "objective_value_inr": row[
                    "objective_value_inr"
                ],
                "spent_inr": row["spent_inr"],
                "selected_leads": row[
                    "selected_leads"
                ],
                "execution_seconds": row[
                    "execution_seconds"
                ],
                "constraints_verified": row[
                    "constraints_verified"
                ],
            })

        table_rows.append(
            comparison_row(
                budget,
                "random",
                random_summary[
                    "mean_objective_inr"
                ],
                random_summary[
                    "mean_spent_inr"
                ],
                random_summary[
                    "mean_selected_leads"
                ],
                random_summary[
                    "mean_incremental_conversions"
                ],
                random_summary[
                    "mean_execution_seconds"
                ],
                False,
                "BASELINE",
            )
        )

        for method, result in report[
            "deterministic_baselines"
        ].items():

            allocation = result["allocation"]

            table_rows.append(
                comparison_row(
                    budget,
                    method,
                    result["objective_value_inr"],
                    allocation["total_cost_inr"],
                    allocation["selected_leads"],
                    allocation["scenario_results"][
                        "expected"
                    ]["expected_incremental_conversions"],
                    result["execution_seconds"],
                    False,
                    "BASELINE",
                )
            )

        allocation = cp["allocation"]

        table_rows.append(
            comparison_row(
                budget,
                "cp_sat",
                cp["objective_value_inr"],
                allocation["total_cost_inr"],
                allocation["selected_leads"],
                allocation["scenario_results"][
                    "expected"
                ]["expected_incremental_conversions"],
                cp["total_execution_seconds"],
                True,
                cp["solver_status"],
            )
        )

        report["random_summary"] = (
            random_summary
        )

        report["reference_objective_matches"] = True

        budget_reports[str(budget)] = report

        print(
            "CP-SAT optimum:",
            cp["objective_value_inr"],
        )

        print(
            "Random mean:",
            random_summary["mean_objective_inr"],
        )

        print(
            "Random best:",
            random_summary["maximum_objective_inr"],
        )

        print(
            "All constraints verified:",
            report["all_constraints_verified"],
            flush=True,
        )

    table = pd.DataFrame(table_rows)

    optimum = {
        row["budget_inr"]: row[
            "expected_net_contribution_inr"
        ]
        for row in table_rows
        if row["method"] == "cp_sat"
    }

    table["cp_sat_objective_inr"] = (
        table["budget_inr"].map(optimum)
    )

    table["regret_to_cp_sat_inr"] = (
        table["cp_sat_objective_inr"]
        - table["expected_net_contribution_inr"]
    )

    table["cp_sat_improvement_pct"] = [
        (
            100.0 * (best - value) / value
            if value > 0 else None
        )
        for value, best in zip(
            table["expected_net_contribution_inr"],
            table["cp_sat_objective_inr"],
        )
    ]

    table["optimal_objective_achieved_pct"] = [
        (
            100.0 * value / best
            if best > 0 else None
        )
        for value, best in zip(
            table["expected_net_contribution_inr"],
            table["cp_sat_objective_inr"],
        )
    ]

    if (
        table["regret_to_cp_sat_inr"] < -0.000001
    ).any():

        raise ValueError(
            "Certified optimum dominated by a baseline"
        )

    random_table = pd.DataFrame(
        random_summary_rows
    )

    table.to_csv(
        METRICS / "allocation_strategy_comparison.csv",
        index=False,
    )

    random_table.to_csv(
        METRICS / "random_allocation_summary.csv",
        index=False,
    )

    pd.DataFrame(all_random_rows).to_csv(
        METRICS / "random_allocation_trials.csv",
        index=False,
    )

    main = table[
        table["budget_inr"] == 5000
    ]

    main_rows = json.loads(
        main.to_json(orient="records")
    )

    comparison_rows = json.loads(
        table.to_json(orient="records")
    )

    all_optimal = all(
        report["cp_sat"]["optimality_proven"]
        for report in budget_reports.values()
    )

    all_feasible = all(
        report["all_constraints_verified"]
        for report in budget_reports.values()
    )

    all_dominant = all(
        report["cp_sat_dominance_certified"]
        for report in budget_reports.values()
    )

    validation = {
        "population_size": population,
        "eligible_candidates": len(candidates),
        "budget_scenarios": len(BUDGETS),
        "strategies_compared": 5,
        "random_repetitions_per_budget": (
            RANDOM_REPETITIONS
        ),
        "total_random_trials": len(
            all_random_rows
        ),
        "deterministic_and_solver_runs": (
            len(BUDGETS) * 4
        ),
        "total_allocation_runs": (
            len(all_random_rows)
            + len(BUDGETS) * 4
        ),
        "all_cp_sat_solutions_optimal": all_optimal,
        "all_constraints_verified": all_feasible,
        "all_reference_objectives_match": True,
        "cp_sat_dominance_certified": all_dominant,
        "outreach_executed": False,
    }

    if not (
        all_optimal
        and all_feasible
        and all_dominant
    ):

        raise RuntimeError(
            "Comparative validation failed"
        )

    validation["validation_passed"] = True

    frontend = {
        "project": "GrowthPilot X",
        "business": "SkillForge Academy",
        "data_type": "synthetic_demonstration_only",
        "financial_assumption_based": True,
        "benchmark_version": (
            "growthpilot-benchmarks-v1"
        ),
        "budgets_inr": BUDGETS,
        "comparison": comparison_rows,
        "main_budget_inr": 5000,
        "main_budget_comparison": main_rows,
        "random_summary": random_summary_rows,
        "validation": validation,
        "interpretation": {
            "random": (
                "Mean across 100 reproducible random allocations"
            ),
            "score_first": (
                "Within-mode customer score percentiles "
                "with segment action preference ordering"
            ),
            "value_greedy": (
                "Descending expected net contribution"
            ),
            "efficiency_greedy": (
                "Descending expected net contribution per rupee"
            ),
            "cp_sat": (
                "Globally optimized binary allocation"
            ),
        },
        "candidate_file_sha256": hashlib.sha256(
            (
                INTEGRATION
                / "eligible_action_candidates.json"
            ).read_bytes()
        ).hexdigest(),
        "execution_seconds_before_plotting": (
            time.perf_counter() - start
        ),
    }

    save_json(
        INTEGRATION / "allocation_strategy_benchmark.json",
        frontend,
    )

    save_json(
        INTEGRATION / "allocation_benchmark_main_budget.json",
        budget_reports["5000"],
    )

    save_json(
        METRICS / "allocation_benchmark_validation.json",
        validation,
    )

    plot_comparisons(
        table,
        random_table,
    )

    print("\nMAIN BUDGET COMPARISON")

    print(
        main.to_string(index=False)
    )

    print("\nALL BUDGETS - OBJECTIVE COMPARISON")

    print(
        table.pivot(
            index="budget_inr",
            columns="method",
            values="expected_net_contribution_inr",
        ).to_string()
    )

    print("\nRANDOM BASELINE STATISTICS")

    print(
        random_table.to_string(index=False)
    )

    print("\nVALIDATION")

    print(
        json.dumps(
            validation,
            indent=2,
        )
    )

    print(
        "\nTotal execution seconds:",
        time.perf_counter() - start,
    )

    print(
        "\nCOMPARATIVE ALLOCATION BENCHMARK COMPLETED"
    )


if __name__ == "__main__":
    main()
