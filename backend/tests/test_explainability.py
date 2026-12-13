import json

import numpy as np
import pytest

from scipy.special import expit

from backend.intelligence.config import CORE_FEATURES

from backend.intelligence.predictor import (
    load_model,
    prepare_features,
    predict_lead,
)

from backend.intelligence.explainability import (
    get_transformed_feature_mapping,
    aggregate_shap_values,
    compute_shap,
    explain_prediction,
    explain_batch,
    compute_global_importance,
    contribution_direction,
)


def example_features():

    return {
        "lead_origin": "Landing Page Submission",
        "lead_source": "Google",
        "total_visits": 9.0,
        "total_time_spent_on_website": 1200.0,
        "page_views_per_visit": 4.5,
    }


def example_request(lead_id="shap-test-001"):

    return {
        "lead_id": lead_id,
        "features": example_features(),
    }


def test_transformed_feature_mapping():

    names, mapping = get_transformed_feature_mapping(
        load_model()
    )

    assert len(names) == 26
    assert len(mapping) == 26
    assert set(mapping) == set(CORE_FEATURES)


def test_aggregation_preserves_sum():

    values = np.array([
        [0.1, 0.2, -0.3, 0.4, 0.5, -0.2],
    ])

    mapping = [
        CORE_FEATURES[0],
        CORE_FEATURES[0],
        CORE_FEATURES[1],
        CORE_FEATURES[2],
        CORE_FEATURES[3],
        CORE_FEATURES[4],
    ]

    grouped = aggregate_shap_values(
        values,
        mapping,
    )

    assert grouped.shape == (1, 5)

    assert np.isclose(
        grouped[0, 0],
        0.3,
    )

    assert np.allclose(
        grouped.sum(axis=1),
        values.sum(axis=1),
    )


def test_invalid_aggregation_shape():

    with pytest.raises(ValueError):

        aggregate_shap_values(
            np.zeros((1, 3)),
            ["lead_origin"],
        )


def test_native_shap_additivity():

    X = prepare_features(
        example_features()
    )

    result = compute_shap(X)

    assert np.max(
        result["additivity_errors"]
    ) <= 1e-6


def test_probability_reconstruction():

    result = explain_prediction(
        example_request()
    )

    reconstructed = expit(
        result["base_value"]
        + sum(
            item["contribution"]
            for item in result["contributions"]
        )
    )

    assert np.isclose(
        reconstructed,
        result["raw_probability"],
        atol=1e-6,
        rtol=0,
    )


def test_prediction_explanation_consistency():

    request = example_request()

    prediction = predict_lead(request)

    explanation = explain_prediction(request)

    assert np.isclose(
        prediction["conversion_probability"],
        explanation["conversion_probability"],
        atol=1e-6,
        rtol=0,
    )


def test_original_feature_names():

    result = explain_prediction(
        example_request()
    )

    assert [
        item["feature"]
        for item in result["contributions"]
    ] == list(CORE_FEATURES)


def test_explanation_scale():

    result = explain_prediction(
        example_request()
    )

    assert result["output_scale"] == "log_odds"
    assert result["additivity_verified"] is True


@pytest.mark.parametrize(
    "value, expected",
    [
        (1.0, "positive"),
        (-1.0, "negative"),
        (0.0, "neutral"),
    ],
)
def test_contribution_direction(value, expected):

    assert contribution_direction(value) == expected


def test_json_serialization():

    result = explain_prediction(
        example_request()
    )

    serialized = json.dumps(
        result,
        allow_nan=False,
    )

    assert len(serialized) > 0


def test_ranked_contributions():

    result = explain_prediction(
        example_request()
    )

    magnitudes = [
        abs(item["contribution"])
        for item in result["ranked_contributions"]
    ]

    assert magnitudes == sorted(
        magnitudes,
        reverse=True,
    )


def test_batch_explanation_order():

    requests = [
        example_request("lead-001"),
        example_request("lead-002"),
    ]

    requests[1]["features"][
        "total_time_spent_on_website"
    ] = 25.0

    results = explain_batch(requests)

    assert [
        item["lead_id"]
        for item in results
    ] == ["lead-001", "lead-002"]


def test_empty_explanation_batch():

    assert explain_batch([]) == []


def test_unseen_category_explanation():

    request = example_request()

    request["features"]["lead_source"] = (
        "unknown_demo_channel"
    )

    result = explain_prediction(request)

    assert result["additivity_verified"] is True


def test_missing_numeric_explanation():

    request = example_request()

    request["features"]["total_visits"] = None

    result = explain_prediction(request)

    feature = next(
        item
        for item in result["contributions"]
        if item["feature"] == "total_visits"
    )

    assert feature["value"] is None

    assert result["additivity_verified"] is True


def test_all_missing_rejected():

    with pytest.raises(ValueError):

        explain_prediction({
            "lead_id": "missing-test",
            "features": {},
        })


def test_global_importance():

    X = prepare_features(
        example_features()
    )

    report = compute_global_importance(
        X,
        sample_scope="synthetic_unit_test",
    )

    assert report["sample_rows"] == 1

    assert len(report["importance"]) == 5

    assert len(
        report["transformed_importance"]
    ) == 26

    assert report["additivity_verified"] is True

    assert np.isclose(
        sum(
            item["importance_share_pct"]
            for item in report["importance"]
        ),
        100.0,
    )

    assert report["max_additivity_error"] <= 1e-6


def test_global_importance_ranking():

    X = prepare_features(
        example_features()
    )

    report = compute_global_importance(X)

    values = [
        item["mean_absolute_shap"]
        for item in report["importance"]
    ]

    assert values == sorted(
        values,
        reverse=True,
    )
