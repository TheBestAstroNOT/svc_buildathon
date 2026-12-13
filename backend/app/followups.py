"""Test-only dispatch. Process persisted due jobs with python -m app.followups."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import AwareDatetime, EmailStr, TypeAdapter

from .config import settings
from .crm import Input, Text
from .database import DB, Workspace, call
from .marketing import Brief, Copy, draft, guard

router = APIRouter(tags=["Follow-ups"])


def now():
    return datetime.now(UTC)


class Compose(Input):
    lead_uuid: UUID
    target_uuid: UUID | None = None
    objective: Text


@router.get("/followups")
def queue(db: DB):
    return db.rows("followups", order="scheduled_at.asc.nullslast,followup_uuid")


@router.post("/followups/generate")
def compose(body: Compose, db: DB):
    db.require(owner=True)
    lead = db.one("leads", lead_uuid=body.lead_uuid)
    product = lead["product_uuid"]
    campaign = None
    if body.target_uuid:
        target = db.one(
            "campaign_targets", target_uuid=body.target_uuid, lead_uuid=body.lead_uuid
        )
        campaign = target["campaign_uuid"]
        product = target["product_uuid"]
        if target["channel"].upper() != "EMAIL":
            raise HTTPException(409, "Allocation is not email")
    if (
        not product
        or not lead["marketing_consent"]
        or lead["status"] in ("CONVERTED", "LOST")
    ):
        raise HTTPException(409, "Product and active marketing consent required")
    copy = draft(
        db,
        Brief(
            product_uuid=product,
            campaign_uuid=campaign,
            objective=body.objective,
            platform="EMAIL",
            content_type="Follow-up",
        ),
    )
    return db.insert(
        "followups",
        dict(
            lead_uuid=str(body.lead_uuid),
            target_uuid=str(body.target_uuid) if body.target_uuid else None,
            subject=copy.pop("title"),
            body=copy.pop("content"),
            status="PENDING_APPROVAL",
            **copy,
        ),
    )


@router.patch("/followups/{uid}")
def edit(uid: UUID, body: Copy, db: DB):
    return db.update(
        "followups",
        {"subject": body.title, "body": body.content},
        followup_uuid=f"eq.{uid}",
        status="in.(DRAFT,PENDING_APPROVAL,APPROVED,SCHEDULED)",
    )


def check_message(db, row):
    lead = db.one("leads", lead_uuid=row["lead_uuid"])
    if not lead["marketing_consent"] or lead["status"] in ("CONVERTED", "LOST"):
        raise HTTPException(409, "Lead ineligible")
    if (
        row.get("approved_at")
        and lead.get("consent_updated_at")
        and (
            datetime.fromisoformat(lead["consent_updated_at"])
            > datetime.fromisoformat(row["approved_at"])
        )
    ):
        raise HTTPException(409, "Consent changed since approval")
    if not row["is_test"] or row["channel"] != "EMAIL" or not row["subject"]:
        raise HTTPException(409, "Only test emails supported")
    product = lead["product_uuid"]
    if row["target_uuid"]:
        target = db.one(
            "campaign_targets",
            target_uuid=row["target_uuid"],
            lead_uuid=row["lead_uuid"],
        )
        campaign = db.one("campaigns", campaign_uuid=target["campaign_uuid"])
        if (
            campaign["status"] not in ("APPROVED", "ACTIVE")
            or target["channel"].upper() != "EMAIL"
        ):
            raise HTTPException(409, "Inactive campaign or invalid action")
        product = target["product_uuid"]
    item = (
        db.one("products", product_uuid=product, is_active="true") if product else None
    )
    review = guard(row["subject"] + " " + row["body"], item["price"] if item else None)
    if review["flags"]:
        raise HTTPException(409, "Resolve quality flags before sending")
    return review


@router.post("/followups/{uid}/approve")
def approve(uid: UUID, db: DB, reviewed_at: AwareDatetime):
    db.require(owner=True)
    row = db.one("followups", followup_uuid=uid)
    report = check_message(db, row)
    result = db.update(
        "followups",
        {
            "status": "APPROVED",
            "approved_by": db.user,
            "approved_at": now().isoformat(),
            "quality_report": report,
        },
        followup_uuid=f"eq.{uid}",
        updated_at="eq." + reviewed_at.isoformat(),
        status="in.(DRAFT,PENDING_APPROVAL)",
    )
    db.audit("APPROVED", "followups", uid)
    return result


@router.post("/followups/{uid}/schedule")
def schedule(uid: UUID, at: AwareDatetime, db: DB):
    db.require(owner=True)
    if at <= now():
        raise HTTPException(422, "Choose a future instant")
    row = db.one("followups", followup_uuid=uid, status="APPROVED")
    check_message(db, row)
    result = db.update(
        "followups",
        {"scheduled_at": at.isoformat(), "status": "SCHEDULED"},
        followup_uuid=f"eq.{uid}",
        status="eq.APPROVED",
        updated_at="eq." + row["updated_at"],
        is_test="eq.true",
    )
    db.audit("SCHEDULED", "followups", uid)
    return result


@router.post("/followups/{uid}/cancel")
def cancel(uid: UUID, db: DB):
    result = db.update(
        "followups",
        {"status": "CANCELLED"},
        followup_uuid=f"eq.{uid}",
        status="in.(DRAFT,PENDING_APPROVAL,APPROVED,SCHEDULED)",
    )
    db.audit("CANCELLED", "followups", uid)
    return result


def dispatch(db: Workspace, job):
    if (
        not settings.scheduler_enabled
        or not settings.email_test_mode
        or not settings.resend_api_key
        or not settings.email_from
    ):
        raise RuntimeError("Test dispatch is disabled or not configured")
    recipient = TypeAdapter(EmailStr).validate_python(settings.test_email_recipient)
    uid = job["followup_uuid"]
    try:
        row = db.update(
            "followups",
            {
                "status": "SENDING",
                "claimed_at": now().isoformat(),
                "attempts": job["attempts"] + 1,
            },
            followup_uuid="eq." + uid,
            status="eq.SCHEDULED",
            updated_at="eq." + job["updated_at"],
            scheduled_at="lte." + now().isoformat(),
            is_test="eq.true",
        )
    except HTTPException as exc:
        # Only a failed claim can safely be skipped as a competing worker.
        if exc.status_code == 409:
            return None
        raise
    filters = {"followup_uuid": "eq." + uid, "status": "eq.SENDING"}
    try:
        db.one(
            "business_members",
            user_uuid=row["approved_by"],
            role="OWNER",
            is_active="true",
        )
        cutoff = now() - timedelta(hours=settings.followup_cooldown_hours)
        if db.rows(
            "followups",
            limit=1,
            lead_uuid="eq." + row["lead_uuid"],
            status="eq.SENT",
            sent_at="gte." + cutoff.isoformat(),
        ):
            raise HTTPException(409, "Cooldown")
        check_message(db, row)
    except HTTPException as e:
        if e.status_code >= 500:
            return db.update(
                "followups",
                {
                    "status": "FAILED",
                    "failure_reason": "Eligibility unavailable. Email not submitted.",
                },
                **filters,
            )
        return db.update(
            "followups",
            {"status": "CANCELLED", "failure_reason": "Eligibility check failed"},
            **filters,
        )
    try:
        response = httpx.post(
            "https://api.resend.com/emails",
            timeout=10,
            headers={
                "Authorization": "Bearer " + settings.resend_api_key.get_secret_value(),
                "Idempotency-Key": row["idempotency_key"],
            },
            json={
                "from": settings.email_from,
                "to": [recipient],
                "subject": "[TEST] " + row["subject"],
                "text": row["body"],
            },
        )
        if 400 <= response.status_code < 500 and response.status_code not in (408, 409):
            return db.update(
                "followups",
                {
                    "status": "FAILED",
                    "failure_reason": f"Provider {response.status_code}",
                },
                **filters,
            )
        response.raise_for_status()
        message_id = response.json()["id"]
        if not isinstance(message_id, str) or not message_id.strip():
            raise ValueError
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        # Keep the lead locked until an operator reconciles the provider response.
        return db.update(
            "followups",
            {"failure_reason": "Provider outcome unknown. Review before retry."},
            **filters,
        )
    return db.update(
        "followups",
        {
            "status": "SENT",
            "sent_at": now().isoformat(),
            "provider_message_id": message_id,
        },
        **filters,
    )


def run_due(*, business_uuid: UUID | None = None, followup_uuid: UUID | None = None):
    """Run a batch or restrict dispatch to one approved job in one workspace."""
    if (business_uuid is None) != (followup_uuid is None):
        raise ValueError("One-off dispatch requires both the workspace and job UUID")
    if not settings.scheduler_enabled or not settings.email_test_mode:
        raise RuntimeError("Enable scheduler and test mode explicitly")
    if not settings.email_from or not settings.resend_api_key:
        raise RuntimeError("Missing test mail configuration")
    TypeAdapter(EmailStr).validate_python(settings.test_email_recipient)
    params = {
        "status": "eq.SCHEDULED",
        "is_test": "eq.true",
        "scheduled_at": "lte." + now().isoformat(),
        "order": "scheduled_at,followup_uuid",
        "limit": 25,
    }
    if followup_uuid is not None:
        params.update(
            business_uuid=f"eq.{business_uuid}",
            followup_uuid=f"eq.{followup_uuid}",
            limit=1,
        )
    jobs = call("GET", "/rest/v1/followups", params=params)
    for job in jobs:
        if followup_uuid is not None and (
            job["business_uuid"] != str(business_uuid)
            or job["followup_uuid"] != str(followup_uuid)
        ):
            raise RuntimeError("Unexpected job outside the requested scope")
        db = Workspace(job["business_uuid"], job["approved_by"], "OWNER")
        result = dispatch(db, job)
        if result is not None:
            db.insert(
                "audit_logs",
                {
                    "actor_type": "SYSTEM",
                    "action": "DISPATCH_" + result["status"],
                    "entity_type": "followups",
                    "entity_uuid": job["followup_uuid"],
                },
            )
            if result["status"] == "SENT":
                db.insert(
                    "interactions",
                    {
                        "lead_uuid": job["lead_uuid"],
                        "followup_uuid": job["followup_uuid"],
                        "channel": "EMAIL",
                        "direction": "OUTBOUND",
                        "kind": "PROVIDER_ACCEPTED",
                        "origin": "TEST",
                        "source_reference": result["provider_message_id"],
                    },
                )


if __name__ == "__main__":
    run_due()
