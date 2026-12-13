import json
from pathlib import Path

from backend.intelligence.predictor import (
    predict_batch,
    get_model_metrics,
)


def main():

    leads = [
        {
            "lead_id": "skillforge-demo-001",
            "features": {
                "lead_origin": "Landing Page Submission",
                "lead_source": "Google",
                "total_visits": 9.0,
                "total_time_spent_on_website": 1200.0,
                "page_views_per_visit": 4.5,
            },
        },
        {
            "lead_id": "skillforge-demo-002",
            "features": {
                "lead_origin": "API",
                "lead_source": "Organic Search",
                "total_visits": 3.0,
                "total_time_spent_on_website": 300.0,
                "page_views_per_visit": 2.0,
            },
        },
        {
            "lead_id": "skillforge-demo-003",
            "features": {
                "lead_origin": "Landing Page Submission",
                "lead_source": "Direct Traffic",
                "total_visits": 1.0,
                "total_time_spent_on_website": 25.0,
                "page_views_per_visit": 1.0,
            },
        },
    ]

    predictions = predict_batch(leads)

    output = {
        "project": "GrowthPilot X",
        "business": "SkillForge Academy",
        "input_data_type": (
            "synthetic_demonstration_leads"
        ),
        "prediction_data_type": (
            "actual_model_inference"
        ),
        "validation_scope": (
            "source_dataset_only"
        ),
        "leads": [
            {
                "input": lead,
                "prediction": prediction,
            }
            for lead, prediction in zip(
                leads,
                predictions,
            )
        ],
    }

    output_dir = Path(
        "artifacts/integration"
    )

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    prediction_path = (
        output_dir / "sample_predictions.json"
    )

    prediction_path.write_text(
        json.dumps(
            output,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    metrics = get_model_metrics()

    metrics_path = (
        output_dir / "sample_model_metrics.json"
    )

    metrics_path.write_text(
        json.dumps(
            metrics,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print("=" * 70)
    print("GROWTHPILOT X - LIVE PREDICTION EXPORT")
    print("=" * 70)

    print(json.dumps(
        output,
        indent=2,
    ))

    print("\nPREDICTION SUMMARY")

    for prediction in predictions:

        print(
            f"{prediction['lead_id']}: "
            f"probability="
            f"{prediction['conversion_probability']:.6f}, "
            f"score="
            f"{prediction['priority_score']:.2f}, "
            f"priority="
            f"{prediction['priority']}"
        )

    print("\nCreated:", prediction_path)
    print("Created:", metrics_path)

    print("\nEXPORT COMPLETED SUCCESSFULLY")


if __name__ == "__main__":
    main()
