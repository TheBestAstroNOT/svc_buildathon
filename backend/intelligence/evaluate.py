import numpy as np

from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
    average_precision_score,
    brier_score_loss,
    log_loss,
    confusion_matrix,
)


def precision_at_k(y_true, probabilities, fraction=0.10):

    y_true = np.asarray(y_true, dtype=int)
    probabilities = np.asarray(probabilities, dtype=float)

    if not 0 < fraction <= 1:
        raise ValueError("fraction must be in (0, 1]")

    if len(y_true) == 0:
        raise ValueError("Cannot evaluate empty data")

    k = max(1, int(np.ceil(len(y_true) * fraction)))

    # Expected precision at K under random tie-breaking.
    # Prevents arbitrary ordering of equal scores from
    # giving a misleading ranking advantage.

    threshold = np.sort(probabilities)[-k]

    above = probabilities > threshold
    tied = probabilities == threshold

    remaining = k - int(above.sum())

    expected_hits = float(y_true[above].sum())

    if remaining > 0 and tied.any():
        expected_hits += remaining * float(
            y_true[tied].mean()
        )

    return expected_hits / k


def evaluate_predictions(
    y_true,
    probabilities,
    threshold=0.50,
):

    y_true = np.asarray(y_true, dtype=int)
    probabilities = np.asarray(probabilities, dtype=float)

    if y_true.shape != probabilities.shape:
        raise ValueError("Prediction shape mismatch")

    if not np.isfinite(probabilities).all():
        raise ValueError("Non-finite probabilities detected")

    if (
        (probabilities < 0).any()
        or (probabilities > 1).any()
    ):
        raise ValueError("Probabilities outside [0, 1]")

    predictions = (
        probabilities >= threshold
    ).astype(int)

    tn, fp, fn, tp = confusion_matrix(
        y_true,
        predictions,
        labels=[0, 1],
    ).ravel()

    prevalence = float(y_true.mean())

    p10 = precision_at_k(
        y_true,
        probabilities,
        fraction=0.10,
    )

    p20 = precision_at_k(
        y_true,
        probabilities,
        fraction=0.20,
    )

    return {
        "accuracy": float(
            accuracy_score(y_true, predictions)
        ),
        "precision": float(
            precision_score(
                y_true, predictions,
                zero_division=0,
            )
        ),
        "recall": float(
            recall_score(
                y_true, predictions,
                zero_division=0,
            )
        ),
        "f1": float(
            f1_score(
                y_true, predictions,
                zero_division=0,
            )
        ),
        "roc_auc": float(
            roc_auc_score(y_true, probabilities)
        ),
        "average_precision": float(
            average_precision_score(
                y_true, probabilities
            )
        ),
        "brier_score": float(
            brier_score_loss(
                y_true, probabilities
            )
        ),
        "log_loss": float(
            log_loss(
                y_true,
                probabilities,
                labels=[0, 1],
            )
        ),
        "precision_at_10_pct": float(p10),
        "precision_at_20_pct": float(p20),
        "lift_at_10_pct": (
            float(p10 / prevalence)
            if prevalence > 0 else 0.0
        ),
        "lift_at_20_pct": (
            float(p20 / prevalence)
            if prevalence > 0 else 0.0
        ),
        "threshold": float(threshold),
        "confusion_matrix": {
            "tn": int(tn),
            "fp": int(fp),
            "fn": int(fn),
            "tp": int(tp),
        },
    }
