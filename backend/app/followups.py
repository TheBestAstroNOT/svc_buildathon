"""Test-only dispatch. Process persisted due jobs with python -m app.followups."""

from datetime import UTC, datetime, timedelta
from uuid import NAMESPACE_URL, UUID, uuid5

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import AwareDatetime, EmailStr, Field, TypeAdapter

from . import engine, inbound
from . import responses as out
from .config import settings
from .crm import Input, Text
from .database import DB, Workspace, call
from .marketing import GEMINI_ERRORS, Brief, Copy, draft, guard

router = APIRouter(tags=["Follow-ups"])


def now():
    return datetime.now(UTC)


class Compose(Input):
    lead_uuid: UUID
    target_uuid: UUID | None = None
    objective: Text


class DraftBatch(Input):
    target_uuids: list[UUID] = Field(min_length=1, max_length=25)


def pending_email(lead, target, copy):
    row = {
        "lead_uuid": str(lead),
        "target_uuid": str(target) if target else None,
        "subject": copy["title"],
        "body": copy["content"],
        "source_references": copy["source_references"],
        "quality_report": copy["quality_report"],
        "status": "PENDING_APPROVAL",
        "is_test": True,
    }
    if target:
        # The unique database key also protects concurrent single and batch requests.
        row["idempotency_key"] = str(
            uuid5(NAMESPACE_URL, f"growthpilot:target:{target}:email")
        )
    return row


def existing_targets(db, ids):
    return {
        row["target_uuid"]
        for row in db.rows(
            "followups",
            select="target_uuid",
            target_uuid="in.(" + ",".join(ids) + ")",
            order="followup_uuid",
        )
    }


@router.post(
    "/campaigns/{uid}/draft-followups",
    response_model=out.BatchDrafts,
    responses=GEMINI_ERRORS,
)
def draft_followups(uid: UUID, body: DraftBatch, db: DB):
    """Generate one shared email for a selected group of matching allocations."""
    db.require(owner=True)
    campaign = db.one("campaigns", campaign_uuid=uid)
    if campaign["status"] not in ("APPROVED", "ACTIVE"):
        raise HTTPException(409, "Approve the campaign first")
    ids = list(dict.fromkeys(map(str, body.target_uuids)))
    targets = {
        t["target_uuid"]: t
        for t in db.rows(
            "campaign_targets",
            campaign_uuid=f"eq.{uid}",
            target_uuid="in.(" + ",".join(ids) + ")",
            order="target_uuid",
            select="target_uuid,lead_uuid,product_uuid,channel,action",
        )
    }
    if targets.keys() != set(ids):
        raise HTTPException(404, "Allocation missing from this campaign")
    group = targets[ids[0]]
    if any(
        t["channel"].upper() != "EMAIL"
        or t["action"] != group["action"]
        or t["product_uuid"] != group["product_uuid"]
        for t in targets.values()
    ):
        raise HTTPException(422, "Select email targets with one product and action")
    existing = existing_targets(db, ids)
    pending = [targets[key] for key in ids if key not in existing]
    if not pending:
        return {"created": [], "skipped_existing": ids}
    leads = {t["lead_uuid"] for t in pending}
    eligible = db.rows(
        "leads",
        select="lead_uuid",
        order="lead_uuid",
        lead_uuid="in.(" + ",".join(sorted(leads)) + ")",
        marketing_consent="eq.true",
        status="not.in.(CONVERTED,LOST)",
        product_uuid="eq." + group["product_uuid"],
    )
    if {r["lead_uuid"] for r in eligible} != leads:
        raise HTTPException(409, "Lead eligibility changed. Review the allocation.")
    if len(group["action"]) > 500:
        raise HTTPException(422, "Allocated action exceeds the brief length limit")
    copy = draft(
        db,
        Brief(
            product_uuid=group["product_uuid"],
            campaign_uuid=uid,
            platform="EMAIL",
            content_type="Follow-up",
            objective=group["action"],
        ),
    )
    rows = db.insert(
        "followups",
        [pending_email(t["lead_uuid"], t["target_uuid"], copy) for t in pending],
    )
    db.audit("FOLLOWUPS_DRAFTED", "campaigns", uid)
    return {
        "created": rows,
        "skipped_existing": [key for key in ids if key in existing],
    }


@router.get("/followups", response_model=list[out.Followup])
def queue(db: DB):
    return db.rows("followups", order="scheduled_at.asc.nullslast,followup_uuid")


@router.get("/followups/queue-summary", response_model=out.QueueSummary)
def queue_summary(db: DB):
    """Persisted test email counts. Review uncertain or stalled claims before retrying."""
    db.require(owner=True)
    checked = now()
    jobs = db.rows(
        "followups",
        order="followup_uuid",
        channel="eq.EMAIL",
        is_test="eq.true",
        status="in.(SCHEDULED,SENDING,FAILED)",
        select="followup_uuid,status,scheduled_at,claimed_at,failure_reason",
    )
    scheduled = [
        datetime.fromisoformat(j["scheduled_at"])
        for j in jobs
        if j["status"] == "SCHEDULED"
    ]
    sending = [j for j in jobs if j["status"] == "SENDING"]
    return out.QueueSummary(
        checked_at=checked,
        scheduled=len(scheduled),
        due=sum(at <= checked for at in scheduled),
        next_scheduled_at=min(scheduled, default=None),
        sending=len(sending),
        failed=sum(j["status"] == "FAILED" for j in jobs),
        review_required=[
            j["followup_uuid"]
            for j in sending
            if j["failure_reason"]
            or datetime.fromisoformat(j["claimed_at"])
            <= checked - timedelta(minutes=15)
        ],
    )


@router.post(
    "/followups/generate", response_model=out.Followup, responses=GEMINI_ERRORS
)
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
        if product != lead["product_uuid"]:
            raise HTTPException(409, "Lead product changed since allocation")
        if target["channel"].upper() != "EMAIL":
            raise HTTPException(409, "Allocation is not email")
        if existing_targets(db, [str(body.target_uuid)]):
            raise HTTPException(
                409, "Review the existing follow-up for this allocation"
            )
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
        pending_email(body.lead_uuid, body.target_uuid, copy),
    )


@router.patch("/followups/{uid}", response_model=out.Followup)
def edit(uid: UUID, body: Copy, db: DB):
    return db.update(
        "followups",
        {"subject": body.title, "body": body.content},
        followup_uuid=f"eq.{uid}",
        status="in.(DRAFT,PENDING_APPROVAL,APPROVED,SCHEDULED)",
    )


def eligible_lead(db, row):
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
    return lead


def check_message(db, row):
    lead = eligible_lead(db, row)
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
            or target["product_uuid"] != lead["product_uuid"]
        ):
            raise HTTPException(409, "Inactive campaign or invalid action")
        if campaign.get("optimiser_version", "") and campaign[
            "optimiser_version"
        ].startswith("growthpilot-cpsat-"):
            pred = db.one(
                "lead_predictions",
                prediction_uuid=target["prediction_uuid"],
                lead_uuid=row["lead_uuid"],
            )
            state = engine.contact_states(
                db, {row["lead_uuid"]: lead}, exclude=row["followup_uuid"]
            )
            try:
                options = engine.eligible(lead, state[row["lead_uuid"]], pred)
            except ImportError:
                raise HTTPException(503, "Action policy unavailable") from None
            if not any(a["action_id"] == target["action"] for a in options):
                raise HTTPException(409, "Action no longer eligible")
        product = target["product_uuid"]
    item = (
        db.one("products", product_uuid=product, is_active="true") if product else None
    )
    review = guard(row["subject"] + " " + row["body"], item["price"] if item else None)
    if review["flags"]:
        raise HTTPException(409, "Resolve quality flags before sending")
    return review


@router.post("/followups/{uid}/approve", response_model=out.Followup)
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


@router.post("/followups/{uid}/schedule", response_model=out.Followup)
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


@router.post("/followups/{uid}/cancel", response_model=out.Followup)
def cancel(uid: UUID, db: DB):
    result = db.update(
        "followups",
        {"status": "CANCELLED"},
        followup_uuid=f"eq.{uid}",
        status="in.(DRAFT,PENDING_APPROVAL,APPROVED,SCHEDULED)",
    )
    db.audit("CANCELLED", "followups", uid)
    return result


def test_recipient():
    if (
        not settings.scheduler_enabled
        or not settings.email_test_mode
        or not settings.resend_api_key
        or not settings.email_from
    ):
        raise RuntimeError("Test dispatch is disabled or not configured")
    try:
        return TypeAdapter(EmailStr).validate_python(settings.test_email_recipient)
    except ValueError:
        raise RuntimeError("Configure one authorised test recipient") from None


def dispatch(db: Workspace, job):
    recipient = test_recipient()
    uid = job["followup_uuid"]
    reply_address = inbound.reply_to(UUID(uid), recipient)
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
            channel="eq.EMAIL",
            approved_at="not.is.null",
            approved_by="not.is.null",
        )
    except HTTPException as exc:
        # Only a failed claim can safely be skipped as a competing worker.
        if exc.status_code == 409:
            return None
        raise
    filters = {"followup_uuid": "eq." + uid, "status": "eq.SENDING"}
    try:
        if not row.get("approved_at") or not row.get("approved_by"):
            raise HTTPException(409, "Approval required")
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
        # Policy and catalog reads may take time. Check the live consent decision
        # once more immediately before handing the message to the provider.
        eligible_lead(db, row)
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
                **({"reply_to": [reply_address]} if reply_address else {}),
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


def process_job(job):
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
    return result["status"] if result is not None else "SKIPPED"


BATCH_SIZE = 25


def due_jobs(business_uuid=None, followup_uuid=None, after=None):
    test_recipient()
    params = {
        "select": "business_uuid,followup_uuid,lead_uuid,approved_by,attempts,updated_at,scheduled_at",
        "status": "eq.SCHEDULED",
        "channel": "eq.EMAIL",
        "is_test": "eq.true",
        "approved_by": "not.is.null",
        "approved_at": "not.is.null",
        "scheduled_at": "lte." + now().isoformat(),
        "order": "scheduled_at,followup_uuid",
        "limit": BATCH_SIZE,
    }
    if business_uuid is not None:
        params["business_uuid"] = f"eq.{business_uuid}"
    if followup_uuid is not None:
        params.update(followup_uuid=f"eq.{followup_uuid}", limit=1)
    if after:
        # Seek past locked rows. Offset pagination skips rows when earlier jobs finish.
        at, uid = after
        params["or"] = (
            f"(scheduled_at.gt.{at},and(scheduled_at.eq.{at},followup_uuid.gt.{uid}))"
        )
    jobs = call("GET", "/rest/v1/followups", params=params)
    for job in jobs:
        if (
            business_uuid is not None and job["business_uuid"] != str(business_uuid)
        ) or (followup_uuid is not None and job["followup_uuid"] != str(followup_uuid)):
            raise RuntimeError("Unexpected job outside the requested scope")
    return jobs


def run_due(*, business_uuid: UUID | None = None, followup_uuid: UUID | None = None):
    """Run a batch or restrict dispatch to one approved job in one workspace."""
    if (business_uuid is None) != (followup_uuid is None):
        raise ValueError("One-off dispatch requires both the workspace and job UUID")
    for job in due_jobs(business_uuid, followup_uuid):
        process_job(job)


if __name__ == "__main__":
    run_due()
