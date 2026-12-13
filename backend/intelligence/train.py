import hashlib
import json
import platform
import time
from importlib.metadata import version

import joblib
import numpy as np
import pandas as pd

from sklearn.model_selection import StratifiedKFold

from .config import (
    RANDOM_STATE,
    MODEL_VERSION,
    MODEL_DIR,
    METRICS_DIR,
    PROCESSED_DIR,
    CORE_FEATURES,
    EXPECTED_DATASET_SHA256,
)

from .preprocessing import load_dataset
from .data_split import (
    create_stratified_split,
    validate_split,
)
from .model_registry import (
    CANDIDATES,
    build_model,
)
from .evaluate import evaluate_predictions


N_FOLDS = 3


def write_json(path, content):

    path.write_text(
        json.dumps(
            content,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )


def sha256_file(path):

    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def verify_manifest(partitions, n_rows):

    path = PROCESSED_DIR / "split_manifest.csv"

    manifest = pd.read_csv(path)

    expected = np.empty(
        n_rows,
        dtype=object,
    )

    for name, indices in partitions.items():
        expected[indices] = name

    assert len(manifest) == n_rows

    assert np.array_equal(
        manifest["row_index"].to_numpy(),
        np.arange(n_rows),
    )

    assert np.array_equal(
        manifest["partition"].to_numpy(),
        expected,
    ), "Split manifest mismatch"

    summary_path = (
        METRICS_DIR / "split_summary.json"
    )

    summary = json.loads(
        summary_path.read_text(encoding="utf-8")
    )

    actual_hash = sha256_file(path)

    if actual_hash != summary["manifest_sha256"]:
        raise ValueError("Split manifest hash mismatch")

    return actual_hash


def run_cross_validation(
    candidate,
    X_train,
    y_train,
    folds,
):

    name = candidate["name"]

    print("\n" + "-" * 78)
    print("CANDIDATE:", name)
    print("FAMILY:", candidate["family"])
    print("PARAMETERS:", candidate["params"])
    print("-" * 78)

    fold_results = []

    oof_probabilities = np.full(
        len(y_train),
        np.nan,
        dtype=float,
    )

    total_start = time.perf_counter()

    for fold_number, (
        fit_idx,
        validation_idx,
    ) in enumerate(folds, start=1):

        X_fit = X_train.iloc[fit_idx]
        y_fit = y_train.iloc[fit_idx]

        X_validation = X_train.iloc[
            validation_idx
        ]

        y_validation = y_train.iloc[
            validation_idx
        ]

        model = build_model(candidate)

        fit_start = time.perf_counter()

        model.fit(
            X_fit,
            y_fit,
        )

        fit_seconds = (
            time.perf_counter() - fit_start
        )

        prediction_start = time.perf_counter()

        probabilities = model.predict_proba(
            X_validation
        )[:, 1]

        prediction_seconds = (
            time.perf_counter()
            - prediction_start
        )

        oof_probabilities[
            validation_idx
        ] = probabilities

        result = evaluate_predictions(
            y_validation,
            probabilities,
        )

        result.update({
            "candidate": name,
            "family": candidate["family"],
            "fold": fold_number,
            "fit_seconds": float(fit_seconds),
            "prediction_seconds": float(
                prediction_seconds
            ),
            "validation_rows": int(
                len(validation_idx)
            ),
        })

        fold_results.append(result)

        print(
            f"Fold {fold_number}/{N_FOLDS}"
            f" | AP={result['average_precision']:.4f}"
            f" | AUC={result['roc_auc']:.4f}"
            f" | F1={result['f1']:.4f}"
            f" | Brier={result['brier_score']:.4f}"
            f" | Fit={fit_seconds:.2f}s",
            flush=True,
        )

    assert np.isfinite(
        oof_probabilities
    ).all()

    metric_names = [
        "accuracy",
        "precision",
        "recall",
        "f1",
        "roc_auc",
        "average_precision",
        "brier_score",
        "log_loss",
        "precision_at_10_pct",
        "precision_at_20_pct",
        "lift_at_10_pct",
        "lift_at_20_pct",
        "fit_seconds",
        "prediction_seconds",
    ]

    summary = {
        "candidate": name,
        "family": candidate["family"],
        "parameters": json.dumps(
            candidate["params"],
            sort_keys=True,
        ),
    }

    for metric in metric_names:

        values = [
            row[metric]
            for row in fold_results
        ]

        summary[f"mean_{metric}"] = float(
            np.mean(values)
        )

        summary[f"std_{metric}"] = float(
            np.std(values, ddof=1)
        )

    summary["total_cv_seconds"] = float(
        time.perf_counter() - total_start
    )

    oof_metrics = evaluate_predictions(
        y_train,
        oof_probabilities,
    )

    summary["oof_average_precision"] = (
        oof_metrics["average_precision"]
    )

    summary["oof_roc_auc"] = (
        oof_metrics["roc_auc"]
    )

    summary["oof_brier_score"] = (
        oof_metrics["brier_score"]
    )

    print(
        f"CV mean AP: "
        f"{summary['mean_average_precision']:.4f}"
    )

    return (
        summary,
        fold_results,
        oof_probabilities,
    )


def main():

    start = time.perf_counter()

    print("=" * 78)
    print("GROWTHPILOT X - MODEL TRAINING")
    print("=" * 78)

    X, y = load_dataset()

    partitions = create_stratified_split(X, y)

    validate_split(
        partitions,
        len(y),
    )

    manifest_hash = verify_manifest(
        partitions,
        len(y),
    )

    train_idx = partitions["train"]

    X_train = X.iloc[
        train_idx
    ].reset_index(drop=True)

    y_train = y.iloc[
        train_idx
    ].reset_index(drop=True)

    print("\nDataset rows:", len(X))
    print("Training rows:", len(X_train))
    print("Original features:", len(CORE_FEATURES))
    print("Model candidates:", len(CANDIDATES))
    print("Cross-validation folds:", N_FOLDS)

    print(
        "Calibration rows reserved:",
        len(partitions["calibration"]),
    )

    print(
        "Test rows reserved:",
        len(partitions["test"]),
    )

    cv = StratifiedKFold(
        n_splits=N_FOLDS,
        shuffle=True,
        random_state=RANDOM_STATE,
    )

    folds = list(
        cv.split(X_train, y_train)
    )

    summaries = []
    all_fold_results = []
    candidate_oof = {}
    failures = []

    for candidate in CANDIDATES:

        try:

            summary, results, oof = (
                run_cross_validation(
                    candidate,
                    X_train,
                    y_train,
                    folds,
                )
            )

            summaries.append(summary)
            all_fold_results.extend(results)

            candidate_oof[
                candidate["name"]
            ] = oof

        except Exception as exc:

            failure = {
                "candidate": candidate["name"],
                "error_type": type(exc).__name__,
                "error": str(exc),
            }

            failures.append(failure)

            print(
                "CANDIDATE FAILED:",
                failure,
                flush=True,
            )

    write_json(
        METRICS_DIR / "training_failures.json",
        failures,
    )

    if not summaries:
        raise RuntimeError(
            "No candidate completed training"
        )

    comparison = pd.DataFrame(summaries)

    comparison = comparison.sort_values(
        by=[
            "mean_average_precision",
            "mean_roc_auc",
            "mean_brier_score",
            "candidate",
        ],
        ascending=[
            False,
            False,
            True,
            True,
        ],
    ).reset_index(drop=True)

    comparison.insert(
        0,
        "rank",
        np.arange(1, len(comparison) + 1),
    )

    comparison.to_csv(
        METRICS_DIR / "model_cv_comparison.csv",
        index=False,
    )

    pd.DataFrame(
        all_fold_results
    ).to_csv(
        METRICS_DIR / "model_cv_fold_results.csv",
        index=False,
    )

    family_comparison = (
        comparison
        .drop_duplicates("family")
        .reset_index(drop=True)
    )

    family_comparison.to_csv(
        METRICS_DIR / "model_family_comparison.csv",
        index=False,
    )

    trained_models = comparison[
        comparison["family"] != "Dummy"
    ]

    if trained_models.empty:
        raise RuntimeError(
            "All learned classifiers failed"
        )

    if "Dummy" not in set(comparison["family"]):
        raise RuntimeError(
            "Required dummy baseline failed"
        )

    best_row = trained_models.iloc[0]

    dummy_ap = float(
        comparison.loc[
            comparison["family"] == "Dummy",
            "mean_average_precision",
        ].iloc[0]
    )

    if best_row["mean_average_precision"] <= dummy_ap:
        raise RuntimeError(
            "Best learned model did not beat "
            "the dummy ranking baseline"
        )

    selected_candidate = next(
        candidate
        for candidate in CANDIDATES
        if candidate["name"]
        == best_row["candidate"]
    )

    print("\n" + "=" * 78)
    print("CROSS-VALIDATION LEADERBOARD")
    print("=" * 78)

    display_columns = [
        "rank",
        "candidate",
        "mean_average_precision",
        "std_average_precision",
        "mean_roc_auc",
        "mean_f1",
        "mean_brier_score",
        "mean_lift_at_10_pct",
    ]

    print(
        comparison[
            display_columns
        ].round(5).to_string(index=False)
    )

    print("\nSELECTED MODEL:")
    print(json.dumps(
        selected_candidate,
        indent=2,
    ))

    selected_model = build_model(
        selected_candidate
    )

    refit_start = time.perf_counter()

    selected_model.fit(
        X_train,
        y_train,
    )

    refit_seconds = (
        time.perf_counter() - refit_start
    )

    model_path = (
        MODEL_DIR / "lead_model_uncalibrated.joblib"
    )

    joblib.dump(
        selected_model,
        model_path,
        compress=3,
    )

    # Verify artifact reload consistency.

    reloaded = joblib.load(model_path)

    probe = X_train.iloc[:25]

    original_probabilities = (
        selected_model.predict_proba(probe)
        [:, 1]
    )

    reloaded_probabilities = (
        reloaded.predict_proba(probe)
        [:, 1]
    )

    assert np.allclose(
        original_probabilities,
        reloaded_probabilities,
        rtol=1e-10,
        atol=1e-12,
    )

    oof = candidate_oof[
        selected_candidate["name"]
    ]

    # Keep record-level output local.
    # Do not commit this file to GitHub.

    pd.DataFrame({
        "row_index": train_idx,
        "actual": y_train.to_numpy(),
        "probability": oof,
    }).to_csv(
        PROCESSED_DIR / "selected_model_oof.csv",
        index=False,
    )

    feature_names = (
        selected_model
        .named_steps["preprocessor"]
        .get_feature_names_out()
        .tolist()
    )

    metadata = {
        "project": "GrowthPilot X",
        "model_version": MODEL_VERSION,
        "model_status": "trained_uncalibrated",
        "selected_candidate": selected_candidate,
        "selection_metric": (
            "mean_cv_average_precision"
        ),
        "training_rows": int(len(X_train)),
        "cv_folds": N_FOLDS,
        "random_state": RANDOM_STATE,
        "dataset_sha256": (
            EXPECTED_DATASET_SHA256
        ),
        "split_manifest_sha256": manifest_hash,
        "input_features": CORE_FEATURES,
        "transformed_features": feature_names,
        "transformed_feature_count": len(
            feature_names
        ),
        "cv_results": {
            key: float(best_row[key])
            for key in best_row.index
            if key.startswith("mean_")
            or key.startswith("std_")
            or key.startswith("oof_")
        },
        "model_filename": model_path.name,
        "model_sha256": sha256_file(model_path),
        "model_size_bytes": model_path.stat().st_size,
        "refit_seconds": float(refit_seconds),
        "calibration_completed": False,
        "final_test_evaluated": False,
        "candidate_failures": failures,
        "python_version": platform.python_version(),
        "dependencies": {
            package: version(package)
            for package in [
                "numpy",
                "pandas",
                "scikit-learn",
                "lightgbm",
                "catboost",
                "xgboost",
                "joblib",
            ]
        },
        "limitations": [
            "Validated on source dataset only.",
            "Temporal feature availability is uncertain.",
            "Conversion propensity is not causal uplift.",
            "Model not yet probability calibrated.",
        ],
    }

    write_json(
        MODEL_DIR / "model_metadata.json",
        metadata,
    )

    print("\n" + "=" * 78)
    print("TRAINING SUMMARY")
    print("=" * 78)

    print(
        "Completed candidates:",
        len(summaries),
        "/",
        len(CANDIDATES),
    )

    print("Failed candidates:", len(failures))

    print(
        "Selected candidate:",
        selected_candidate["name"],
    )

    print(
        "Mean CV Average Precision:",
        round(
            float(
                best_row["mean_average_precision"]
            ),
            5,
        ),
    )

    print(
        "Mean CV ROC-AUC:",
        round(
            float(best_row["mean_roc_auc"]),
            5,
        ),
    )

    print(
        "Model size:",
        model_path.stat().st_size,
        "bytes",
    )

    print(
        "Refit time:",
        round(refit_seconds, 3),
        "seconds",
    )

    print(
        "Total training execution time:",
        round(time.perf_counter() - start, 3),
        "seconds",
    )

    print("Model reload verification: PASSED")
    print("Calibration partition: RESERVED")
    print("Final test partition: RESERVED")
    print("TRAINING COMPLETED SUCCESSFULLY")
    print("=" * 78)


if __name__ == "__main__":
    main()
