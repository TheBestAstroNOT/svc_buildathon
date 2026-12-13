from datetime import datetime, timedelta, timezone

import json
import pytest

from backend.intelligence.action_schemas import (
    ContactState,
)

from backend.intelligence.action_eligibility import (
    evaluate_action_eligibility,
)

from backend.intelligence.next_best_action import (
    recommend_next_action,
)

from backend.intelligence.hybrid_scoring import (
    score_lead,
)

from scripts.generate_skillforge_demo import (
    generate_leads,
)

from scripts.generate_demo_contact_history import (
    generate_contact_states,
)


NOW = datetime(
    2026, 12, 14,
    tzinfo=timezone.utc,
)


def example_lead():

    return {
        "lead_id": "nba-test-001",
        "ml_context_compatible": False,
        "heuristic_features": {
            "purchase_intent": "high",
            "engagement_level": "high",
            "product_suitability": "strong",
            "days_since_last_interaction": 1,
            "response_behavior": "positive",
        },
        "email_consent": True,
        "phone_consent": True,
        "lifecycle_status": "prospect",
        "product_id": "ai_ml",
    }


def example_state():

    return {
        "lead_id": "nba-test-001",
        "as_of": NOW.isoformat(),
        "global_opt_out": False,
        "history_verified": True,
        "pending_outreach": False,
        "completed_contacts": [],
    }


def event(
    action,
    days_ago,
    event_id="contact-1",
):

    return {
        "event_id": event_id,
        "action": action,
        "occurred_at": (
            NOW - timedelta(days=days_ago)
        ).isoformat(),
    }


def check(
    action="send_email",
    lead=None,
    state=None,
    segment="high_priority",
):

    return evaluate_action_eligibility(
        example_lead() if lead is None else lead,
        example_state() if state is None else state,
        action,
        segment,
    )


@pytest.mark.parametrize(
    "action",
    [
        "send_email",
        "phone_call",
        "webinar_invite",
    ],
)
def test_valid_marketing_actions(action):

    assert check(action)["eligible"] is True


@pytest.mark.parametrize(
    "consent",
    [False, None],
)
def test_email_consent_required(consent):

    lead = example_lead()
    lead["email_consent"] = consent

    assert check(
        "send_email",
        lead=lead,
    )["eligible"] is False

    assert check(
        "webinar_invite",
        lead=lead,
    )["eligible"] is False


@pytest.mark.parametrize(
    "consent",
    [False, None],
)
def test_phone_consent_required(consent):

    lead = example_lead()
    lead["phone_consent"] = consent

    assert check(
        "phone_call",
        lead=lead,
    )["eligible"] is False


@pytest.mark.parametrize(
    "opt_out",
    [True, None],
)
def test_global_opt_out_blocks_outreach(opt_out):

    state = example_state()
    state["global_opt_out"] = opt_out

    for action in [
        "send_email",
        "phone_call",
        "webinar_invite",
    ]:

        assert check(
            action,
            state=state,
        )["eligible"] is False


def test_unknown_history_blocked():

    state = example_state()
    state["history_verified"] = False

    result = check(state=state)

    assert result["eligible"] is False

    assert (
        "communication_history_unverified"
        in result["blocking_reasons"]
    )


@pytest.mark.parametrize(
    "pending",
    [True, None],
)
def test_pending_outreach_blocked(pending):

    state = example_state()
    state["pending_outreach"] = pending

    assert check(
        state=state
    )["eligible"] is False


def test_global_cooldown():

    state = example_state()

    state["completed_contacts"] = [
        event("phone_call", 1)
    ]

    result = check(state=state)

    assert result["eligible"] is False

    assert (
        "global_contact_cooldown"
        in result["blocking_reasons"]
    )


def test_global_cooldown_boundary():

    state = example_state()

    state["completed_contacts"] = [
        event("phone_call", 2)
    ]

    assert check(
        state=state
    )["eligible"] is True


@pytest.mark.parametrize(
    "action, days, expected",
    [
        ("send_email", 2, False),
        ("send_email", 3, True),
        ("phone_call", 6, False),
        ("phone_call", 7, True),
        ("webinar_invite", 13, False),
        ("webinar_invite", 14, True),
    ],
)
def test_action_cooldown_boundaries(
    action,
    days,
    expected,
):

    state = example_state()

    state["completed_contacts"] = [
        event(action, days)
    ]

    assert check(
        action,
        state=state,
    )["eligible"] is expected


def test_shared_email_channel_cooldown():

    state = example_state()

    state["completed_contacts"] = [
        event("webinar_invite", 2)
    ]

    result = check(
        "send_email",
        state=state,
    )

    assert result["eligible"] is False

    assert (
        "email_channel_cooldown"
        in result["blocking_reasons"]
    )


def test_rolling_frequency_limit():

    state = example_state()

    state["completed_contacts"] = [
        event("send_email", 4, "a"),
        event("phone_call", 8, "b"),
        event("webinar_invite", 12, "c"),
    ]

    result = check(state=state)

    assert result["eligible"] is False

    assert (
        "rolling_contact_frequency_limit"
        in result["blocking_reasons"]
    )


def test_rolling_window_boundary():

    state = example_state()

    state["completed_contacts"] = [
        event("send_email", 4, "a"),
        event("phone_call", 8, "b"),
        event("webinar_invite", 14, "c"),
    ]

    assert check(
        state=state
    )["eligible"] is True


def test_negative_response_requires_review():

    lead = example_lead()

    lead["heuristic_features"][
        "response_behavior"
    ] = "negative"

    result = check(lead=lead)

    assert result["eligible"] is False

    assert (
        "negative_response_requires_manual_review"
        in result["blocking_reasons"]
    )


@pytest.mark.parametrize(
    "status",
    ["converted", "closed_lost"],
)
def test_inactive_lifecycle(status):

    lead = example_lead()
    lead["lifecycle_status"] = status

    result = recommend_next_action(
        lead,
        example_state(),
    )

    assert result["recommended_action"] == "no_action"

    assert result["eligible_marketing_actions"] == []


def test_high_priority_recommendation():

    result = recommend_next_action(
        example_lead(),
        example_state(),
    )

    assert result["recommended_action"] == "phone_call"

    assert result["requires_approval"] is True

    assert result["execution_status"] == (
        "approval_required"
    )


def test_alternative_when_phone_blocked():

    lead = example_lead()
    lead["phone_consent"] = False

    result = recommend_next_action(
        lead,
        example_state(),
    )

    assert result["recommended_action"] == (
        "webinar_invite"
    )


def test_no_action_when_outreach_blocked():

    state = example_state()
    state["global_opt_out"] = True

    result = recommend_next_action(
        example_lead(),
        state,
    )

    assert result["recommended_action"] == "no_action"

    assert result["eligible_marketing_actions"] == []


def test_cold_start_internal_task():

    lead = {
        "lead_id": "nba-test-001"
    }

    result = recommend_next_action(
        lead,
        example_state(),
    )

    assert result["recommended_action"] == (
        "collect_information"
    )

    assert result["eligible_marketing_actions"] == []

    assert result["conversion_probability"] is None


def test_no_action_always_available():

    state = example_state()
    state["global_opt_out"] = True

    assert check(
        "no_action",
        state=state,
    )["eligible"] is True


def test_future_event_rejected():

    state = example_state()

    state["completed_contacts"] = [
        event("send_email", -1)
    ]

    with pytest.raises(ValueError):
        ContactState.model_validate(state)


def test_duplicate_event_rejected():

    state = example_state()

    state["completed_contacts"] = [
        event("send_email", 5, "duplicate"),
        event("phone_call", 8, "duplicate"),
    ]

    with pytest.raises(ValueError):
        ContactState.model_validate(state)


def test_mismatched_contact_state_rejected():

    state = example_state()
    state["lead_id"] = "wrong-lead"

    with pytest.raises(ValueError):

        recommend_next_action(
            example_lead(),
            state,
        )


def test_unknown_action_rejected():

    with pytest.raises(ValueError):
        check("invalid_action")


def test_financial_values_not_fabricated():

    result = recommend_next_action(
        example_lead(),
        example_state(),
    )

    assert result[
        "estimated_incremental_conversion_probability"
    ] is None

    assert result[
        "expected_incremental_profit_inr"
    ] is None


def test_json_serialization():

    result = recommend_next_action(
        example_lead(),
        example_state(),
    )

    assert json.dumps(
        result,
        allow_nan=False,
    )


def test_history_reproducibility():

    leads = generate_leads()

    assert (
        generate_contact_states(leads)
        == generate_contact_states(leads)
    )


def test_history_population_alignment():

    leads = generate_leads()

    states = generate_contact_states(leads)

    assert len(states) == 500

    assert {
        state["lead_id"]
        for state in states
    } == {
        lead["lead_id"]
        for lead in leads
    }

    for state in states:
        ContactState.model_validate(state)


def test_recommendation_matches_eligibility():

    lead = example_lead()

    scoring = score_lead(lead)

    result = recommend_next_action(
        lead,
        example_state(),
        scoring=scoring,
    )

    selected = next(
        item
        for item in result["all_action_candidates"]
        if item["action_id"] == result["recommended_action"]
    )

    assert selected["eligible"] is True
