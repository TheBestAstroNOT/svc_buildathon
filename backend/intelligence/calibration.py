import hashlib
import json

import joblib
import numpy as np
import pandas as pd

from sklearn.linear_model import LogisticRegression
from sklearn.isotonic import IsotonicRegression
from sklearn.model_selection import StratifiedKFold
from sklearn.metrics import brier_score_loss, log_loss

from .config import MODEL_DIR, METRICS_DIR, RANDOM_STATE
from .preprocessing import load_dataset
from .data_split import create_stratified_split
from .train import verify_manifest
from .evaluate import evaluate_predictions


EPSILON = 1e-6
METHODS = ["identity", "sigmoid", "isotonic"]


def validate_probabilities(probabilities):
    p = np.asarray(probabilities, dtype=float)

    if p.ndim != 1 or len(p) == 0:
        raise ValueError("Expected nonempty 1D probabilities")

    if not np.isfinite(p).all():
        raise ValueError("Non-finite probabilities")

    if ((p < 0) | (p > 1)).any():
        raise ValueError("Probabilities outside [0, 1]")

    return p


def probability_logit(probabilities):
    p = validate_probabilities(probabilities)
    p = np.clip(p, EPSILON, 1.0 - EPSILON)

    return np.log(p / (1.0 - p)).reshape(-1, 1)


def fit_calibrator(method, probabilities, labels):
    p = validate_probabilities(probabilities)
    y = np.asarray(labels, dtype=int)

    if p.shape != y.shape:
        raise ValueError("Shape mismatch")

    if set(np.unique(y)) != {0, 1}:
        raise ValueError("Both binary classes are required")

    if method == "identity":
        return None

    if method == "sigmoid":
        calibrator = LogisticRegression(
            solver="lbfgs",
            max_iter=2000,
            random_state=RANDOM_STATE,
        )

        calibrator.fit(probability_logit(p), y)

        if calibrator.coef_[0, 0] < 0:
            raise ValueError("Calibration reverses ranking")

        return calibrator

    if method == "isotonic":
        calibrator = IsotonicRegression(
            y_min=0.0,
            y_max=1.0,
            increasing=True,
            out_of_bounds="clip",
        )

        calibrator.fit(p, y)

        return calibrator

    raise ValueError(f"Unknown calibration method: {method}")


def apply_calibrator(method, calibrator, probabilities):
    p = validate_probabilities(probabilities)

    if method == "identity":
        output = p.copy()

    elif method == "sigmoid":
        output = calibrator.predict_proba(
            probability_logit(p)
        )[:, 1]

    elif method == "isotonic":
        output = calibrator.predict(p)

    else:
        raise ValueError(f"Unknown calibration method: {method}")

    return validate_probabilities(output)


def expected_calibration_error(
    labels, probabilities, n_bins=10
):
    y = np.asarray(labels, dtype=int)
    p = validate_probabilities(probabilities)

    if y.shape != p.shape:
        raise ValueError("Invalid calibration inputs")

    if not np.isin(y, [0, 1]).all():
        raise ValueError("Expected binary labels")

    if n_bins < 1:
        raise ValueError("n_bins must be positive")

    edges = np.linspace(0.0, 1.0, n_bins + 1)

    bins = np.digitize(
        p, edges[1:-1], right=False
    )

    error = 0.0

    for i in range(n_bins):
        mask = bins == i

        if not mask.any():
            continue

        weight = mask.sum() / len(y)
        confidence = p[mask].mean()
        observed_rate = y[mask].mean()

        error += weight * abs(
            confidence - observed_rate
        )

    return float(error)


def calibration_statistics(labels, probabilities):
    return {
        "brier_score": float(
            brier_score_loss(labels, probabilities)
        ),
        "log_loss": float(
            log_loss(
                labels,
                probabilities,
                labels=[0, 1],
            )
        ),
        "ece": expected_calibration_error(
            labels, probabilities
        ),
    }


def compare_calibration_methods(raw_p, y):
    raw_p = validate_probabilities(raw_p)
    y = np.asarray(y, dtype=int)

    cv = StratifiedKFold(
        n_splits=5,
        shuffle=True,
        random_state=RANDOM_STATE,
    )

    folds = list(
        cv.split(raw_p.reshape(-1, 1), y)
    )

    summaries = []
    fold_results = []

    for method in METHODS:
        print(f"\nMETHOD: {method}")

        oof = np.full(len(y), np.nan, dtype=float)

        for fold, (fit_idx, val_idx) in enumerate(
            folds, start=1
        ):
            calibrator = fit_calibrator(
                method,
                raw_p[fit_idx],
                y[fit_idx],
            )

            calibrated = apply_calibrator(
                method,
                calibrator,
                raw_p[val_idx],
            )

            oof[val_idx] = calibrated

            metrics = calibration_statistics(
                y[val_idx], calibrated
            )

            metrics.update({
                "method": method,
                "fold": fold,
            })

            fold_results.append(metrics)

            print(
                f"Fold {fold}/5"
                f" | Brier={metrics['brier_score']:.5f}"
                f" | LogLoss={metrics['log_loss']:.5f}"
                f" | ECE={metrics['ece']:.5f}"
            )

        assert np.isfinite(oof).all()

        stats = calibration_statistics(y, oof)
        ranking = evaluate_predictions(y, oof)

        stats.update({
            "method": method,
            "roc_auc": ranking["roc_auc"],
            "average_precision": ranking["average_precision"],
        })

        summaries.append(stats)

    comparison = pd.DataFrame(summaries)

    comparison = comparison.sort_values(
        ["brier_score", "log_loss", "method"],
        ascending=[True, True, True],
    ).reset_index(drop=True)

    return comparison, pd.DataFrame(fold_results)


def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    print("=" * 75)
    print("GROWTHPILOT X - PROBABILITY CALIBRATION")
    print("=" * 75)

    metadata_path = MODEL_DIR / "model_metadata.json"

    metadata = json.loads(
        metadata_path.read_text(encoding="utf-8")
    )

    model_path = MODEL_DIR / metadata["model_filename"]

    if sha256_file(model_path) != metadata["model_sha256"]:
        raise ValueError("Trained model checksum mismatch")

    model = joblib.load(model_path)

    X, y = load_dataset()
    partitions = create_stratified_split(X, y)

    manifest_hash = verify_manifest(
        partitions, len(y)
    )

    if manifest_hash != metadata["split_manifest_sha256"]:
        raise ValueError("Training split checksum mismatch")

    cal_idx = partitions["calibration"]

    X_cal = X.iloc[cal_idx]
    y_cal = y.iloc[cal_idx].to_numpy()

    raw_p = model.predict_proba(X_cal)[:, 1]

    print("\nCalibration records:", len(y_cal))
    print("Converted:", int(y_cal.sum()))
    print("Non-converted:", int((y_cal == 0).sum()))
    print("Selected model:", metadata["selected_candidate"]["name"])

    comparison, folds = compare_calibration_methods(
        raw_p, y_cal
    )

    comparison.to_csv(
        METRICS_DIR / "calibration_comparison.csv",
        index=False,
    )

    folds.to_csv(
        METRICS_DIR / "calibration_fold_results.csv",
        index=False,
    )

    selected = str(comparison.iloc[0]["method"])

    print("\nCALIBRATION COMPARISON")
    print(comparison.round(6).to_string(index=False))
    print("\nSELECTED METHOD:", selected)

    calibrator = fit_calibrator(
        selected, raw_p, y_cal
    )

    bundle = {
        "pipeline": model,
        "calibration_method": selected,
        "calibrator": calibrator,
        "model_version": metadata["model_version"],
        "input_features": metadata["input_features"],
    }

    bundle_path = MODEL_DIR / "lead_model_calibrated.joblib"

    joblib.dump(bundle, bundle_path, compress=3)

    reloaded = joblib.load(bundle_path)

    probe = X_cal.iloc[:25]

    expected = apply_calibrator(
        selected,
        calibrator,
        model.predict_proba(probe)[:, 1],
    )

    actual = apply_calibrator(
        reloaded["calibration_method"],
        reloaded["calibrator"],
        reloaded["pipeline"].predict_proba(probe)[:, 1],
    )

    assert np.allclose(
        expected, actual,
        rtol=1e-10,
        atol=1e-12,
    )

    baseline = comparison.loc[
        comparison["method"] == "identity"
    ].iloc[0]

    winner = comparison.iloc[0]

    report = {
        "model_version": metadata["model_version"],
        "selected_candidate": metadata["selected_candidate"],
        "selected_calibration_method": selected,
        "selection_metric": "out_of_fold_brier_score",
        "calibration_rows": int(len(y_cal)),
        "calibration_cv_folds": 5,
        "uncalibrated_brier_score": float(
            baseline["brier_score"]
        ),
        "selected_brier_score": float(
            winner["brier_score"]
        ),
        "brier_reduction_pct": float(
            100 * (
                baseline["brier_score"]
                - winner["brier_score"]
            ) / max(baseline["brier_score"], EPSILON)
        ),
        "uncalibrated_log_loss": float(
            baseline["log_loss"]
        ),
        "selected_log_loss": float(
            winner["log_loss"]
        ),
        "uncalibrated_ece": float(baseline["ece"]),
        "selected_ece": float(winner["ece"]),
        "comparison": comparison.to_dict(orient="records"),
        "bundle_filename": bundle_path.name,
        "bundle_sha256": sha256_file(bundle_path),
        "bundle_size_bytes": bundle_path.stat().st_size,
        "source_model_sha256": metadata["model_sha256"],
        "split_manifest_sha256": manifest_hash,
        "calibration_completed": True,
        "final_test_evaluated": False,
        "validation_scope": "Source dataset calibration partition only",
    }

    report_path = MODEL_DIR / "calibration_metadata.json"

    report_path.write_text(
        json.dumps(report, indent=2, allow_nan=False),
        encoding="utf-8",
    )

    print("\n" + "=" * 75)
    print("CALIBRATION SUMMARY")
    print("=" * 75)

    print(json.dumps(report, indent=2))

    print("\nBundle reload verification: PASSED")
    print("Final test partition: RESERVED")
    print("CALIBRATION COMPLETED SUCCESSFULLY")


if __name__ == "__main__":
    main()
