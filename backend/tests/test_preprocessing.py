import numpy as np
import pandas as pd
import pytest

from pydantic import ValidationError

from backend.intelligence.preprocessing import (
    normalize_features,
    build_preprocessor,
    create_feature_groups,
)

from backend.intelligence.schemas import LeadFeatures


def example_frame():

    return pd.DataFrame({
        "lead_origin": [
            "Landing Page Submission",
            "API",
            "API",
        ],
        "lead_source": [
            "Google",
            "Organic Search",
            None,
        ],
        "total_visits": [
            3.0,
            0.0,
            np.nan,
        ],
        "total_time_spent_on_website": [
            500.0,
            0.0,
            100.0,
        ],
        "page_views_per_visit": [
            2.0,
            0.0,
            1.0,
        ],
    })


def test_missing_and_zero_are_distinct():

    X = normalize_features(example_frame())

    assert X.loc[1, "total_visits"] == 0

    assert pd.isna(
        X.loc[2, "total_visits"]
    )


def test_categorical_normalization():

    X = normalize_features(example_frame())

    assert X.loc[0, "lead_source"] == "google"

    assert X.loc[2, "lead_source"] == "__MISSING__"


@pytest.mark.parametrize(
    "invalid_value",
    [-1.0, np.inf, -np.inf],
)
def test_invalid_numeric_values(invalid_value):

    X = example_frame()

    X.loc[0, "total_visits"] = invalid_value

    with pytest.raises(ValueError):
        normalize_features(X, strict=True)


def test_missing_required_column():

    X = example_frame().drop(
        columns=["lead_source"]
    )

    with pytest.raises(ValueError):
        normalize_features(X)


def test_preprocessing_finite():

    X = normalize_features(example_frame())

    preprocessor = build_preprocessor()

    transformed = preprocessor.fit_transform(X)

    assert np.isfinite(transformed).all()


def test_unseen_category():

    X = normalize_features(example_frame())

    preprocessor = build_preprocessor()

    preprocessor.fit(X)

    probe = X.iloc[[0]].copy()

    probe["lead_source"] = "new_source"

    transformed = preprocessor.transform(probe)

    assert np.isfinite(transformed).all()


def test_identical_feature_groups():

    X = example_frame()

    repeated = pd.concat(
        [X, X.iloc[[0]]],
        ignore_index=True,
    )

    groups = create_feature_groups(repeated)

    assert groups[0] == groups[-1]


def test_schema_negative_value():

    with pytest.raises(ValidationError):

        LeadFeatures(
            total_visits=-5.0
        )


def test_schema_infinite_value():

    with pytest.raises(ValidationError):

        LeadFeatures(
            total_visits=float("inf")
        )


def test_schema_valid_zero():

    lead = LeadFeatures(
        total_visits=0.0
    )

    assert lead.total_visits == 0


def test_schema_null_value():

    lead = LeadFeatures(
        total_visits=None
    )

    assert lead.total_visits is None


def test_normalization_idempotent():

    first = normalize_features(example_frame())
    second = normalize_features(first)

    pd.testing.assert_frame_equal(first, second)
