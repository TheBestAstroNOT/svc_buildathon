POLICY_VERSION = "growthpilot-action-policy-v1"

CAMPAIGN_HORIZON_DAYS = 14

GLOBAL_COOLDOWN_DAYS = 2

ROLLING_CONTACT_WINDOW_DAYS = 14

MAX_CONTACTS_PER_WINDOW = 3


ACTIONS = {
    "send_email": {
        "label": "Personalized marketing email",
        "channel": "email",
        "cost_inr": 5,
        "cooldown_days": 3,
        "requires_approval": True,
        "is_outbound": True,
    },
    "phone_call": {
        "label": "Sales counselling call",
        "channel": "phone",
        "cost_inr": 120,
        "cooldown_days": 7,
        "requires_approval": True,
        "is_outbound": True,
    },
    "webinar_invite": {
        "label": "Webinar invitation",
        "channel": "email",
        "cost_inr": 40,
        "cooldown_days": 14,
        "requires_approval": True,
        "is_outbound": True,
    },
    "collect_information": {
        "label": "Internal CRM information review",
        "channel": "internal",
        "cost_inr": 0,
        "cooldown_days": 0,
        "requires_approval": False,
        "is_outbound": False,
    },
    "no_action": {
        "label": "No outreach action",
        "channel": "none",
        "cost_inr": 0,
        "cooldown_days": 0,
        "requires_approval": False,
        "is_outbound": False,
    },
}


MARKETING_ACTIONS = (
    "send_email",
    "phone_call",
    "webinar_invite",
)


SEGMENT_PREFERENCES = {
    "high_priority": [
        "phone_call",
        "webinar_invite",
        "send_email",
        "no_action",
    ],
    "medium_priority": [
        "webinar_invite",
        "send_email",
        "phone_call",
        "no_action",
    ],
    "low_priority": [
        "send_email",
        "no_action",
    ],
    "reengagement": [
        "send_email",
        "webinar_invite",
        "no_action",
    ],
    "cold_start": [
        "collect_information",
        "no_action",
    ],
    "converted": [
        "no_action",
    ],
    "closed_lost": [
        "no_action",
    ],
}
