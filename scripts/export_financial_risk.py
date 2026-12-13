import json
import hashlib
import time

from pathlib import Path

import numpy as np
import pandas as pd

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from backend.intelligence.financial_risk import (
    simulate_campaign,
    break_even_response_multiplier,
)

from backend.intelligence.risk_aware_optimizer import (
    compare_risk_strategies,
)

from backend.intelligence.campaign_optimizer import (
    prepare_campaign_candidates,
    evaluate_allocation,
)

from scripts.export_campaign_optimization import (
    verify_eligibility_snapshot,
)


TRIALS = 20000

SEED = 42

INTEGRATION = Path("artifacts/integration")
METRICS = Path("artifacts/metrics")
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


def plot_distribution(
    samples,
    name,
    title,
):

    net = samples["net_contribution"]

    fig, ax = plt.subplots(
        figsize=(9, 5)
    )

    ax.hist(
        net,
        bins=50,
        edgecolor="white",
        alpha=0.85,
    )

    ax.axvline(
        0,
        color="black",
        linestyle="--",
        label="Break-even",
    )

    ax.axvline(
        np.mean(net),
        color="green",
        linewidth=2,
        label="Simulated mean",
    )

    ax.axvline(
        np.percentile(net, 5),
        color="red",
        linestyle=":",
        linewidth=2,
        label="5th percentile",
    )

    ax.set_xlabel(
        "Simulated incremental net contribution (INR)"
    )

    ax.set_ylabel("Simulation frequency")

    ax.set_title(title)

    ax.legend()

    ax.grid(alpha=0.15)

    fig.tight_layout()

    fig.savefig(
        FIGURES / name,
        dpi=200,
        bbox_inches="tight",
    )

    plt.close(fig)


def plot_ecdf(
    simulations,
):

    fig, ax = plt.subplots(
        figsize=(9, 5)
    )

    for scenario, samples in simulations.items():

        ordered = np.sort(
            samples["net_contribution"]
        )

        cumulative = (
            np.arange(1, len(ordered) + 1)
            / len(ordered)
        )

        ax.step(
            ordered,
            cumulative,
            where="post",
            label=scenario,
        )

    ax.axvline(
        0,
        color="black",
        linestyle="--",
    )

    ax.set_xlabel(
        "Incremental net contribution (INR)"
    )

    ax.set_ylabel(
        "Cumulative probability"
    )

    ax.set_title(
        "GrowthPilot X - Campaign Financial Risk"
    )

    ax.legend()

    ax.grid(alpha=0.2)

    fig.tight_layout()

    fig.savefig(
        FIGURES / "campaign_risk_ecdf.png",
        dpi=200,
        bbox_inches="tight",
    )

    plt.close(fig)


def plot_strategy_comparison(report):

    labels = [
        "Pessimistic",
        "Expected",
        "Optimistic",
    ]

    scenarios = [
        "pessimistic",
        "expected",
        "optimistic",
    ]

    fig, ax = plt.subplots(
        figsize=(9, 5)
    )

    x = np.arange(len(labels))

    for offset, strategy in [
        (-0.18, "balanced"),
        (0.18, "conservative"),
    ]:

        values = report["strategies"][
            strategy
        ]["optimization_result"][
            "allocation"
        ]["scenario_results"]

        net = [
            values[name][
                "expected_net_contribution_inr"
            ]
            for name in scenarios
        ]

        ax.bar(
            x + offset,
            net,
            width=0.35,
            label=strategy,
        )

    ax.set_xticks(x)

    ax.set_xticklabels(labels)

    ax.set_ylabel(
        "Expected incremental net contribution (INR)"
    )

    ax.set_title(
        "Balanced vs Conservative Campaign Allocation"
    )

    ax.legend()

    ax.grid(
        axis="y",
        alpha=0.2,
    )

    fig.tight_layout()

    fig.savefig(
        FIGURES / "risk_strategy_comparison.png",
        dpi=200,
        bbox_inches="tight",
    )

    plt.close(fig)


def main():

    start = time.perf_counter()

    print("=" * 70)
    print("GROWTHPILOT X - FINANCIAL RISK ANALYSIS")
    print("=" * 70)

    for directory in [
        INTEGRATION,
        METRICS,
        FIGURES,
    ]:

        directory.mkdir(
            parents=True,
            exist_ok=True,
        )

    campaign_path = (
        INTEGRATION
        / "campaign_optimization_result.json"
    )

    campaign = read_json(campaign_path)

    if not campaign["optimality_proven"]:

        raise ValueError(
            "Primary campaign is not proven optimal"
        )

    candidates, population = (
        verify_eligibility_snapshot()
    )

    products = read_json(
        "datasets/demo/skillforge_products.json"
    )["products"]

    prepared = prepare_campaign_candidates(
        candidates,
        products,
    )

    selected = []

    for item in campaign["selected_actions"]:

        canonical = dict(item)

        canonical.pop("selection_status", None)

        canonical.pop("execution_authorized", None)

        selected.append(canonical)

    verified = evaluate_allocation(
        selected,
        campaign["campaign_config"],
        prepared,
    )

    objective = verified[
        "scenario_results"
    ]["expected"][
        "expected_net_contribution_paise"
    ]

    if objective != campaign["objective_value_paise"]:

        raise ValueError(
            "Primary campaign objective verification failed"
        )

    simulations = {}

    reports = {}

    for scenario in [
        "pessimistic",
        "expected",
        "optimistic",
        "shared_uncertainty",
    ]:

        print(
            "Simulating:",
            scenario,
            flush=True,
        )

        shared = scenario == "shared_uncertainty"

        report, samples = simulate_campaign(
            selected,
            scenario=(
                "expected" if shared else scenario
            ),
            trials=TRIALS,
            seed=SEED,
            shared_uncertainty=shared,
            return_samples=True,
        )

        verification = report[
            "analytical_verification"
        ]

        if verification is not None:

            if not verification[
                "mean_within_five_standard_errors"
            ]:

                raise RuntimeError(
                    "Monte Carlo mean verification failed"
                )

        reports[scenario] = report

        simulations[scenario] = samples

    break_even = break_even_response_multiplier(
        selected
    )

    strategy_report = compare_risk_strategies(
        candidates,
        products,
        campaign["campaign_config"],
        trials=TRIALS,
        seed=SEED,
    )

    summary_rows = []

    for scenario, report in reports.items():

        summary_rows.append({
            "scenario": scenario,
            "trials": report["trials"],
            "mean_net_contribution_inr": report[
                "mean_net_contribution_inr"
            ],
            "median_net_contribution_inr": report[
                "median_net_contribution_inr"
            ],
            "std_net_contribution_inr": report[
                "std_net_contribution_inr"
            ],
            "mean_incremental_conversions": report[
                "mean_incremental_conversions"
            ],
            "probability_of_loss": report[
                "probability_of_loss"
            ],
            "probability_zero_incremental_conversions": report[
                "probability_zero_incremental_conversions"
            ],
            "p05_inr": report[
                "percentiles_inr"
            ]["p05"],
            "p95_inr": report[
                "percentiles_inr"
            ]["p95"],
            "var95_loss_inr": report[
                "value_at_risk_95_loss_inr"
            ],
            "cvar95_loss_inr": report[
                "conditional_value_at_risk_95_loss_inr"
            ],
        })

    summary = pd.DataFrame(summary_rows)

    summary.to_csv(
        METRICS / "financial_risk_summary.csv",
        index=False,
    )

    histogram_rows = []

    ecdf_rows = []

    for scenario, samples in simulations.items():

        net = samples["net_contribution"]

        counts, edges = np.histogram(
            net,
            bins=50,
        )

        for index, count in enumerate(counts):

            histogram_rows.append({
                "scenario": scenario,
                "bin_left_inr": float(edges[index]),
                "bin_right_inr": float(edges[index + 1]),
                "count": int(count),
                "probability_mass": (
                    float(count) / len(net)
                ),
            })

        probabilities = np.linspace(
            0,
            1,
            101,
        )

        quantiles = np.quantile(
            net,
            probabilities,
        )

        for probability, quantile in zip(
            probabilities,
            quantiles,
        ):

            ecdf_rows.append({
                "scenario": scenario,
                "cumulative_probability": (
                    float(probability)
                ),
                "net_contribution_inr": float(
                    quantile
                ),
            })

    pd.DataFrame(histogram_rows).to_csv(
        METRICS / "financial_risk_histograms.csv",
        index=False,
    )

    pd.DataFrame(ecdf_rows).to_csv(
        METRICS / "financial_risk_quantiles.csv",
        index=False,
    )

    report = {
        "project": "GrowthPilot X",
        "business": "SkillForge Academy",
        "population_size": population,
        "selected_leads": len(selected),
        "marketing_cost_inr": verified[
            "total_cost_inr"
        ],
        "optimizer_objective_inr": campaign[
            "objective_value_inr"
        ],
        "optimizer_result_sha256": (
            hashlib.sha256(
                campaign_path.read_bytes()
            ).hexdigest()
        ),
        "simulation_trials_per_scenario": TRIALS,
        "random_seed": SEED,
        "financial_data_type": (
            "assumption_based_monte_carlo_simulation"
        ),
        "scenario_reports": reports,
        "break_even_analysis": break_even,
        "empirically_calibrated_risk": False,
        "outreach_executed": False,
        "limitations": [
            "Response probabilities are explicit scenario assumptions.",
            "Simulated incremental conversions are hypothetical outcomes.",
            "Predictive propensity is not validated causal uplift.",
            "Monte Carlo intervals describe conditional simulation uncertainty.",
            "Reported risk probabilities are not calibrated real-world loss probabilities.",
        ],
    }

    report["execution_seconds"] = (
        time.perf_counter() - start
    )

    save_json(
        INTEGRATION / "financial_risk_analysis.json",
        report,
    )

    save_json(
        INTEGRATION / "risk_strategy_comparison.json",
        strategy_report,
    )

    save_json(
        METRICS / "break_even_analysis.json",
        break_even,
    )

    plot_distribution(
        simulations["expected"],
        "campaign_expected_risk_distribution.png",
        "Expected Response - Net Contribution Distribution",
    )

    plot_distribution(
        simulations["pessimistic"],
        "campaign_pessimistic_risk_distribution.png",
        "Pessimistic Response - Net Contribution Distribution",
    )

    plot_distribution(
        simulations["shared_uncertainty"],
        "campaign_shared_uncertainty_distribution.png",
        "Shared Campaign Uncertainty - Financial Distribution",
    )

    plot_ecdf(simulations)

    plot_strategy_comparison(strategy_report)

    validation = {
        "primary_campaign_optimal": (
            campaign["optimality_proven"]
        ),
        "primary_allocation_verified": (
            verified["constraints_verified"]
        ),
        "selected_leads": len(selected),
        "trials_per_scenario": TRIALS,
        "fixed_allocation_scenarios": len(reports),
        "analytical_mean_checks_passed": all(
            reports[name][
                "analytical_verification"
            ][
                "mean_within_five_standard_errors"
            ]
            for name in [
                "pessimistic",
                "expected",
                "optimistic",
            ]
        ),
        "both_risk_strategies_optimal": (
            strategy_report["comparison"][
                "both_strategies_optimal"
            ]
        ),
        "outreach_executed": False,
    }

    save_json(
        METRICS / "financial_risk_validation.json",
        validation,
    )

    print("\nFINANCIAL RISK RESULTS")

    print(
        summary.to_string(index=False)
    )

    print("\nBREAK-EVEN ANALYSIS")

    print(
        json.dumps(
            break_even,
            indent=2,
        )
    )

    print("\nSTRATEGY COMPARISON")

    print(
        json.dumps(
            strategy_report["comparison"],
            indent=2,
        )
    )

    print("\nVALIDATION")

    print(
        json.dumps(
            validation,
            indent=2,
        )
    )

    print("\nTotal execution seconds:")

    print(
        time.perf_counter() - start
    )

    print("\nFINANCIAL RISK EXPORT COMPLETED")


if __name__ == "__main__":
    main()
