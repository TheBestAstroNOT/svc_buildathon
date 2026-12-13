import hashlib
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from backend.intelligence.config import (
    MODEL_DIR,
    METRICS_DIR,
    FIGURES_DIR,
)

from backend.intelligence.preprocessing import load_dataset

from backend.intelligence.data_split import (
    create_stratified_split,
)

from backend.intelligence.train import verify_manifest

from backend.intelligence.explainability import (
    explain_batch,
    compute_global_importance,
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


def save_plot(filename):

    plt.tight_layout()

    plt.savefig(
        FIGURES_DIR / filename,
        dpi=200,
        bbox_inches="tight",
    )

    plt.close()


def plot_global_importance(report):

    table = pd.DataFrame(
        report["importance"]
    )

    table = table.sort_values(
        "mean_absolute_shap"
    )

    plt.figure(figsize=(9, 5))

    plt.barh(
        table["feature"],
        table["mean_absolute_shap"],
    )

    plt.xlabel("Mean absolute grouped SHAP (log-odds)")

    plt.title(
        "GrowthPilot X - Global Feature Importance"
    )

    plt.grid(
        axis="x",
        alpha=0.2,
    )

    save_plot(
        "global_shap_importance.png"
    )


def plot_individual_explanation(explanation):

    rows = explanation["ranked_contributions"]

    names = [
        item["feature"]
        for item in rows
    ]

    values = [
        item["contribution"]
        for item in rows
    ]

    colors = [
        "#15803d" if value >= 0 else "#b91c1c"
        for value in values
    ]

    fig, ax = plt.subplots(
        figsize=(9, 5)
    )

    ax.barh(
        names,
        values,
        color=colors,
    )

    ax.invert_yaxis()

    ax.axvline(
        0,
        color="gray",
        linewidth=1,
    )

    ax.set_xlabel(
        "SHAP contribution to log-odds"
    )

    probability = explanation[
        "conversion_probability"
    ]

    ax.set_title(
        explanation["lead_id"]
        + f" | Predicted propensity: {probability:.2%}"
    )

    ax.grid(
        axis="x",
        alpha=0.2,
    )

    save_plot(
        explanation["lead_id"] + "_shap.png"
    )


def main():

    start = time.perf_counter()

    print("=" * 72)
    print("GROWTHPILOT X - SHAP EXPLAINABILITY EXPORT")
    print("=" * 72)

    calibration = json.loads(
        (
            MODEL_DIR / "calibration_metadata.json"
        ).read_text(encoding="utf-8")
    )

    X, y = load_dataset()

    partitions = create_stratified_split(
        X,
        y,
    )

    manifest_hash = verify_manifest(
        partitions,
        len(y),
    )

    if manifest_hash != calibration["split_manifest_sha256"]:
        raise ValueError(
            "Global explanation split mismatch"
        )

    calibration_idx = partitions["calibration"]

    X_global = X.iloc[calibration_idx]

    print(
        "Global explanation sample:",
        len(X_global),
    )

    global_start = time.perf_counter()

    global_report = compute_global_importance(
        X_global,
        sample_scope="source_dataset_calibration_partition",
    )

    global_report["bundle_sha256"] = (
        calibration["bundle_sha256"]
    )

    global_report["split_manifest_sha256"] = (
        manifest_hash
    )

    global_report["execution_time_seconds"] = (
        time.perf_counter() - global_start
    )

    save_json(
        METRICS_DIR / "global_shap_importance.json",
        global_report,
    )

    pd.DataFrame(
        global_report["importance"]
    ).to_csv(
        METRICS_DIR / "global_shap_importance.csv",
        index=False,
    )

    pd.DataFrame(
        global_report["transformed_importance"]
    ).to_csv(
        METRICS_DIR / "transformed_shap_importance.csv",
        index=False,
    )

    plot_global_importance(
        global_report
    )

    print("\nGLOBAL FEATURE IMPORTANCE")

    for item in global_report["importance"]:

        print(
            f"{item['rank']}. "
            f"{item['feature']:<32} "
            f"mean_abs_shap={item['mean_absolute_shap']:.6f}, "
            f"share={item['importance_share_pct']:.2f}%"
        )

    integration_dir = Path(
        "artifacts/integration"
    )

    sample_data = json.loads(
        (
            integration_dir
            / "sample_predictions.json"
        ).read_text(encoding="utf-8")
    )

    requests = [
        item["input"]
        for item in sample_data["leads"]
    ]

    explanations = explain_batch(
        requests
    )

    for expected, explanation in zip(
        sample_data["leads"],
        explanations,
    ):

        original_probability = expected[
            "prediction"
        ]["conversion_probability"]

        if not np.isclose(
            original_probability,
            explanation["conversion_probability"],
            atol=1e-6,
            rtol=0,
        ):
            raise ValueError(
                "Exported prediction changed"
            )

        plot_individual_explanation(
            explanation
        )

    sample_report = {
        "project": "GrowthPilot X",
        "business": "SkillForge Academy",
        "input_data_type": "synthetic_demonstration_leads",
        "explanation_data_type": "actual_model_shap",
        "bundle_sha256": calibration["bundle_sha256"],
        "output_scale": "log_odds",
        "explanations": explanations,
    }

    save_json(
        integration_dir / "sample_shap_explanations.json",
        sample_report,
    )

    save_json(
        integration_dir / "global_shap_importance.json",
        global_report,
    )

    print("\nINDIVIDUAL EXPLANATIONS")

    for explanation in explanations:

        print("\nLead:", explanation["lead_id"])

        print(
            "Conversion probability:",
            explanation["conversion_probability"],
        )

        print(
            "Base value:",
            explanation["base_value"],
        )

        print(
            "Raw model output:",
            explanation["raw_model_output"],
        )

        for item in explanation["ranked_contributions"]:

            print(
                f"  {item['feature']:<32}"
                f" {item['contribution']:+.8f}"
                f" ({item['direction']})"
            )

        print(
            "Additivity error:",
            explanation["additivity_error"],
        )

        print(
            "Probability reconstruction error:",
            explanation["probability_reconstruction_error"],
        )

    print("\nGLOBAL VALIDATION")

    print(
        "Maximum additivity error:",
        global_report["max_additivity_error"],
    )

    print(
        "Maximum probability reconstruction error:",
        global_report[
            "max_probability_reconstruction_error"
        ],
    )

    print(
        "Global SHAP execution seconds:",
        global_report["execution_time_seconds"],
    )

    print(
        "Total export seconds:",
        time.perf_counter() - start,
    )

    print("\nSHAP EXPLAINABILITY EXPORT COMPLETED")
    print("=" * 72)


if __name__ == "__main__":
    main()
