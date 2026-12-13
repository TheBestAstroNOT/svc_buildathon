import json

import numpy as np
import pytest

from backend.intelligence.heuristic_scoring import (
    score_heuristic,
    recency_points,
)

from backend.intelligence.hybrid_scoring import (
    determine_prediction_mode,
    score_lead,
    score_leads,
)

from backend.intelligence.segmentation import (
    assign_customer_segment,
    summarize_segments,
)

from scripts.generate_skillforge_demo import (
    generate_leads,
)


def complete_lead(lead_id="hybrid-test-001"):

    return {
        "lead_id": lead_id,
        "ml_context_compatible": True,
        "ml_features": {
            "lead_origin": "Landing Page Submission",
            "lead_source": "Google",
            "total_visits": 9.0,
            "total_time_spent_on_website": 1200.0,
            "page_views_per_visit": 4.5,
        },
        "heuristic_features": {
            "purchase_intent": "high",
            "engagement_level": "high",
            "product_suitability": "strong",
            "days_since_last_interaction": 1,
            "response_behavior": "positive",
        },
        "email_consent": True,
        "phone_consent": True,
    }


def test_maximum_heuristic_score():

    result = score_heuristic(
        complete_lead()["heuristic_features"]
    )

    assert result["priority_score"] == 100
    assert result["priority"] == "high"
    assert result["evidence_coverage"] == 1
    assert result["conversion_probability"] is None


def test_known_zero_heuristic_score():

    result = score_heuristic({
        "purchase_intent": "none",
        "engagement_level": "none",
        "product_suitability": "none",
        "days_since_last_interaction": 60,
        "response_behavior": "negative",
    })

    assert result["priority_score"] == 0
    assert result["priority"] == "low"
    assert result["evidence_coverage"] == 1
    assert result["conversion_probability"] is None


def test_all_unknown_evidence():

    result = score_heuristic({})

    assert result["priority_score"] == 0
    assert result["priority"] == "unassessed"
    assert result["evidence_coverage"] == 0
    assert result["evidence_sufficient"] is False


def test_partial_evidence():

    result = score_heuristic({
        "purchase_intent": "high",
        "engagement_level": "medium",
    })

    assert result["priority_score"] == 45
    assert result["priority"] == "medium"
    assert result["evidence_coverage"] == 0.55


def test_factor_points_reconstruct_score():

    result = score_heuristic(
        complete_lead()["heuristic_features"]
    )

    assert sum(
        item["points"]
        for item in result["scoring_factors"]
    ) == result["priority_score"]


@pytest.mark.parametrize(
    "days, expected",
    [
        (None, 0),
        (0, 15),
        (2, 15),
        (3, 12),
        (7, 12),
        (8, 8),
        (14, 8),
        (15, 4),
        (29, 4),
        (30, 0),
        (100, 0),
    ],
)
def test_recency_boundaries(days, expected):

    assert recency_points(days) == expected


def test_negative_recency_rejected():

    with pytest.raises(ValueError):

        score_heuristic({
            "days_since_last_interaction": -1
        })


def test_invalid_intent_rejected():

    with pytest.raises(ValueError):

        score_heuristic({
            "purchase_intent": "extreme"
        })


def test_predictive_routing():

    route = determine_prediction_mode(
        complete_lead()
    )

    assert route["mode"] == "predictive_ml"


def test_incompatible_context_routing():

    lead = complete_lead()

    lead["ml_context_compatible"] = False

    route = determine_prediction_mode(lead)

    assert route["mode"] == "heuristic"


def test_missing_duration_routing():

    lead = complete_lead()

    lead["ml_features"][
        "total_time_spent_on_website"
    ] = None

    result = score_lead(lead)

    assert result["prediction_mode"] == "heuristic"
    assert result["conversion_probability"] is None


def test_unknown_category_routing():

    lead = complete_lead()

    lead["ml_features"][
        "lead_source"
    ] = "unknown_platform"

    assert determine_prediction_mode(
        lead
    )["mode"] == "heuristic"


def test_zero_duration_is_valid():

    lead = complete_lead()

    lead["ml_features"][
        "total_time_spent_on_website"
    ] = 0.0

    assert determine_prediction_mode(
        lead
    )["mode"] == "predictive_ml"


def test_actual_predictive_probability():

    result = score_lead(
        complete_lead()
    )

    assert result["prediction_mode"] == "predictive_ml"

    assert np.isclose(
        result["conversion_probability"],
        0.7442617812590128,
        atol=1e-8,
        rtol=0,
    )


def test_predictive_shap():

    result = score_lead(
        complete_lead(),
        include_shap=True,
    )

    assert result["shap_explanation"][
        "additivity_verified"
    ] is True

    assert np.isclose(
        result["conversion_probability"],
        result["shap_explanation"]["conversion_probability"],
    )


def test_heuristic_has_no_shap():

    lead = complete_lead()

    lead["ml_context_compatible"] = False

    result = score_lead(
        lead,
        include_shap=True,
    )

    assert result["conversion_probability"] is None
    assert result["shap_explanation"] is None


def test_mixed_batch_order():

    first = complete_lead("first")

    second = complete_lead("second")
    second["ml_context_compatible"] = False

    results = score_leads([first, second])

    assert [
        item["lead_id"]
        for item in results
    ] == ["first", "second"]

    assert results[0]["prediction_mode"] == "predictive_ml"
    assert results[1]["prediction_mode"] == "heuristic"


def test_empty_batch():

    assert score_leads([]) == []


def test_duplicate_ids_rejected():

    with pytest.raises(ValueError):

        score_leads([
            complete_lead(),
            complete_lead(),
        ])


def test_consent_does_not_change_score():

    first = complete_lead()

    second = complete_lead()

    second["email_consent"] = False
    second["phone_consent"] = False

    assert np.isclose(
        score_lead(first)["priority_score"],
        score_lead(second)["priority_score"],
    )


def test_high_priority_segment():

    result = assign_customer_segment(
        complete_lead()
    )

    assert result["segment_id"] == "high_priority"


def test_medium_priority_segment():

    lead = complete_lead()

    lead["ml_context_compatible"] = False

    lead["heuristic_features"] = {
        "purchase_intent": "high",
        "engagement_level": "medium",
    }

    result = assign_customer_segment(lead)

    assert result["segment_id"] == "medium_priority"


def test_low_priority_segment():

    lead = complete_lead()

    lead["ml_context_compatible"] = False

    lead["heuristic_features"] = {
        "purchase_intent": "none",
        "engagement_level": "low",
    }

    assert assign_customer_segment(
        lead
    )["segment_id"] == "low_priority"


def test_cold_start_segment():

    result = assign_customer_segment({
        "lead_id": "cold-start",
    })

    assert result["segment_id"] == "cold_start"


def test_reengagement_precedence():

    lead = complete_lead()

    lead["heuristic_features"][
        "days_since_last_interaction"
    ] = 35

    assert assign_customer_segment(
        lead
    )["segment_id"] == "reengagement"


@pytest.mark.parametrize(
    "status, expected",
    [
        ("converted", "converted"),
        ("closed_lost", "closed_lost"),
    ],
)
def test_lifecycle_precedence(status, expected):

    lead = complete_lead()

    lead["lifecycle_status"] = status

    scoring = score_lead(lead)

    assert scoring["prediction_mode"] == "not_applicable"
    assert scoring["conversion_probability"] is None

    result = assign_customer_segment(
        lead,
        scoring,
    )

    assert result["segment_id"] == expected


def test_mismatched_scoring_rejected():

    lead = complete_lead("first")

    scoring = score_lead(
        complete_lead("second")
    )

    with pytest.raises(ValueError):

        assign_customer_segment(
            lead,
            scoring,
        )


def test_demo_generation_reproducible():

    assert generate_leads() == generate_leads()


def test_demo_count_and_unique_ids():

    leads = generate_leads()

    assert len(leads) == 500

    assert len({
        lead["lead_id"]
        for lead in leads
    }) == 500


def test_demo_segmentation_partition():

    leads = generate_leads()

    scores = score_leads(leads)

    report = summarize_segments(
        leads,
        scores,
    )

    assert report["total_leads"] == 500

    assert sum(
        item["size"]
        for item in report["segments"]
    ) == 500

    assert len({
        item["lead_id"]
        for item in report["assignments"]
    }) == 500

    assert np.isclose(
        sum(
            item["share_pct"]
            for item in report["segments"]
        ),
        100,
    )

    assert report["clustering_metrics"] is None

    assert len(
        json.dumps(report, allow_nan=False)
    ) > 0


def test_heuristic_probabilities_always_null():

    scores = score_leads(
        generate_leads()
    )

    for score in scores:

        if score["prediction_mode"] != "predictive_ml":

            assert score["conversion_probability"] is None


def test_model_failure_not_silenced(monkeypatch):

    from backend.intelligence import hybrid_scoring

    def broken_model():

        raise RuntimeError("Model unavailable")

    monkeypatch.setattr(
        hybrid_scoring,
        "load_model",
        broken_model,
    )

    with pytest.raises(RuntimeError):

        score_lead(complete_lead())
