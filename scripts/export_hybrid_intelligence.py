import json
import time

from collections import Counter
from pathlib import Path

import pandas as pd

from backend.intelligence.hybrid_scoring import (
    score_lead,
    score_leads,
)

from backend.intelligence.segmentation import (
    assign_customer_segment,
    summarize_segments,
)

from backend.intelligence.hybrid_schemas import (
    HybridLead,
)


def save_json(path, data):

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


def main():

    data_path = Path(
        "datasets/demo/skillforge_leads.json"
    )

    dataset = json.loads(
        data_path.read_text(
            encoding="utf-8"
        )
    )

    if dataset["data_type"] != "synthetic_demonstration_only":
        raise ValueError("Unexpected dataset type")

    leads = dataset["leads"]

    integration_dir = Path(
        "artifacts/integration"
    )

    metrics_dir = Path(
        "artifacts/metrics"
    )

    print("=" * 70)
    print("GROWTHPILOT X - HYBRID INTELLIGENCE")
    print("=" * 70)

    start = time.perf_counter()

    scores = score_leads(
        leads,
        include_shap=False,
    )

    scoring_seconds = (
        time.perf_counter() - start
    )

    segment_start = time.perf_counter()

    report = summarize_segments(
        leads,
        scores,
    )

    segment_seconds = (
        time.perf_counter() - segment_start
    )

    counts = Counter(
        score["prediction_mode"]
        for score in scores
    )

    priority_counts_by_mode = {}

    for score in scores:

        mode = score["prediction_mode"]

        if mode not in priority_counts_by_mode:
            priority_counts_by_mode[mode] = Counter()

        priority_counts_by_mode[mode][
            score["priority"]
        ] += 1

    all_results = {
        "project": "GrowthPilot X",
        "business": "SkillForge Academy",
        "input_data_type": "synthetic_demonstration_only",
        "output_data_type": "actual_intelligence_engine_outputs",
        "lead_count": len(leads),
        "prediction_mode_counts": dict(counts),
        "priority_counts_by_mode": {
            key: dict(value)
            for key, value in priority_counts_by_mode.items()
        },
        "scoring_execution_seconds": scoring_seconds,
        "results": scores,
    }

    save_json(
        integration_dir / "hybrid_scoring_results.json",
        all_results,
    )

    report["input_data_type"] = (
        "synthetic_demonstration_only"
    )

    report["execution_seconds"] = segment_seconds

    save_json(
        integration_dir / "customer_segments.json",
        report,
    )

    summary_rows = []

    for segment in report["segments"]:

        summary_rows.append({
            "segment_id": segment["segment_id"],
            "segment_name": segment["segment_name"],
            "size": segment["size"],
            "share_pct": segment["share_pct"],
            "predictive_leads": segment[
                "prediction_mode_counts"
            ].get("predictive_ml", 0),
            "heuristic_leads": segment[
                "prediction_mode_counts"
            ].get("heuristic", 0),
            "email_consent_granted": segment[
                "email_consent_granted"
            ],
            "phone_consent_granted": segment[
                "phone_consent_granted"
            ],
        })

    pd.DataFrame(summary_rows).to_csv(
        metrics_dir / "segment_distribution.csv",
        index=False,
    )

    print("\nPREDICTION MODE DISTRIBUTION")

    for mode, count in sorted(counts.items()):

        print(f"{mode:<25}: {count}")

    print("\nCUSTOMER SEGMENT DISTRIBUTION")

    for segment in report["segments"]:

        print(
            f"{segment['segment_id']:<25}"
            f"{segment['size']:>5}"
            f" ({segment['share_pct']:.2f}%)"
        )

    selected = {}

    for lead, scoring in zip(leads, scores):

        if scoring["prediction_mode"] == "predictive_ml":

            key = "predictive_ml"

        elif scoring["prediction_mode"] == "heuristic":

            key = (
                "heuristic"
                if scoring["evidence_sufficient"]
                else "cold_start"
            )

        else:

            key = scoring["lifecycle_status"]

        if key not in selected:
            selected[key] = lead

    examples = {}

    for mode, lead in selected.items():

        scoring = score_lead(
            lead,
            include_shap=True,
        )

        examples[mode] = {
            "input": lead,
            "scoring": scoring,
            "segment": assign_customer_segment(
                lead,
                scoring,
            ),
        }

    save_json(
        integration_dir / "sample_hybrid_predictions.json",
        {
            "input_data_type": "synthetic_demonstration_only",
            "output_data_type": "actual_engine_outputs",
            "examples": examples,
        },
    )

    save_json(
        Path("contracts/hybrid_lead.schema.json"),
        HybridLead.model_json_schema(),
    )

    validation = {
        "total_leads": len(leads),
        "total_scoring_outputs": len(scores),
        "total_segment_assignments": len(
            report["assignments"]
        ),
        "segment_sizes_sum": sum(
            item["size"]
            for item in report["segments"]
        ),
        "invalid_non_ml_probabilities": sum(
            score["conversion_probability"] is not None
            for score in scores
            if score["prediction_mode"] != "predictive_ml"
        ),
        "unique_segment_assignments": len({
            item["lead_id"]
            for item in report["assignments"]
        }),
    }

    assert validation["total_leads"] == 500

    assert (
        validation["total_scoring_outputs"]
        == validation["total_leads"]
    )

    assert (
        validation["segment_sizes_sum"]
        == validation["total_leads"]
    )

    assert (
        validation["total_segment_assignments"]
        == validation["total_leads"]
    )

    assert (
        validation["unique_segment_assignments"]
        == validation["total_leads"]
    )

    assert (
        validation["invalid_non_ml_probabilities"]
        == 0
    )

    validation["all_checks_passed"] = True

    save_json(
        metrics_dir / "hybrid_intelligence_validation.json",
        validation,
    )

    print("\nVALIDATION")

    print(json.dumps(
        validation,
        indent=2,
    ))

    print(
        "\nHybrid scoring seconds:",
        scoring_seconds,
    )

    print(
        "Segmentation seconds:",
        segment_seconds,
    )

    print("\nHYBRID INTELLIGENCE EXPORT COMPLETED")


if __name__ == "__main__":
    main()
