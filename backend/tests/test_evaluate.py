import numpy as np
import pytest

from backend.intelligence.evaluate import (
    evaluate_predictions,
    precision_at_k,
)


def test_perfect_predictions():

    y = [0, 0, 1, 1]
    p = [0.0, 0.0, 1.0, 1.0]

    metrics = evaluate_predictions(y, p)

    assert metrics["accuracy"] == 1.0
    assert metrics["roc_auc"] == 1.0
    assert metrics["average_precision"] == 1.0
    assert metrics["brier_score"] == 0.0
    assert metrics["f1"] == 1.0


def test_dummy_ranking_lift():

    y = [0, 0, 1, 1]
    p = [0.5, 0.5, 0.5, 0.5]

    metrics = evaluate_predictions(y, p)

    assert metrics["roc_auc"] == 0.5
    assert metrics["average_precision"] == 0.5
    assert metrics["lift_at_10_pct"] == 1.0


def test_precision_at_k():

    y = [0, 1, 0, 1]
    p = [0.2, 0.9, 0.1, 0.8]

    assert precision_at_k(y, p, 0.5) == 1.0


def test_tie_aware_precision():

    y = [1, 0, 1, 0]
    p = [0.9, 0.5, 0.5, 0.5]

    expected = (1 + 1 / 3) / 2

    assert np.isclose(
        precision_at_k(y, p, 0.5),
        expected,
    )


@pytest.mark.parametrize(
    "invalid_probability",
    [-0.1, 1.1, np.nan, np.inf],
)
def test_invalid_probabilities(invalid_probability):

    with pytest.raises(ValueError):

        evaluate_predictions(
            [0, 1],
            [0.2, invalid_probability],
        )


def test_shape_mismatch():

    with pytest.raises(ValueError):

        evaluate_predictions(
            [0, 1, 0],
            [0.2, 0.8],
        )
