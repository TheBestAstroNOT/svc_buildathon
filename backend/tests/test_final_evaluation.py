import numpy as np

from backend.intelligence.final_evaluation import (
    bootstrap_confidence_intervals,
    assess_subset,
)


def test_bootstrap_perfect_discrimination():

    y = np.array([0, 0, 1, 1] * 10)

    p = y.astype(float)

    intervals = bootstrap_confidence_intervals(
        y, p, iterations=30
    )

    assert intervals["roc_auc"]["lower_95"] == 1.0
    assert intervals["roc_auc"]["upper_95"] == 1.0

    assert intervals["brier_score"]["lower_95"] == 0.0
    assert intervals["brier_score"]["upper_95"] == 0.0


def test_bootstrap_reproducibility():

    y = np.array([0, 1, 0, 1] * 10)

    p = np.array([0.2, 0.7, 0.6, 0.9] * 10)

    first = bootstrap_confidence_intervals(
        y, p, iterations=25
    )

    second = bootstrap_confidence_intervals(
        y, p, iterations=25
    )

    assert first == second


def test_empty_subset():

    y = np.array([0, 1])
    p = np.array([0.2, 0.8])

    result = assess_subset(
        y, p,
        np.array([False, False]),
    )

    assert result == {"rows": 0}


def test_single_class_subset():

    y = np.array([0, 0, 1, 1])

    p = np.array([0.1, 0.2, 0.8, 0.9])

    result = assess_subset(
        y, p,
        np.array([True, True, False, False]),
    )

    assert result["rows"] == 2
    assert result["conversion_rate"] == 0
    assert "roc_auc" not in result


def test_mixed_class_subset():

    y = np.array([0, 1, 0, 1])

    p = np.array([0.1, 0.9, 0.2, 0.8])

    result = assess_subset(
        y, p,
        np.array([True, True, False, False]),
    )

    assert result["rows"] == 2
    assert result["roc_auc"] == 1.0
    assert result["accuracy"] == 1.0
