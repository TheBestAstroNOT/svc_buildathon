"""Signed Resend notifications and workspace-scoped delivery history."""

import base64
import hmac
import time
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid5

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import AwareDatetime, BaseModel, ValidationError

from . import inbound
from .config import settings
from .database import DB, call
from .responses import Error, FollowupStatus

receiver = APIRouter(tags=["Resend"])
router = APIRouter(tags=["Follow-ups"])
Outcome = Literal["DELIVERED", "BOUNCED", "FAILED"]
OUTCOMES: dict[str, Outcome] = {
    "email.delivered": "DELIVERED",
    "email.bounced": "BOUNCED",
    "email.failed": "FAILED",
}


class Notification(BaseModel):
    type: str
    created_at: AwareDatetime
    data: dict


class Receipt(BaseModel):
    result: Literal["recorded", "duplicate", "ignored"]


class DeliveryEvent(BaseModel):
    status: Outcome
    occurred_at: AwareDatetime


class DeliveryHistory(BaseModel):
    followup_uuid: UUID
    is_test: bool
    dispatch_status: FollowupStatus
    delivery_status: Outcome | None
    events: list[DeliveryEvent]


def verify(raw: bytes, message_id: str, timestamp: str, signatures: str):
    secret = settings.resend_webhook_secret.get_secret_value()
    try:
        key = base64.b64decode(secret.removeprefix("whsec_"), validate=True)
        if not key or not secret.startswith("whsec_"):
            raise ValueError
    except ValueError:
        raise HTTPException(503, "Webhook signing secret unavailable") from None
    if (
        not message_id
        or not message_id.isascii()
        or not timestamp.isascii()
        or not timestamp.isdecimal()
        or len(timestamp) > 12
        or abs(int(time.time()) - int(timestamp)) > 300
    ):
        raise HTTPException(401, "Invalid webhook signature")
    signed = f"{message_id}.{timestamp}.".encode("ascii") + raw
    expected = base64.b64encode(hmac.digest(key, signed, "sha256"))
    if not any(
        hmac.compare_digest(expected, part[3:].encode())
        for part in signatures.split()
        if part.startswith("v1,")
    ):
        raise HTTPException(401, "Invalid webhook signature")


def record(message_id: str, email_id: UUID, event: Notification) -> Receipt:
    # The provider ID is unique. Derive both IDs from the dispatch record only.
    matches = call(
        "GET",
        "/rest/v1/followups",
        params={
            "select": "business_uuid,followup_uuid",
            "provider_message_id": f"eq.{email_id}",
            "status": "eq.SENT",
            "channel": "eq.EMAIL",
            "limit": 1,
        },
    )
    if not matches:
        # The notification can arrive before dispatch commits the provider ID.
        if datetime.now(UTC) - event.created_at < timedelta(minutes=10):
            raise HTTPException(503, "Awaiting provider correlation")
        return Receipt(result="ignored")
    job = matches[0]
    audit_id = str(uuid5(NAMESPACE_URL, "growthpilot:resend:" + message_id))
    entry = {
        "audit_uuid": audit_id,
        "business_uuid": job["business_uuid"],
        "actor_type": "SYSTEM",
        "entity_type": "followups",
        "entity_uuid": job["followup_uuid"],
        "action": "RESEND_" + OUTCOMES[event.type],
        "change_summary": {"occurred_at": event.created_at.astimezone(UTC).isoformat()},
    }
    try:
        call("POST", "/rest/v1/audit_logs", data=[entry])
    except HTTPException as exc:
        if exc.status_code != 409:
            raise
        # A primary-key collision counts as a replay only for this exact event.
        rows = call(
            "GET",
            "/rest/v1/audit_logs",
            params={
                "audit_uuid": "eq." + audit_id,
                "business_uuid": "eq." + job["business_uuid"],
                "select": ",".join(entry),
                "limit": 1,
            },
        )
        if rows != [entry]:
            raise
        return Receipt(result="duplicate")
    return Receipt(result="recorded")


@receiver.post(
    "/webhooks/resend",
    responses={code: {"model": Error} for code in (400, 401, 409, 413, 422, 502, 503)},
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["type", "created_at", "data"],
                        "properties": {
                            "type": {
                                "type": "string",
                                "enum": [*OUTCOMES, "email.received"],
                            },
                            "created_at": {"type": "string", "format": "date-time"},
                            "data": {
                                "type": "object",
                                "required": ["email_id"],
                                "properties": {
                                    "email_id": {"type": "string", "format": "uuid"},
                                    "from": {
                                        "type": "string",
                                        "description": "Sender for email.received",
                                    },
                                    "to": {
                                        "type": "array",
                                        "items": {"type": "string"},
                                        "description": "Recipients for email.received",
                                    },
                                    "received_for": {
                                        "type": "array",
                                        "items": {"type": "string"},
                                        "description": "Envelope recipients when present",
                                    },
                                },
                            },
                        },
                    }
                }
            },
        }
    },
)
async def resend(
    request: Request,
    svix_id: str = Header(),
    svix_timestamp: str = Header(),
    svix_signature: str = Header(),
) -> Receipt:
    """Verify the original signed payload before decoding or storing any fields."""
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 262144:
            raise HTTPException(413, "Webhook too large")
        raw.extend(chunk)
    verify(bytes(raw), svix_id, svix_timestamp, svix_signature)
    try:
        event = Notification.model_validate_json(raw)
        if event.type not in OUTCOMES and event.type != "email.received":
            return Receipt(result="ignored")
        email_id = UUID(str(event.data.get("email_id")))
    except (ValidationError, ValueError):
        raise HTTPException(400, "Invalid event payload") from None
    if event.type == "email.received":
        if event.created_at > datetime.now(UTC) + timedelta(minutes=5):
            raise HTTPException(400, "Invalid event timestamp")
        result = await run_in_threadpool(
            inbound.process, email_id, event.created_at, event.data
        )
        return Receipt(result=result)
    return await run_in_threadpool(record, svix_id, email_id, event)


@router.get("/followups/{uid}/delivery")
def delivery(uid: UUID, db: DB) -> DeliveryHistory:
    """Latest verified provider outcome and history. Null means no verified outcome."""
    job = db.one("followups", followup_uuid=uid)
    rows = db.rows(
        "audit_logs",
        entity_type="eq.followups",
        entity_uuid=f"eq.{uid}",
        actor_type="eq.SYSTEM",
        action="in.(RESEND_DELIVERED,RESEND_BOUNCED,RESEND_FAILED)",
        select="action,change_summary",
        order="audit_uuid",
    )
    events = [
        DeliveryEvent(
            status=row["action"].removeprefix("RESEND_"),
            occurred_at=row["change_summary"]["occurred_at"],
        )
        for row in rows
    ]
    # Prefer negative outcomes when the provider timestamps are identical.
    events.sort(
        key=lambda e: (e.occurred_at, e.status != "DELIVERED", e.status), reverse=True
    )
    return DeliveryHistory(
        followup_uuid=uid,
        is_test=job["is_test"],
        dispatch_status=job["status"],
        delivery_status=events[0].status if events else None,
        events=events,
    )
