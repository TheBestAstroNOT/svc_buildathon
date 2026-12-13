import numpy as np
import pytest

from backend.intelligence.predictor import (
    load_model,
    prepare_features,
    get_preprocessor,
    get_known_categories,
    priority_from_score,
    predict_lead,
    predict_batch,
    get_model_metrics,
)


def example_features():

    return {
        "lead_origin": "Landing Page Submission",
        "lead_source": "Google",
        "total_visits": 5.0,
        "total_time_spent_on_website": 600.0,
        "page_views_per_visit": 3.5,
    }


def example_request(
    lead_id="synthetic-test-001",
):

    return {
        "lead_id": lead_id,
        "features": example_features(),
    }


def test_model_loading():

    bundle = load_model()

    assert bundle["model_version"] == (
        "growthpilot-lead-v1"
    )

    assert bundle["calibration_method"] == (
        "identity"
    )


def test_cached_model():

    assert load_model() is load_model()


def test_prepare_features():

    X = prepare_features(
        example_features()
    )

    assert X.shape == (1, 5)

    assert X.iloc[0]["lead_source"] == (
        "google"
    )


def test_preprocessor_discovery():

    bundle = load_model()

    preprocessor = get_preprocessor(
        bundle
    )

    assert hasattr(
        preprocessor,
        "transformers_",
    )


def test_known_categories():

    categories = get_known_categories(
        load_model()
    )

    assert "lead_origin" in categories
    assert "lead_source" in categories
    assert "google" in categories["lead_source"]


@pytest.mark.parametrize(
    "score, expected",
    [
        (0.0, "low"),
        (39.99, "low"),
        (40.0, "medium"),
        (69.99, "medium"),
        (70.0, "high"),
        (100.0, "high"),
    ],
)
def test_priority_boundaries(
    score,
    expected,
):

    assert priority_from_score(
        score
    ) == expected


@pytest.mark.parametrize(
    "score",
    [-1.0, 101.0, np.nan, np.inf],
)
def test_invalid_priority_scores(score):

    with pytest.raises(ValueError):

        priority_from_score(score)


def test_single_prediction():

    result = predict_lead(
        example_request()
    )

    assert result["lead_id"] == (
        "synthetic-test-001"
    )

    assert result["prediction_mode"] == (
        "predictive_ml"
    )

    probability = result[
        "conversion_probability"
    ]

    assert 0 <= probability <= 1

    assert np.isclose(
        result["priority_score"],
        probability * 100.0,
    )


def test_alternative_single_interface():

    result = predict_lead(
        example_features(),
        lead_id="alternative-001",
    )

    assert result["lead_id"] == (
        "alternative-001"
    )


def test_batch_prediction_order():

    leads = [
        example_request("synthetic-001"),
        example_request("synthetic-002"),
        example_request("synthetic-003"),
    ]

    results = predict_batch(leads)

    assert len(results) == 3

    assert [
        item["lead_id"]
        for item in results
    ] == [
        item["lead_id"]
        for item in leads
    ]


def test_batch_single_consistency():

    first = example_request("first")

    second = example_request("second")

    second["features"][
        "total_time_spent_on_website"
    ] = 25.0

    requests = [first, second]

    batch = predict_batch(requests)

    singles = [
        predict_lead(request)
        for request in requests
    ]

    for one, many in zip(singles, batch):

        assert np.isclose(
            one["conversion_probability"],
            many["conversion_probability"],
        )


def test_empty_batch():

    assert predict_batch([]) == []


def test_duplicate_lead_ids():

    with pytest.raises(ValueError):

        predict_batch([
            example_request(),
            example_request(),
        ])


def test_empty_lead_id():

    request = example_request(" ")

    with pytest.raises(ValueError):

        predict_lead(request)


def test_unseen_category():

    request = example_request()

    request["features"]["lead_source"] = (
        "synthetic_unknown_channel"
    )

    result = predict_lead(request)

    assert (
        0
        <= result["conversion_probability"]
        <= 1
    )

    assert any(
        "Unseen categorical input" in warning
        for warning in result["warnings"]
    )


def test_partial_missing_features():

    request = example_request()

    request["features"]["total_visits"] = None

    result = predict_lead(request)

    assert (
        0
        <= result["conversion_probability"]
        <= 1
    )

    assert any(
        "Missing inputs" in warning
        for warning in result["warnings"]
    )


def test_all_missing_rejected():

    request = {
        "lead_id": "cold-start-test",
        "features": {},
    }

    with pytest.raises(ValueError):

        predict_lead(request)


def test_placeholder_only_rejected():

    request = {
        "lead_id": "placeholder-test",
        "features": {
            "lead_origin": "Select",
            "lead_source": "Select",
        },
    }

    with pytest.raises(ValueError):

        predict_lead(request)


def test_valid_zero_features():

    request = {
        "lead_id": "zero-features-test",
        "features": {
            "total_visits": 0.0,
            "total_time_spent_on_website": 0.0,
            "page_views_per_visit": 0.0,
        },
    }

    result = predict_lead(request)

    assert (
        0
        <= result["conversion_probability"]
        <= 1
    )


def test_invalid_numeric_rejected():

    request = example_request()

    request["features"]["total_visits"] = -5.0

    with pytest.raises(ValueError):

        predict_lead(request)


def test_metrics_loading():

    report = get_model_metrics()

    assert report["final_test_evaluated"] is True

    assert report["test_rows"] == 1386

    assert report["model_version"] == (
        "growthpilot-lead-v1"
    )

    assert np.isclose(
        report["metrics"]["roc_auc"],
        0.8255514673559459,
    )
