import numpy as np
import pytest

from backend.intelligence.calibration import (
    probability_logit,
    fit_calibrator,
    apply_calibrator,
    expected_calibration_error,
)


def test_identity_calibration():
    p = np.array([0.1, 0.4, 0.8])

    output = apply_calibrator(
        "identity", None, p
    )

    assert np.allclose(p, output)


def test_logit_boundaries():
    p = np.array([0.0, 0.5, 1.0])

    transformed = probability_logit(p)

    assert np.isfinite(transformed).all()
    assert np.isclose(transformed[1, 0], 0.0)


@pytest.mark.parametrize(
    "method", ["sigmoid", "isotonic"]
)
def test_calibration_valid_range(method):
    p = np.array([
        0.05, 0.10, 0.20, 0.30,
        0.60, 0.70, 0.80, 0.95,
    ])

    y = np.array([
        0, 0, 0, 1,
        0, 1, 1, 1,
    ])

    calibrator = fit_calibrator(method, p, y)

    output = apply_calibrator(
        method,
        calibrator,
        np.linspace(0, 1, 101),
    )

    assert np.isfinite(output).all()
    assert (output >= 0).all()
    assert (output <= 1).all()


@pytest.mark.parametrize(
    "method", ["sigmoid", "isotonic"]
)
def test_monotonic_calibration(method):
    p = np.array([
        0.1, 0.2, 0.3,
        0.7, 0.8, 0.9,
    ])

    y = np.array([0, 0, 0, 1, 1, 1])

    calibrator = fit_calibrator(method, p, y)

    output = apply_calibrator(
        method,
        calibrator,
        np.linspace(0, 1, 101),
    )

    assert (np.diff(output) >= -1e-12).all()


def test_perfect_calibration_error():
    y = [0, 0, 1, 1]
    p = [0, 0, 1, 1]

    assert expected_calibration_error(y, p) == 0.0


def test_known_calibration_error():
    y = [0, 0, 1, 1]
    p = [0.8, 0.8, 0.8, 0.8]

    assert np.isclose(
        expected_calibration_error(y, p),
        0.3,
    )


def test_calibration_endpoints():
    y = [0, 1]
    p = [1, 0]

    assert expected_calibration_error(y, p) == 1.0


@pytest.mark.parametrize(
    "invalid_probability",
    [-0.1, 1.1, np.nan, np.inf],
)
def test_invalid_calibration_input(invalid_probability):
    with pytest.raises(ValueError):
        apply_calibrator(
            "identity",
            None,
            [0.5, invalid_probability],
        )
