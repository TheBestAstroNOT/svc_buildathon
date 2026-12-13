from datetime import datetime
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    AwareDatetime,
    model_validator,
)


OutboundAction = Literal[
    "send_email",
    "phone_call",
    "webinar_invite",
]


class ContactEvent(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
    )

    event_id: str = Field(min_length=1)

    action: OutboundAction

    occurred_at: AwareDatetime


class ContactState(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
    )

    lead_id: str = Field(min_length=1)

    as_of: AwareDatetime

    global_opt_out: bool | None = None

    history_verified: bool = False

    pending_outreach: bool | None = None

    completed_contacts: list[ContactEvent] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def validate_history(self):

        ids = [
            event.event_id
            for event in self.completed_contacts
        ]

        if len(set(ids)) != len(ids):
            raise ValueError("Duplicate contact event IDs")

        for event in self.completed_contacts:

            if event.occurred_at > self.as_of:
                raise ValueError(
                    "Completed contact cannot occur in the future"
                )

        return self
