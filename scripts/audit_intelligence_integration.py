import json
import hashlib

from pathlib import Path
from collections import Counter

from backend.intelligence.campaign_optimizer import (
    prepare_campaign_candidates,
    evaluate_allocation,
)

from backend.intelligence.predictor import (
    load_model,
    get_model_metrics,
)

from backend.intelligence.explainability import (
    get_global_importance,
)

from scripts.export_campaign_optimization import (
    verify_eligibility_snapshot,
)


def read(path):

    return json.loads(
        Path(path).read_text(
            encoding="utf-8-sig"
        )
    )


def sha256(path):

    return hashlib.sha256(
        Path(path).read_bytes()
    ).hexdigest()


def require(condition, message):

    if not condition:
        raise RuntimeError(message)

    print("[PASS]", message)


def main():

    checks = []

    def check(condition, message):

        require(condition, message)
        checks.append(message)

    print("=" * 72)
    print("GROWTHPILOT X - END TO END INTELLIGENCE AUDIT")
    print("=" * 72)

    leads = read(
        "datasets/demo/skillforge_leads.json"
    )["leads"]

    scores = read(
        "artifacts/integration/hybrid_scoring_results.json"
    )["results"]

    segments = read(
        "artifacts/integration/customer_segments.json"
    )

    nba = read(
        "artifacts/integration/next_best_actions.json"
    )

    campaign_path = (
        "artifacts/integration/"
        "campaign_optimization_result.json"
    )

    campaign = read(campaign_path)

    risk = read(
        "artifacts/integration/financial_risk_analysis.json"
    )

    benchmark = read(
        "artifacts/integration/allocation_strategy_benchmark.json"
    )

    milp = read(
        "artifacts/metrics/independent_milp_validation.json"
    )

    candidates, population = (
        verify_eligibility_snapshot()
    )

    products = read(
        "datasets/demo/skillforge_products.json"
    )["products"]

    lead_ids = {
        row["lead_id"]
        for row in leads
    }

    check(
        len(leads) == len(lead_ids) == 500,
        "Unique demonstration population",
    )

    check(
        len(scores) == len(leads)
        and {
            row["lead_id"]
            for row in scores
        } == lead_ids,
        "Complete scoring population alignment",
    )

    check(
        len(segments["assignments"]) == len(leads)
        and {
            row["lead_id"]
            for row in segments["assignments"]
        } == lead_ids,
        "Complete segmentation population alignment",
    )

    check(
        len(nba["recommendations"]) == len(leads)
        and {
            row["lead_id"]
            for row in nba["recommendations"]
        } == lead_ids,
        "Complete recommendation population alignment",
    )

    check(
        all(
            row["conversion_probability"] is None
            for row in scores
            if row["prediction_mode"] != "predictive_ml"
        ),
        "Non-predictive probabilities remain null",
    )

    check(
        sum(
            row["size"]
            for row in segments["segments"]
        ) == len(leads),
        "Segment totals reconstruct population",
    )

    check(
        len(candidates) == nba[
            "eligible_marketing_candidate_count"
        ],
        "Eligibility candidate count matches NBA",
    )

    prepared = prepare_campaign_candidates(
        candidates,
        products,
    )

    selected = []

    for row in campaign["selected_actions"]:

        check_status = (
            row["execution_authorized"] is False
            and row["requires_approval"] is True
        )

        if not check_status:

            raise RuntimeError(
                "Invalid campaign approval state"
            )

        canonical = dict(row)

        canonical.pop("selection_status", None)

        canonical.pop("execution_authorized", None)

        selected.append(canonical)

    verified = evaluate_allocation(
        selected,
        campaign["campaign_config"],
        prepared,
    )

    check(
        verified["constraints_verified"],
        "Campaign allocation independently feasible",
    )

    check(
        campaign["optimality_proven"]
        and milp["optimality_proven"]
        and campaign["objective_value_paise"]
        == milp["objective_value_paise"],
        "Independent solver agreement",
    )

    check(
        verified["scenario_results"]["expected"][
            "expected_net_contribution_paise"
        ] == campaign["objective_value_paise"],
        "Selected campaign objective reconstructs",
    )

    check(
        risk["optimizer_result_sha256"]
        == sha256(campaign_path),
        "Financial risk matches exact optimizer artifact",
    )

    check(
        risk["selected_leads"]
        == verified["selected_leads"]
        and risk["marketing_cost_inr"]
        == verified["total_cost_inr"],
        "Financial risk allocation alignment",
    )

    check(
        benchmark["candidate_file_sha256"]
        == sha256(
            "artifacts/integration/"
            "eligible_action_candidates.json"
        ),
        "Benchmark candidate artifact matches",
    )

    cp_rows = [
        row
        for row in benchmark[
            "main_budget_comparison"
        ]
        if row["method"] == "cp_sat"
    ]

    check(
        len(cp_rows) == 1
        and round(
            cp_rows[0][
                "expected_net_contribution_inr"
            ] * 100
        ) == campaign["objective_value_paise"],
        "Main benchmark matches campaign objective",
    )

    check(
        benchmark["validation"][
            "all_constraints_verified"
        ],
        "All comparative allocations feasible",
    )

    check(
        benchmark["validation"][
            "cp_sat_dominance_certified"
        ],
        "Optimization dominance certified",
    )

    check(
        campaign["outreach_executed"] is False
        and nba["outreach_executed"] is False
        and risk["outreach_executed"] is False,
        "No external outreach executed",
    )

    bundle = load_model()

    metrics = get_model_metrics()

    global_shap = get_global_importance()

    check(
        bundle["model_version"]
        == metrics["model_version"]
        == global_shap["model_version"],
        "Model version consistent across artifacts",
    )

    calibration = read(
        "artifacts/models/calibration_metadata.json"
    )

    check(
        global_shap["bundle_sha256"]
        == calibration["bundle_sha256"],
        "Global SHAP matches trained model checksum",
    )

    figure_dir = Path("artifacts/figures")

    figures = sorted(
        path.name
        for path in figure_dir.glob("*.png")
        if path.stat().st_size > 0
    )

    check(
        len(figures) >= 23,
        "Scientific figure exports present",
    )

    report = {
        "audit_scope": "local_intelligence_engine",
        "checks_passed": len(checks),
        "checks_failed": 0,
        "checks": checks,
        "population_size": population,
        "prediction_mode_counts": dict(
            Counter(
                row["prediction_mode"]
                for row in scores
            )
        ),
        "model_version": bundle["model_version"],
        "eligible_candidates": len(candidates),
        "selected_customers": verified[
            "selected_leads"
        ],
        "optimal_expected_net_contribution_inr": (
            campaign["objective_value_inr"]
        ),
        "scientific_figure_count": len(figures),
        "scientific_figures": figures,
        "local_intelligence_audit_passed": True,
        "full_stack_api_integration_tested": False,
        "production_deployment_tested": False,
        "outreach_executed": False,
    }

    Path(
        "artifacts/metrics/intelligence_integration_audit.json"
    ).write_text(
        json.dumps(
            report,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print("\n" + "=" * 72)

    print(json.dumps(
        report,
        indent=2,
        allow_nan=False,
    ))

    print("\nLOCAL INTELLIGENCE INTEGRATION AUDIT PASSED")


if __name__ == "__main__":
    main()
