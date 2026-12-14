"""Correlate signed inbound provider events with a specific outbound message."""

import hmac
import re
from datetime import UTC, datetime
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid5

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, Field, ValidationError

from .config import settings
from .database import call

Intent = Literal["OPT_OUT", "INTERESTED", "PRICE_OBJECTION", "QUESTION", "OTHER"]
ALIAS = re.compile(r"r-([a-f0-9]{32})-([a-f0-9]{24})")
DOMAIN = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9]{2,63}")
OPT_OUT = re.compile(
    r"(?:please\s+)?(?:unsubscribe(?:\s+me)?(?: from (?:your|this|the) (?:emails|mailing list|newsletter))?|opt me out|remove me from "
    r"(?:your|this|the) (?:mailing |email )?list|stop (?:emailing|contacting) me|"
    r"(?:do not|don't) (?:email|contact) me|no more emails)(?:\s+please)?[.!]*",
    re.IGNORECASE,
)
QUOTE = re.compile(
    r"^\s*(?:On .+ wrote:|From:\s+.+|[- ]*Original Message[- ]*|--\s*)$", re.IGNORECASE
)
MAX_EMAIL_BYTES = 1024 * 1024


class Envelope(BaseModel):
    sender: str = Field(alias="from")
    to: list[str]
    received_for: list[str] | None = None


class Received(Envelope):
    id: UUID
    text: str | None = None
    headers: dict[str, str] | None = None
    authentication: dict[str, str | None] | None = None


def address(value: str) -> str:
    return value.strip().casefold()


def reply_to(followup_uuid: UUID, recipient: str) -> str | None:
    """Use a per-follow-up address bound to the intended recipient."""
    domain = settings.resend_reply_domain.strip().lower()
    key = settings.resend_reply_token_secret.get_secret_value().encode()
    if not domain and not key:
        return None
    if len(key) < 32 or len(domain) > 189 or not DOMAIN.fullmatch(domain):
        raise HTTPException(503, "Reply routing is misconfigured")
    message = f"resend-reply-v1:{domain}:{followup_uuid.hex}:{address(recipient)}"
    token = hmac.digest(key, message.encode(), "sha256").hex()[:24]
    return f"r-{followup_uuid.hex}-{token}@{domain}"


def route(sender: str, recipients: list[str]) -> UUID | None:
    if not settings.resend_reply_domain:
        return None
    matches = set()
    for recipient in recipients:
        candidate = address(recipient)
        local, _, domain = candidate.rpartition("@")
        match = ALIAS.fullmatch(local)
        if domain == settings.resend_reply_domain.strip().lower() and match:
            uid = UUID(match[1])
            expected = reply_to(uid, sender)
            if expected and hmac.compare_digest(candidate, expected):
                matches.add(uid)
    return next(iter(matches)) if len(matches) == 1 else None


def fetch(email_id: UUID) -> Received:
    key = settings.resend_inbound_api_key.get_secret_value()
    if not key:
        raise HTTPException(503, "Inbound email access is unavailable")
    try:
        body = bytearray()
        with httpx.stream(
            "GET",
            f"https://api.resend.com/emails/receiving/{email_id}",
            headers={"Authorization": f"Bearer {key}"},
            timeout=10.0,
        ) as response:
            response.raise_for_status()
            for chunk in response.iter_bytes():
                if len(body) + len(chunk) > MAX_EMAIL_BYTES:
                    raise HTTPException(
                        413, "Received email exceeds the processing limit"
                    )
                body.extend(chunk)
        received = Received.model_validate_json(body)
        if received.id != email_id:
            raise ValueError
    except (httpx.HTTPError, ValidationError, ValueError):
        raise HTTPException(502, "Unable to retrieve the received email") from None
    return received


def classify(text: str | None) -> Intent:
    if not text or len(text) > 6000:
        return "OTHER"
    lines = []
    for line in text.splitlines():
        if QUOTE.fullmatch(line):
            break
        if lines and re.fullmatch(
            r"\s*(?:thanks|thank you|regards|best regards)[,.!]?\s*",
            line,
            re.IGNORECASE,
        ):
            break
        if not line.lstrip().startswith(">"):
            lines.append(line)
    reply = "\n".join(lines).strip()
    # A standalone request qualifies. General mentions stay advisory.
    if OPT_OUT.fullmatch(reply):
        return "OPT_OUT"
    if re.search(
        r"\b(too expensive|can't afford|cannot afford|out of my budget|price objection)\b",
        reply,
        re.IGNORECASE,
    ):
        return "PRICE_OBJECTION"
    if "?" in reply:
        return "QUESTION"
    if re.search(r"\b(?:not|no longer) interested\b", reply, re.IGNORECASE):
        return "OTHER"
    if re.search(
        r"\b(?:yes[,!]|(?:i am|i'm) interested|i'd like to (?:enrol|enroll|register))",
        reply,
        re.IGNORECASE,
    ):
        return "INTERESTED"
    return "OTHER"


def process(
    email_id: UUID, occurred_at: datetime, payload: dict
) -> Literal["recorded", "duplicate", "ignored"]:
    try:
        envelope = Envelope.model_validate(payload)
    except ValidationError:
        raise HTTPException(400, "Invalid inbound envelope") from None
    uid = route(envelope.sender, envelope.received_for or envelope.to)
    if uid is None:
        return "ignored"
    jobs = call(
        "GET",
        "/rest/v1/followups",
        params={
            "followup_uuid": f"eq.{uid}",
            "status": "eq.SENT",
            "channel": "eq.EMAIL",
            "select": "business_uuid,lead_uuid,is_test",
            "limit": 1,
        },
    )
    if not jobs:
        if (datetime.now(UTC) - occurred_at).total_seconds() < 600:
            raise HTTPException(503, "Awaiting outbound follow-up")
        return "ignored"
    job = jobs[0]
    scope = {
        "business_uuid": "eq." + job["business_uuid"],
        "lead_uuid": "eq." + job["lead_uuid"],
    }
    leads = call(
        "GET", "/rest/v1/leads", params={**scope, "select": "email", "limit": 1}
    )
    recipient = (
        settings.test_email_recipient
        if job["is_test"]
        else (leads[0]["email"] if leads else None)
    )
    if not leads or not recipient or address(recipient) != address(envelope.sender):
        return "ignored"

    interaction_id = str(
        uuid5(NAMESPACE_URL, "growthpilot:resend:inbound:" + str(email_id))
    )
    interaction_scope = {
        **scope,
        "interaction_uuid": "eq." + interaction_id,
        "followup_uuid": f"eq.{uid}",
        "select": "kind,origin,occurred_at",
        "limit": 1,
    }
    rows = call("GET", "/rest/v1/interactions", params=interaction_scope)
    duplicate = bool(rows)
    if rows:
        entry = rows[0]
    else:
        received = fetch(email_id)
        if (
            address(received.sender) != address(envelope.sender)
            or route(received.sender, received.received_for or received.to) != uid
        ):
            return "ignored"
        headers = {
            key.lower(): value.strip().lower()
            for key, value in (received.headers or {}).items()
        }
        if (
            headers.get("auto-submitted", "no") != "no"
            or headers.get("return-path") == "<>"
            or headers.get("list-id")
            or headers.get("precedence") in ("bulk", "junk", "list")
        ):
            return "ignored"
        intent = classify(received.text)
        origin = "TEST" if job["is_test"] else "OBSERVED"
        trusted = (received.authentication or {}).get("dmarc") == "pass"
        # Use receipt time from the provider, never a sender-controlled Date header.
        entry = {
            "interaction_uuid": interaction_id,
            "business_uuid": job["business_uuid"],
            "lead_uuid": job["lead_uuid"],
            "followup_uuid": str(uid),
            "channel": "EMAIL",
            "direction": "INBOUND",
            "origin": origin,
            "intent": intent,
            "kind": "OPT_OUT"
            if intent == "OPT_OUT" and trusted and origin == "OBSERVED"
            else "REPLY",
            "occurred_at": occurred_at.astimezone(UTC).isoformat(),
            "source_reference": "resend-inbound:" + str(email_id),
        }
        try:
            call("POST", "/rest/v1/interactions", data=[entry])
        except HTTPException as exc:
            if exc.status_code != 409:
                raise
            rows = call("GET", "/rest/v1/interactions", params=interaction_scope)
            if not rows:
                raise
            entry = rows[0]
            duplicate = True
    if entry["kind"] == "OPT_OUT" and entry["origin"] == "OBSERVED":
        # A retry can finish the write after a partial failure. Newer consent wins.
        at = entry["occurred_at"]
        call(
            "PATCH",
            "/rest/v1/leads",
            params={
                **scope,
                "email": "eq." + recipient,
                "marketing_consent": "eq.true",
                "or": f"(consent_updated_at.is.null,consent_updated_at.lt.{at})",
            },
            data={
                "marketing_consent": False,
                "consent_source": "RESEND_REPLY_OPT_OUT",
                "consent_updated_at": at,
            },
        )
    return "duplicate" if duplicate else "recorded"
