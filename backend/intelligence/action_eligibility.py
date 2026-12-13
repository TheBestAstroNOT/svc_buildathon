from datetime import timedelta

from .hybrid_schemas import HybridLead

from .action_schemas import ContactState

from .action_policy import (
    ACTIONS,
    POLICY_VERSION,
    GLOBAL_COOLDOWN_DAYS,
    ROLLING_CONTACT_WINDOW_DAYS,
    MAX_CONTACTS_PER_WINDOW,
)


def latest_contact(events):

    if not events:
        return None

    return max(
        event.occurred_at
        for event in events
    )


def evaluate_action_eligibility(
    lead,
    contact_state,
    action_id,
    segment_id,
):

    lead = HybridLead.model_validate(lead)

    state = ContactState.model_validate(
        contact_state
    )

    if lead.lead_id != state.lead_id:
        raise ValueError("Contact state lead ID mismatch")

    if action_id not in ACTIONS:
        raise ValueError("Unknown marketing action")

    action = ACTIONS[action_id]

    reasons = []

    eligible_after = None

    def block_until(timestamp):

        nonlocal eligible_after

        if (
            eligible_after is None
            or timestamp > eligible_after
        ):
            eligible_after = timestamp

    if action_id == "no_action":

        pass

    elif lead.lifecycle_status != "prospect":

        reasons.append(
            "inactive_acquisition_lifecycle"
        )

    elif action_id == "collect_information":

        if segment_id != "cold_start":

            reasons.append(
                "information_collection_not_required"
            )

    elif action["is_outbound"]:

        if state.global_opt_out is not False:

            reasons.append(
                "global_opt_out_or_unknown"
            )

        if not state.history_verified:

            reasons.append(
                "communication_history_unverified"
            )

        if state.pending_outreach is not False:

            reasons.append(
                "pending_outreach_or_unknown"
            )

        if action["channel"] == "email":

            if lead.email_consent is not True:

                reasons.append(
                    "email_consent_not_granted"
                )

        elif action["channel"] == "phone":

            if lead.phone_consent is not True:

                reasons.append(
                    "phone_consent_not_granted"
                )

        if segment_id == "cold_start":

            reasons.append(
                "insufficient_customer_evidence"
            )

        if (
            lead.heuristic_features.response_behavior
            == "negative"
        ):

            reasons.append(
                "negative_response_requires_manual_review"
            )

        events = state.completed_contacts

        last_outbound = latest_contact(events)

        if last_outbound is not None:

            global_ready = (
                last_outbound
                + timedelta(days=GLOBAL_COOLDOWN_DAYS)
            )

            if state.as_of < global_ready:

                reasons.append(
                    "global_contact_cooldown"
                )

                block_until(global_ready)

        same_action_events = [
            event for event in events
            if event.action == action_id
        ]

        last_same_action = latest_contact(
            same_action_events
        )

        if last_same_action is not None:

            action_ready = (
                last_same_action
                + timedelta(
                    days=action["cooldown_days"]
                )
            )

            if state.as_of < action_ready:

                reasons.append(
                    "action_specific_cooldown"
                )

                block_until(action_ready)

        if action["channel"] == "email":

            email_events = [
                event for event in events
                if ACTIONS[event.action]["channel"] == "email"
            ]

            last_email = latest_contact(
                email_events
            )

            if last_email is not None:

                email_ready = (
                    last_email
                    + timedelta(days=3)
                )

                if state.as_of < email_ready:

                    reasons.append(
                        "email_channel_cooldown"
                    )

                    block_until(email_ready)

        window_start = (
            state.as_of
            - timedelta(
                days=ROLLING_CONTACT_WINDOW_DAYS
            )
        )

        recent_contacts = sorted(
            [
                event.occurred_at
                for event in events
                if event.occurred_at > window_start
            ],
            reverse=True,
        )

        if (
            len(recent_contacts)
            >= MAX_CONTACTS_PER_WINDOW
        ):

            reasons.append(
                "rolling_contact_frequency_limit"
            )

            frequency_ready = (
                recent_contacts[
                    MAX_CONTACTS_PER_WINDOW - 1
                ]
                + timedelta(
                    days=ROLLING_CONTACT_WINDOW_DAYS
                )
            )

            block_until(frequency_ready)

    return {
        "lead_id": lead.lead_id,
        "action_id": action_id,
        "action_label": action["label"],
        "channel": action["channel"],
        "cost_inr": action["cost_inr"],
        "is_outbound": action["is_outbound"],
        "eligible": len(reasons) == 0,
        "blocking_reasons": reasons,
        "time_based_hold_until": (
            eligible_after.isoformat()
            if eligible_after is not None
            else None
        ),
        "requires_approval": action[
            "requires_approval"
        ],
        "policy_version": POLICY_VERSION,
        "evaluated_at": state.as_of.isoformat(),
    }


def enumerate_action_candidates(
    lead,
    contact_state,
    segment_id,
):

    return [
        evaluate_action_eligibility(
            lead,
            contact_state,
            action_id,
            segment_id,
        )
        for action_id in ACTIONS
    ]
