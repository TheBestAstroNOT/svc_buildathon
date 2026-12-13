import hashlib
import json
import time

import joblib
import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from sklearn.metrics import (
    roc_curve,
    precision_recall_curve,
    ConfusionMatrixDisplay,
    roc_auc_score,
    average_precision_score,
    brier_score_loss,
)

from sklearn.calibration import calibration_curve

from .config import (
    MODEL_DIR,
    METRICS_DIR,
    FIGURES_DIR,
    PROCESSED_DIR,
    RANDOM_STATE,
)

from .preprocessing import (
    load_dataset,
    create_feature_groups,
)

from .data_split import create_stratified_split
from .train import verify_manifest
from .evaluate import evaluate_predictions, precision_at_k

from .calibration import (
    apply_calibrator,
    expected_calibration_error,
)


THRESHOLD = 0.50
BOOTSTRAP_ITERATIONS = 1000


def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_json(path, data):
    path.write_text(
        json.dumps(data, indent=2, allow_nan=False),
        encoding="utf-8",
    )


def predict_bundle(bundle, X):
    raw = bundle["pipeline"].predict_proba(X)[:, 1]

    return apply_calibrator(
        bundle["calibration_method"],
        bundle["calibrator"],
        raw,
    )


def bootstrap_confidence_intervals(
    y, probabilities, iterations=BOOTSTRAP_ITERATIONS
):
    y = np.asarray(y, dtype=int)
    p = np.asarray(probabilities, dtype=float)

    rng = np.random.default_rng(RANDOM_STATE)

    results = {
        "roc_auc": [],
        "average_precision": [],
        "brier_score": [],
        "precision_at_10_pct": [],
    }

    for _ in range(iterations):
        idx = rng.integers(0, len(y), size=len(y))

        yy = y[idx]
        pp = p[idx]

        if len(np.unique(yy)) < 2:
            continue

        results["roc_auc"].append(
            roc_auc_score(yy, pp)
        )

        results["average_precision"].append(
            average_precision_score(yy, pp)
        )

        results["brier_score"].append(
            brier_score_loss(yy, pp)
        )

        results["precision_at_10_pct"].append(
            precision_at_k(yy, pp, 0.10)
        )

    return {
        metric: {
            "lower_95": float(
                np.percentile(values, 2.5)
            ),
            "upper_95": float(
                np.percentile(values, 97.5)
            ),
            "valid_bootstrap_samples": len(values),
        }
        for metric, values in results.items()
    }


def assess_subset(y, p, mask):
    y = np.asarray(y)[mask]
    p = np.asarray(p)[mask]

    if len(y) == 0:
        return {"rows": 0}

    result = {
        "rows": int(len(y)),
        "conversion_rate": float(y.mean()),
        "brier_score": float(
            brier_score_loss(y, p)
        ),
    }

    if len(np.unique(y)) == 2:
        result.update(
            evaluate_predictions(y, p, THRESHOLD)
        )

        result["ece"] = expected_calibration_error(
            y, p
        )

    return result


def benchmark_latency(bundle, X):
    single = X.iloc[[0]]
    batch = X.iloc[:min(500, len(X))]

    for _ in range(5):
        predict_bundle(bundle, single)
        predict_bundle(bundle, batch)

    single_times = []
    batch_times = []

    for _ in range(50):
        start = time.perf_counter()

        predict_bundle(bundle, single)

        single_times.append(
            (time.perf_counter() - start) * 1000
        )

    for _ in range(20):
        start = time.perf_counter()

        predict_bundle(bundle, batch)

        batch_times.append(
            (time.perf_counter() - start) * 1000
        )

    return {
        "single_lead_median_ms": float(
            np.median(single_times)
        ),
        "single_lead_p95_ms": float(
            np.percentile(single_times, 95)
        ),
        "batch_rows": int(len(batch)),
        "batch_median_ms": float(
            np.median(batch_times)
        ),
        "batch_p95_ms": float(
            np.percentile(batch_times, 95)
        ),
        "scope": (
            "Local CPU inference including fitted "
            "preprocessing and calibration. "
            "Excludes API and database latency."
        ),
    }


def save_figure(filename):
    plt.tight_layout()

    plt.savefig(
        FIGURES_DIR / filename,
        dpi=200,
        bbox_inches="tight",
    )

    plt.close()


def generate_figures(y, p, metrics):

    plt.rcParams.update({
        "font.size": 11,
        "axes.spines.top": False,
        "axes.spines.right": False,
    })

    # 1. ROC curve

    fpr, tpr, _ = roc_curve(y, p)

    plt.figure(figsize=(7, 5))

    plt.plot(
        fpr, tpr,
        linewidth=2.2,
        label=f"CatBoost AUC = {metrics['roc_auc']:.4f}",
    )

    plt.plot(
        [0, 1], [0, 1],
        "--", color="gray",
        label="Random baseline",
    )

    plt.xlabel("False positive rate")
    plt.ylabel("True positive rate")
    plt.title("GrowthPilot X - Held-out ROC Curve")
    plt.legend(loc="lower right")
    plt.grid(alpha=0.2)

    save_figure("final_roc_curve.png")

    pd.DataFrame({
        "false_positive_rate": fpr,
        "true_positive_rate": tpr,
    }).to_csv(
        METRICS_DIR / "final_roc_curve.csv",
        index=False,
    )

    # 2. Precision-recall curve

    precision, recall, _ = precision_recall_curve(y, p)

    plt.figure(figsize=(7, 5))

    plt.plot(
        recall, precision,
        linewidth=2.2,
        label=f"CatBoost AP = {metrics['average_precision']:.4f}",
    )

    plt.axhline(
        y.mean(),
        linestyle="--",
        color="gray",
        label=f"Prevalence = {y.mean():.4f}",
    )

    plt.xlabel("Recall")
    plt.ylabel("Precision")
    plt.title("GrowthPilot X - Precision-Recall Curve")
    plt.legend()
    plt.grid(alpha=0.2)

    save_figure("final_precision_recall.png")

    pd.DataFrame({
        "recall": recall,
        "precision": precision,
    }).to_csv(
        METRICS_DIR / "final_precision_recall.csv",
        index=False,
    )

    # 3. Reliability diagram

    observed, predicted = calibration_curve(
        y, p,
        n_bins=10,
        strategy="uniform",
    )

    plt.figure(figsize=(7, 5))

    plt.plot(
        [0, 1], [0, 1],
        "--", color="gray",
        label="Perfect calibration",
    )

    plt.plot(
        predicted,
        observed,
        "o-",
        linewidth=2,
        label="Selected probability model",
    )

    plt.xlabel("Mean predicted probability")
    plt.ylabel("Observed conversion rate")
    plt.title("GrowthPilot X - Reliability Diagram")
    plt.legend()
    plt.grid(alpha=0.2)

    save_figure("final_calibration_curve.png")

    pd.DataFrame({
        "mean_predicted_probability": predicted,
        "observed_conversion_rate": observed,
    }).to_csv(
        METRICS_DIR / "final_calibration_curve.csv",
        index=False,
    )

    # 4. Confusion matrix

    cm = metrics["confusion_matrix"]

    matrix = np.array([
        [cm["tn"], cm["fp"]],
        [cm["fn"], cm["tp"]],
    ])

    fig, ax = plt.subplots(figsize=(6, 5))

    ConfusionMatrixDisplay(
        confusion_matrix=matrix,
        display_labels=[
            "Not converted",
            "Converted",
        ],
    ).plot(
        ax=ax,
        cmap="Blues",
        colorbar=False,
        values_format="d",
    )

    ax.set_title(
        "Held-out Confusion Matrix (Threshold = 0.50)"
    )

    save_figure("final_confusion_matrix.png")

    # 5. Marketing lift curve

    fractions = np.arange(1, 101) / 100

    lifts = [
        precision_at_k(y, p, float(f)) / y.mean()
        for f in fractions
    ]

    plt.figure(figsize=(7, 5))

    plt.plot(
        fractions * 100,
        lifts,
        linewidth=2.2,
        label="CatBoost lead ranking",
    )

    plt.axhline(
        1,
        linestyle="--",
        color="gray",
        label="Random targeting",
    )

    plt.xlabel("Percentage of leads selected")
    plt.ylabel("Cumulative targeting lift")
    plt.title("GrowthPilot X - Marketing Lift Curve")
    plt.legend()
    plt.grid(alpha=0.2)

    save_figure("final_lift_curve.png")

    pd.DataFrame({
        "percentage_selected": fractions * 100,
        "lift": lifts,
    }).to_csv(
        METRICS_DIR / "final_lift_curve.csv",
        index=False,
    )

    # 6. Cumulative gains curve

    gains = []

    for f in fractions:
        k = int(np.ceil(len(y) * f))

        hits = precision_at_k(y, p, float(f)) * k

        gains.append(hits / y.sum())

    plt.figure(figsize=(7, 5))

    plt.plot(
        fractions * 100,
        np.asarray(gains) * 100,
        linewidth=2.2,
        label="CatBoost lead ranking",
    )

    plt.plot(
        [0, 100], [0, 100],
        "--", color="gray",
        label="Random targeting",
    )

    plt.xlabel("Percentage of leads selected")
    plt.ylabel("Percentage of converters captured")
    plt.title("GrowthPilot X - Cumulative Gains")
    plt.legend()
    plt.grid(alpha=0.2)

    save_figure("final_cumulative_gains.png")

    pd.DataFrame({
        "percentage_selected": fractions * 100,
        "percentage_converters_captured":
            np.asarray(gains) * 100,
    }).to_csv(
        METRICS_DIR / "final_cumulative_gains.csv",
        index=False,
    )

    # 7. Probability distributions

    plt.figure(figsize=(7, 5))

    bins = np.linspace(0, 1, 21)

    plt.hist(
        p[y == 0],
        bins=bins,
        alpha=0.6,
        label="Not converted",
    )

    plt.hist(
        p[y == 1],
        bins=bins,
        alpha=0.6,
        label="Converted",
    )

    plt.xlabel("Predicted conversion probability")
    plt.ylabel("Number of leads")
    plt.title("Held-out Probability Distribution")
    plt.legend()

    save_figure("final_probability_distribution.png")

    # Structured histogram data for frontend

    negative_counts, _ = np.histogram(
        p[y == 0], bins=bins
    )

    positive_counts, _ = np.histogram(
        p[y == 1], bins=bins
    )

    pd.DataFrame({
        "bin_lower": bins[:-1],
        "bin_upper": bins[1:],
        "not_converted": negative_counts,
        "converted": positive_counts,
    }).to_csv(
        METRICS_DIR / "final_probability_distribution.csv",
        index=False,
    )

    # 8. Training cross-validation model comparison

    comparison = pd.read_csv(
        METRICS_DIR / "model_family_comparison.csv"
    )

    comparison = comparison.sort_values(
        "mean_average_precision"
    )

    plt.figure(figsize=(8, 5))

    plt.barh(
        comparison["family"],
        comparison["mean_average_precision"],
        xerr=comparison["std_average_precision"],
        capsize=4,
    )

    plt.xlim(0, 1)
    plt.xlabel("Mean CV Average Precision")
    plt.title("Model Selection - Training Cross-Validation")

    save_figure("model_family_cv_comparison.png")


def main():

    print("=" * 78)
    print("GROWTHPILOT X - FINAL HELD-OUT EVALUATION")
    print("=" * 78)

    metadata = json.loads(
        (MODEL_DIR / "model_metadata.json")
        .read_text(encoding="utf-8")
    )

    calibration = json.loads(
        (MODEL_DIR / "calibration_metadata.json")
        .read_text(encoding="utf-8")
    )

    bundle_path = (
        MODEL_DIR / calibration["bundle_filename"]
    )

    if sha256_file(bundle_path) != calibration["bundle_sha256"]:
        raise ValueError("Model bundle checksum mismatch")

    if calibration["source_model_sha256"] != metadata["model_sha256"]:
        raise ValueError("Model provenance mismatch")

    bundle = joblib.load(bundle_path)

    if bundle["model_version"] != metadata["model_version"]:
        raise ValueError("Model version mismatch")

    if bundle["calibration_method"] != calibration["selected_calibration_method"]:
        raise ValueError("Calibration method mismatch")

    X, y = load_dataset()

    partitions = create_stratified_split(X, y)

    manifest_hash = verify_manifest(
        partitions, len(y)
    )

    if manifest_hash != metadata["split_manifest_sha256"]:
        raise ValueError("Training split checksum mismatch")

    if manifest_hash != calibration["split_manifest_sha256"]:
        raise ValueError("Calibration split checksum mismatch")

    test_idx = partitions["test"]
    train_idx = partitions["train"]

    X_test = X.iloc[test_idx]
    y_test = y.iloc[test_idx].to_numpy()

    print("Training rows:", len(train_idx))
    print("Calibration rows:", len(partitions["calibration"]))
    print("Test rows:", len(y_test))
    print("Model:", metadata["selected_candidate"]["name"])
    print("Calibration:", bundle["calibration_method"])

    raw_probabilities = (
        bundle["pipeline"].predict_proba(X_test)[:, 1]
    )

    probabilities = apply_calibrator(
        bundle["calibration_method"],
        bundle["calibrator"],
        raw_probabilities,
    )

    metrics = evaluate_predictions(
        y_test, probabilities, THRESHOLD
    )

    metrics["ece"] = expected_calibration_error(
        y_test, probabilities
    )

    raw_metrics = evaluate_predictions(
        y_test, raw_probabilities, THRESHOLD
    )

    raw_metrics["ece"] = expected_calibration_error(
        y_test, raw_probabilities
    )

    # Dummy baseline fitted using training prevalence only

    training_prevalence = float(
        y.iloc[train_idx].mean()
    )

    baseline_p = np.full(
        len(y_test), training_prevalence
    )

    baseline = evaluate_predictions(
        y_test, baseline_p, THRESHOLD
    )

    baseline["ece"] = expected_calibration_error(
        y_test, baseline_p
    )

    print("\nComputing bootstrap confidence intervals...")

    confidence_intervals = bootstrap_confidence_intervals(
        y_test, probabilities
    )

    # Seen versus unseen normalized feature patterns

    groups = np.asarray(
        create_feature_groups(X)
    )

    seen_train = np.isin(
        groups[test_idx],
        np.unique(groups[train_idx]),
    )

    development_idx = np.concatenate([
        train_idx,
        partitions["calibration"],
    ])

    seen_development = np.isin(
        groups[test_idx],
        np.unique(groups[development_idx]),
    )

    robustness = {
        "seen_in_training": assess_subset(
            y_test, probabilities, seen_train
        ),
        "unseen_in_training": assess_subset(
            y_test, probabilities, ~seen_train
        ),
        "unseen_in_training_and_calibration": assess_subset(
            y_test, probabilities, ~seen_development
        ),
    }

    print("Benchmarking inference latency...")

    latency = benchmark_latency(bundle, X_test)

    print("Generating evaluation figures...")

    generate_figures(
        y_test, probabilities, metrics
    )

    # Record-level output must remain local.

    pd.DataFrame({
        "row_index": test_idx,
        "actual": y_test,
        "raw_probability": raw_probabilities,
        "probability": probabilities,
        "predicted": (
            probabilities >= THRESHOLD
        ).astype(int),
        "feature_pattern_seen_in_training": seen_train,
    }).to_csv(
        PROCESSED_DIR / "final_test_predictions.csv",
        index=False,
    )

    report = {
        "project": "GrowthPilot X",
        "model_version": bundle["model_version"],
        "selected_model": metadata["selected_candidate"],
        "calibration_method": bundle["calibration_method"],
        "validation_scope": (
            "Held-out row-level partition of the "
            "X Education source dataset"
        ),
        "training_rows": len(train_idx),
        "calibration_rows": len(partitions["calibration"]),
        "test_rows": len(y_test),
        "test_converted": int(y_test.sum()),
        "test_non_converted": int((y_test == 0).sum()),
        "test_prevalence": float(y_test.mean()),
        "classification_threshold": THRESHOLD,
        "metrics": metrics,
        "raw_probability_metrics": raw_metrics,
        "dummy_baseline": baseline,
        "confidence_intervals": confidence_intervals,
        "feature_pattern_robustness": robustness,
        "inference_latency": latency,
        "bootstrap_iterations": BOOTSTRAP_ITERATIONS,
        "bundle_sha256": calibration["bundle_sha256"],
        "split_manifest_sha256": manifest_hash,
        "final_test_evaluated": True,
        "limitations": [
            "No external or temporal validation.",
            "Source dataset feature timing is uncertain.",
            "Website time units are an assumption.",
            "Bootstrap intervals assume independent rows "
            "and exclude model-selection uncertainty.",
            "Feature-pattern subset analysis is not "
            "a fully group-disjoint retraining experiment.",
            "Conversion propensity is not causal uplift.",
            "Latency excludes network and database costs.",
        ],
    }

    save_json(
        METRICS_DIR / "final_test_metrics.json",
        report,
    )

    save_json(
        METRICS_DIR / "confidence_intervals.json",
        confidence_intervals,
    )

    save_json(
        METRICS_DIR / "feature_pattern_robustness.json",
        robustness,
    )

    save_json(
        METRICS_DIR / "inference_latency.json",
        latency,
    )

    print("\nFINAL HELD-OUT METRICS")

    for metric, value in metrics.items():
        if isinstance(value, (int, float)):
            print(f"{metric:<28}: {value:.6f}")
        else:
            print(f"{metric:<28}: {value}")

    print("\n95% BOOTSTRAP CONFIDENCE INTERVALS")

    print(json.dumps(
        confidence_intervals, indent=2
    ))

    print("\nFEATURE PATTERN ROBUSTNESS")

    print(json.dumps(
        robustness, indent=2
    ))

    print("\nINFERENCE LATENCY")

    print(json.dumps(
        latency, indent=2
    ))

    print("\nGENERATED FIGURES")

    for file in sorted(FIGURES_DIR.glob("*.png")):
        print(file.name)

    print("\nFinal test rows:", len(y_test))
    print("Model bundle integrity: VERIFIED")
    print("Split manifest integrity: VERIFIED")
    print("FINAL HELD-OUT EVALUATION COMPLETED")
    print("=" * 78)


if __name__ == "__main__":
    main()
