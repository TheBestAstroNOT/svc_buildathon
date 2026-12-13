import json
import time

from collections import Counter
from pathlib import Path

import pandas as pd

from backend.intelligence.action_schemas import (
    ContactState,
)

from backend.intelligence.action_policy import (
    ACTIONS,
    POLICY_VERSION,
)

from backend.intelligence.next_best_action import (
    recommend_next_action,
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


def unique_lookup(records):

    lookup = {
        record["lead_id"]: record
        for record in records
    }

    if len(lookup) != len(records):

        raise ValueError(
            "Duplicate lead IDs in input artifact"
        )

    return lookup


def main():

    print("=" * 70)
    print("GROWTHPILOT X - NEXT BEST ACTION ENGINE")
    print("=" * 70)

    dataset = read_json(
        "datasets/demo/skillforge_leads.json"
    )

    history = read_json(
        "datasets/demo/skillforge_contact_history.json"
    )

    scores = read_json(
        "artifacts/integration/hybrid_scoring_results.json"
    )

    leads = dataset["leads"]

    states = unique_lookup(
        history["contact_states"]
    )

    scoring_lookup = unique_lookup(
        scores["results"]
    )

    lead_ids = {
        lead["lead_id"]
        for lead in leads
    }

    assert len(lead_ids) == len(leads)

    if not (
        lead_ids
        == set(states)
        == set(scoring_lookup)
    ):
        raise ValueError(
            "Input population mismatch"
        )

    start = time.perf_counter()

    recommendations = []

    candidates = []

    all_candidate_rows = []

    blocking_reasons = Counter()

    selected_examples = {}

    for lead in leads:

        lead_id = lead["lead_id"]

        result = recommend_next_action(
            lead,
            states[lead_id],
            scoring=scoring_lookup[lead_id],
        )

        recommendations.append(result)

        for action in result[
            "blocked_marketing_actions"
        ]:

            blocking_reasons.update(
                action["blocking_reasons"]
            )

        for action in result[
            "all_action_candidates"
        ]:

            if action["is_outbound"]:

                all_candidate_rows.append({
                    "lead_id": lead_id,
                    "segment_id": result["segment_id"],
                    **action,
                })

        for action in result[
            "eligible_marketing_actions"
        ]:

            candidates.append({
                "lead_id": lead_id,
                "product_id": lead["product_id"],
                "segment_id": result["segment_id"],
                "prediction_mode": result[
                    "prediction_mode"
                ],
                "conversion_probability": result[
                    "conversion_probability"
                ],
                "priority_score": result[
                    "priority_score"
                ],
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
                "evaluated_at": action[
                    "evaluated_at"
                ],
                "policy_version": action[
                    "policy_version"
                ],
            })

        action_id = result[
            "recommended_action"
        ]

        if action_id not in selected_examples:

            selected_examples[action_id] = {
                "input": lead,
                "contact_state": states[lead_id],
                "recommendation": result,
            }

    execution_seconds = (
        time.perf_counter() - start
    )

    counts = Counter(
        item["recommended_action"]
        for item in recommendations
    )

    eligible_counts = Counter(
        item["action_id"]
        for item in candidates
    )

    total_recommended_cost = sum(
        item["recommended_action_cost_inr"]
        for item in recommendations
    )

    eligible_lead_ids = {
        item["lead_id"]
        for item in candidates
    }

    for result in recommendations:

        chosen = next(
            item
            for item in result[
                "all_action_candidates"
            ]
            if item["action_id"] == result[
                "recommended_action"
            ]
        )

        if not chosen["eligible"]:

            raise ValueError(
                "Ineligible action was recommended"
            )

        if chosen["is_outbound"]:

            if not result["requires_approval"]:

                raise ValueError(
                    "Outbound action missing approval"
                )

    candidate_keys = {
        (
            item["lead_id"],
            item["action_id"],
        )
        for item in candidates
    }

    assert len(candidate_keys) == len(candidates)

    assert all(
        item["eligible"]
        for item in candidates
    )

    assert len(all_candidate_rows) == (
        len(leads) * 3
    )

    summary = {
        "project": "GrowthPilot X",
        "business": "SkillForge Academy",
        "input_data_type": "synthetic_demonstration_only",
        "output_data_type": "actual_policy_engine_outputs",
        "policy_version": POLICY_VERSION,
        "scenario_as_of": history["as_of"],
        "total_leads": len(leads),
        "recommendation_counts": dict(counts),
        "eligible_leads": len(eligible_lead_ids),
        "eligible_marketing_candidate_count": len(
            candidates
        ),
        "eligible_candidate_counts_by_action": dict(
            eligible_counts
        ),
        "evaluated_marketing_candidates": len(
            all_candidate_rows
        ),
        "blocked_marketing_candidate_count": (
            len(all_candidate_rows) - len(candidates)
        ),
        "blocking_reason_counts": dict(
            blocking_reasons
        ),
        "recommended_action_total_cost_inr": (
            total_recommended_cost
        ),
        "budget_optimization_applied": False,
        "outreach_executed": False,
        "execution_seconds": execution_seconds,
        "validation_passed": True,
    }

    save_json(
        "artifacts/integration/next_best_actions.json",
        {
            **summary,
            "recommendations": recommendations,
        },
    )

    save_json(
        "artifacts/integration/sample_next_best_actions.json",
        {
            "input_data_type": "synthetic_demonstration_only",
            "examples": selected_examples,
        },
    )

    save_json(
        "artifacts/integration/eligible_action_candidates.json",
        {
            "data_type": "synthetic_campaign_candidates",
            "policy_version": POLICY_VERSION,
            "scenario_as_of": history["as_of"],
            "candidate_count": len(candidates),
            "candidates": candidates,
        },
    )

    save_json(
        "artifacts/metrics/next_best_action_summary.json",
        summary,
    )

    save_json(
        "artifacts/integration/action_catalogue.json",
        {
            "policy_version": POLICY_VERSION,
            "cost_source": "fictional_business_assumptions",
            "currency": "INR",
            "actions": ACTIONS,
        },
    )

    save_json(
        "contracts/contact_state.schema.json",
        ContactState.model_json_schema(),
    )

    rows = []

    for action_id in ACTIONS:

        rows.append({
            "action_id": action_id,
            "recommended_count": counts.get(
                action_id, 0
            ),
            "eligible_marketing_candidates": (
                eligible_counts.get(action_id, 0)
            ),
            "cost_per_action_inr": ACTIONS[
                action_id
            ]["cost_inr"],
            "recommended_total_cost_inr": (
                counts.get(action_id, 0)
                * ACTIONS[action_id]["cost_inr"]
            ),
        })

    pd.DataFrame(rows).to_csv(
        "artifacts/metrics/recommended_action_distribution.csv",
        index=False,
    )

    pd.DataFrame([
        {
            "blocking_reason": reason,
            "count": count,
        }
        for reason, count in (
            blocking_reasons.most_common()
        )
    ]).to_csv(
        "artifacts/metrics/action_blocking_reasons.csv",
        index=False,
    )

    print("\nRECOMMENDED ACTION DISTRIBUTION")

    for action_id in ACTIONS:

        print(
            f"{action_id:<25}: "
            f"{counts.get(action_id, 0)}"
        )

    print("\nELIGIBLE MARKETING CANDIDATES")

    for action_id, count in sorted(
        eligible_counts.items()
    ):

        print(
            f"{action_id:<25}: {count}"
        )

    print("\nVALIDATION AND PERFORMANCE")

    print(
        json.dumps(
            summary,
            indent=2,
            allow_nan=False,
        )
    )

    print("\nNEXT BEST ACTION EXPORT COMPLETED")


if __name__ == "__main__":
    main()
