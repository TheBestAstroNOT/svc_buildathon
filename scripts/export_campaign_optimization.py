import json
import hashlib

from pathlib import Path
from collections import Counter

import pandas as pd

from backend.intelligence.action_policy import (
    ACTIONS,
    POLICY_VERSION,
)

from backend.intelligence.next_best_action import (
    recommend_next_action,
)

from backend.intelligence.campaign_schemas import (
    CampaignConfig,
    CampaignCandidate,
    ProductEconomics,
)

from backend.intelligence.campaign_optimizer import (
    optimize_campaign,
    prepare_campaign_candidates,
    parse_snapshot,
)

from backend.intelligence.response_model import (
    RESPONSE_RATES,
    SCENARIO_MULTIPLIERS,
)


def read_json(path):

    return json.loads(
        Path(path).read_text(
            encoding="utf-8-sig"
        )
    )


def save_json(path, data):

    path = Path(path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    path.write_text(
        json.dumps(
            data,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )


def unique_lookup(rows):

    lookup = {
        row["lead_id"]: row
        for row in rows
    }

    if len(lookup) != len(rows):

        raise ValueError(
            "Duplicate lead IDs"
        )

    return lookup


def candidate_signature(row):

    return json.dumps(
        CampaignCandidate.model_validate(
            row
        ).model_dump(mode="json"),
        sort_keys=True,
        allow_nan=False,
    )


def verify_eligibility_snapshot():

    dataset = read_json(
        "datasets/demo/skillforge_leads.json"
    )

    history = read_json(
        "datasets/demo/skillforge_contact_history.json"
    )

    scoring = read_json(
        "artifacts/integration/hybrid_scoring_results.json"
    )

    exported = read_json(
        "artifacts/integration/eligible_action_candidates.json"
    )

    leads = unique_lookup(
        dataset["leads"]
    )

    states = unique_lookup(
        history["contact_states"]
    )

    scores = unique_lookup(
        scoring["results"]
    )

    if not (
        set(leads) == set(states) == set(scores)
    ):

        raise ValueError(
            "Population alignment failed"
        )

    if exported["policy_version"] != POLICY_VERSION:

        raise ValueError(
            "Candidate policy version mismatch"
        )

    reconstructed = []

    expected_snapshot = parse_snapshot(
        history["as_of"]
    )

    if (
        parse_snapshot(exported["scenario_as_of"])
        != expected_snapshot
    ):

        raise ValueError(
            "Exported snapshot timestamp mismatch"
        )

    for lead_id, lead in leads.items():

        if (
            parse_snapshot(states[lead_id]["as_of"])
            != expected_snapshot
        ):

            raise ValueError(
                "Contact state timestamp mismatch"
            )

        result = recommend_next_action(
            lead,
            states[lead_id],
            scoring=scores[lead_id],
        )

        for action in result[
            "eligible_marketing_actions"
        ]:

            reconstructed.append({
                "lead_id": lead_id,
                "product_id": lead["product_id"],
                "segment_id": result["segment_id"],
                "prediction_mode": result["prediction_mode"],
                "conversion_probability": result[
                    "conversion_probability"
                ],
                "priority_score": result["priority_score"],
                "priority": result["priority"],
                "purchase_intent": lead[
                    "heuristic_features"
                ]["purchase_intent"],
                "action_id": action["action_id"],
                "channel": action["channel"],
                "cost_inr": action["cost_inr"],
                "eligible": action["eligible"],
                "requires_approval": action[
                    "requires_approval"
                ],
                "evaluated_at": action["evaluated_at"],
                "policy_version": action["policy_version"],
            })

    original = exported["candidates"]

    if exported["candidate_count"] != len(original):

        raise ValueError(
            "Candidate count mismatch"
        )

    if Counter(
        candidate_signature(row)
        for row in original
    ) != Counter(
        candidate_signature(row)
        for row in reconstructed
    ):

        raise ValueError(
            "Saved eligibility candidates disagree with reconstructed policy"
        )

    print(
        "Eligibility snapshot revalidated:",
        len(reconstructed),
        "candidates",
    )

    return reconstructed, len(leads)


def main():

    print("=" * 72)
    print("GROWTHPILOT X - CAMPAIGN OPTIMIZATION")
    print("=" * 72)

    candidates, population = (
        verify_eligibility_snapshot()
    )

    products = read_json(
        "datasets/demo/skillforge_products.json"
    )["products"]

    config = CampaignConfig(
        budget_inr=5000.0,
        email_capacity=140,
        phone_capacity=35,
        webinar_capacity=40,
        max_selected_leads=500,
        campaign_horizon_days=14,
        objective_scenario="expected",
        time_limit_seconds=15.0,
        solver_workers=1,
        random_seed=42,
    )

    result = optimize_campaign(
        candidates,
        products,
        config,
    )

    if not result["has_solver_solution"]:

        raise RuntimeError(
            "No certified optimizer solution; inspect solver status"
        )

    result["project"] = "GrowthPilot X"

    result["business"] = "SkillForge Academy"

    result["population_size"] = population

    result["input_data_type"] = (
        "synthetic_demonstration_only"
    )

    result["financial_data_type"] = (
        "assumption_based_incremental_economics"
    )

    result["eligibility_snapshot_revalidated"] = True

    result["candidate_file_sha256"] = (
        hashlib.sha256(
            Path(
                "artifacts/integration/eligible_action_candidates.json"
            ).read_bytes()
        ).hexdigest()
    )

    allocation = result["allocation"]

    summary = {
        key: value
        for key, value in result.items()
        if key != "selected_actions"
    }

    save_json(
        "artifacts/integration/campaign_optimization_result.json",
        result,
    )

    save_json(
        "artifacts/metrics/campaign_optimization_summary.json",
        summary,
    )

    save_json(
        "artifacts/integration/campaign_economic_candidates.json",
        {
            "input_data_type": "synthetic_demonstration_only",
            "candidate_count": len(candidates),
            "candidates": prepare_campaign_candidates(
                candidates,
                products,
            ),
        },
    )

    save_json(
        "artifacts/integration/campaign_response_assumptions.json",
        {
            "response_rates": RESPONSE_RATES,
            "scenario_multipliers": {
                key: float(value)
                for key, value in (
                    SCENARIO_MULTIPLIERS.items()
                )
            },
            "is_causal_model": False,
            "currency": "INR",
            "actions": ACTIONS,
            "products": products,
        },
    )

    rows = []

    for item in result["selected_actions"]:

        expected = item["scenarios"]["expected"]

        rows.append({
            "lead_id": item["lead_id"],
            "action_id": item["action_id"],
            "product_id": item["product_id"],
            "segment_id": item["segment_id"],
            "prediction_mode": item["prediction_mode"],
            "conversion_probability": item[
                "conversion_probability"
            ],
            "priority_score": item["priority_score"],
            "purchase_intent": item["purchase_intent"],
            "cost_inr": item["cost_inr"],
            "margin_inr": item["contribution_margin_inr"],
            "assumed_incremental_conversion_probability": (
                expected["incremental_conversion_probability"]
            ),
            "expected_incremental_revenue_inr": (
                expected["expected_incremental_revenue_inr"]
            ),
            "expected_net_contribution_inr": (
                expected["expected_net_contribution_inr"]
            ),
            "requires_approval": item["requires_approval"],
        })

    columns = [
        "lead_id",
        "action_id",
        "product_id",
        "segment_id",
        "prediction_mode",
        "conversion_probability",
        "priority_score",
        "purchase_intent",
        "cost_inr",
        "margin_inr",
        "assumed_incremental_conversion_probability",
        "expected_incremental_revenue_inr",
        "expected_net_contribution_inr",
        "requires_approval",
    ]

    pd.DataFrame(
        rows,
        columns=columns,
    ).to_csv(
        "artifacts/integration/optimized_campaign_allocations.csv",
        index=False,
    )

    save_json(
        "contracts/campaign_config.schema.json",
        CampaignConfig.model_json_schema(),
    )

    save_json(
        "contracts/campaign_candidate.schema.json",
        CampaignCandidate.model_json_schema(),
    )

    save_json(
        "contracts/product_economics.schema.json",
        ProductEconomics.model_json_schema(),
    )

    save_json(
        "artifacts/integration/sample_campaign_optimizer_io.json",
        {
            "request": config.model_dump(mode="json"),
            "response_summary": summary,
            "sample_selected_actions": (
                result["selected_actions"][:3]
            ),
        },
    )

    validation = {
        "population_size": population,
        "eligible_candidates": len(candidates),
        "eligibility_snapshot_revalidated": True,
        "selected_actions": allocation["selected_action_count"],
        "unique_selected_leads": len({
            row["lead_id"]
            for row in result["selected_actions"]
        }),
        "budget_satisfied": (
            allocation["total_cost_paise"]
            <= 500000
        ),
        "all_constraints_verified": (
            allocation["constraints_verified"]
        ),
        "all_selected_actions_eligible": all(
            row["eligible"]
            for row in result["selected_actions"]
        ),
        "all_selected_actions_require_approval": all(
            row["requires_approval"]
            for row in result["selected_actions"]
        ),
        "non_positive_selected_actions": sum(
            row["scenarios"]["expected"][
                "expected_net_contribution_paise"
            ] <= 0
            for row in result["selected_actions"]
        ),
        "solver_status": result["solver_status"],
        "optimality_proven": result["optimality_proven"],
    }

    assert validation["selected_actions"] == (
        validation["unique_selected_leads"]
    )

    assert validation["budget_satisfied"]

    assert validation["all_constraints_verified"]

    assert validation["all_selected_actions_eligible"]

    assert validation[
        "all_selected_actions_require_approval"
    ]

    assert validation[
        "non_positive_selected_actions"
    ] == 0

    validation["validation_passed"] = True

    save_json(
        "artifacts/metrics/campaign_optimizer_validation.json",
        validation,
    )

    print("\nSOLVER STATUS")
    print(result["solver_status"])
    print("Optimality proven:", result["optimality_proven"])
    print("Objective INR:", result["objective_value_inr"])
    print("Best bound INR:", result["best_objective_bound_inr"])
    print("Optimality gap:", result["optimality_gap_pct"])

    print("\nALLOCATION SUMMARY")
    print(json.dumps(
        allocation,
        indent=2,
        allow_nan=False,
    ))

    print("\nVALIDATION")
    print(json.dumps(
        validation,
        indent=2,
    ))

    print(
        "\nSolver wall time:",
        result["solver_wall_time_seconds"],
    )

    print(
        "Total optimization time:",
        result["total_execution_seconds"],
    )

    print("\nCAMPAIGN OPTIMIZATION COMPLETED")


if __name__ == "__main__":
    main()
