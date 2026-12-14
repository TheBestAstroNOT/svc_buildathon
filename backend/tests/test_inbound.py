import base64
import hmac
import json
import time
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from uuid import UUID, uuid4

import httpx
import pytest
from app import database, followups, inbound
from app.config import settings
from app.main import app
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import SecretStr

client = TestClient(app)
endpoint = "/api/v1/webhooks/resend"
key = b"webhook fixture"
sender = "demo@example.com"


@pytest.fixture
def mailbox(monkeypatch):
    business, lead, job, email = [str(uuid4()) for _ in range(4)]
    monkeypatch.setattr(
        settings,
        "resend_webhook_secret",
        SecretStr("whsec_" + base64.b64encode(key).decode()),
    )
    monkeypatch.setattr(settings, "resend_reply_domain", "qa.resend.app")
    monkeypatch.setattr(
        settings,
        "resend_reply_token_secret",
        SecretStr("local test fixture for HMAC keys only"),
    )
    monkeypatch.setattr(settings, "resend_inbound_api_key", SecretStr("fixture"))
    monkeypatch.setattr(settings, "test_email_recipient", sender)
    alias = inbound.reply_to(UUID(job), sender)
    at = datetime.now(UTC)
    state = {
        "is_test": False,
        "consent": True,
        "consent_at": at - timedelta(days=1),
        "occurred_at": at,
        "alias": alias,
        "outage": False,
        "email": email,
        "job": job,
    }
    rows = {}
    message = {
        "id": email,
        "from": sender,
        "to": [alias],
        "text": "Please unsubscribe me.\n\nThanks,\nDemo",
        "authentication": {"dmarc": "pass"},
        "subject": "private subject",
    }

    def call(method, path, params=None, data=None):
        if path.endswith("/followups"):
            assert (
                params["followup_uuid"] == "eq." + job and params["status"] == "eq.SENT"
            )
            return [
                {
                    "business_uuid": business,
                    "lead_uuid": lead,
                    "is_test": state["is_test"],
                }
            ]
        if method == "POST":
            assert path.endswith("/interactions")
            row = data[0]
            assert (row["business_uuid"], row["lead_uuid"], row["followup_uuid"]) == (
                business,
                lead,
                job,
            )
            assert "private" not in json.dumps(data) and sender not in json.dumps(data)
            rows[row["interaction_uuid"]] = row
            return data
        assert (
            params["business_uuid"] == "eq." + business
            and params["lead_uuid"] == "eq." + lead
        )
        if path.endswith("/interactions"):
            if "interaction_uuid" in params:
                iid = params["interaction_uuid"][3:]
                return [rows[iid]] if iid in rows else []
            return [{**row, "created_at": row["occurred_at"]} for row in rows.values()]
        if method == "PATCH":
            if state["outage"]:
                raise HTTPException(502, "Temporary failure")
            changed = datetime.fromisoformat(data["consent_updated_at"])
            assert (
                params["email"] == "eq." + sender
                and params["marketing_consent"] == "eq.true"
            )
            assert params["or"].endswith(".lt." + data["consent_updated_at"] + ")")
            if state["consent_at"] < changed:
                state.update(consent=data["marketing_consent"], consent_at=changed)
            return []
        return [{"email": sender}]

    def get(request):
        assert (
            request.method == "GET" and request.url.path == "/emails/receiving/" + email
        )
        return httpx.Response(200, json=message)

    with httpx.Client(transport=httpx.MockTransport(get)) as provider:
        monkeypatch.setattr(
            inbound.httpx, "stream", lambda *a, **kw: provider.stream(*a, **kw)
        )
        db = Mock(side_effect=call)
        monkeypatch.setattr(inbound, "call", db)
        monkeypatch.setattr(database, "call", db)
        app.dependency_overrides[database.workspace] = lambda: database.Workspace(
            business, "viewer", "VIEWER"
        )
        yield state, message, rows, db, lead
        app.dependency_overrides.clear()


def event(state, *, msg="msg_inbound", valid=True, **data):
    raw = json.dumps(
        {
            "type": "email.received",
            "created_at": state["occurred_at"].isoformat(),
            "data": {
                "email_id": state["email"],
                "from": sender,
                "to": [state["alias"]],
                "business_uuid": str(uuid4()),
                **data,
            },
        }
    ).encode()
    stamp = str(int(time.time()))
    signature = hmac.digest(key, f"{msg}.{stamp}.".encode() + raw, "sha256")
    return client.post(
        endpoint,
        content=raw + (b" " if not valid else b""),
        headers={
            "svix-id": msg,
            "svix-timestamp": stamp,
            "svix-signature": "v1," + base64.b64encode(signature).decode(),
        },
    )


def test_optout_retry_and_timeline(mailbox):
    state, _, rows, _, lead = mailbox
    state["outage"] = True
    assert event(state).status_code == 502 and state["consent"] and len(rows) == 1
    state["outage"] = False
    assert event(state, msg="another_provider_delivery").json() == {
        "result": "duplicate"
    }
    assert not state["consent"] and len(rows) == 1
    row = client.get(f"/api/v1/leads/{lead}/interactions").json()[0]
    assert row["kind"] == row["intent"] == "OPT_OUT" and row["origin"] == "OBSERVED"
    assert row["followup_uuid"] == state["job"]
    state.update(consent=True, consent_at=datetime.now(UTC) + timedelta(minutes=1))
    assert event(state).json() == {"result": "duplicate"} and state["consent"]


@pytest.mark.parametrize(
    "reason", ["test", "dmarc_failed", "missing_auth", "older", "quoted"]
)
def test_no_automatic_optout(mailbox, reason):
    state, message, rows, _, _ = mailbox
    if reason == "test":
        state["is_test"] = True
    if reason == "dmarc_failed":
        message["authentication"] = {"dmarc": "fail"}
    if reason == "missing_auth":
        message.pop("authentication")
    if reason == "older":
        state["consent_at"] = state["occurred_at"] + timedelta(seconds=1)
    if reason == "quoted":
        message["text"] = (
            "Could you send the price?\n\nOn Monday, Alex wrote:\n> Unsubscribe me."
        )
    assert event(state).json() == {"result": "recorded"} and state["consent"]
    row = next(iter(rows.values()))
    assert row["intent"] == ("QUESTION" if reason == "quoted" else "OPT_OUT")
    assert row["origin"] == ("TEST" if reason == "test" else "OBSERVED")


def test_invalid_unmatched_and_auto_replies(mailbox):
    state, message, rows, db, _ = mailbox
    assert event(state, valid=False).status_code == 401
    assert event(state, **{"from": "other@example.com"}).json() == {"result": "ignored"}
    assert event(state, to=["invalid@qa.resend.app"]).json() == {"result": "ignored"}
    db.assert_not_called()
    message["headers"] = {"Auto-Submitted": "auto-replied"}
    assert event(state).json() == {"result": "ignored"} and not rows


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("I'm interested", "INTERESTED"),
        ("That's too expensive", "PRICE_OBJECTION"),
        ("Do not unsubscribe me.", "OTHER"),
        ("Yes, but I'm not interested.", "OTHER"),
        ("Quote from your policy:\nUnsubscribe me.", "OTHER"),
        ("Please unsubscribe me from your newsletter.", "OPT_OUT"),
        (None, "OTHER"),
    ],
)
def test_classification(body, expected):
    assert inbound.classify(body) == expected


def test_dispatch_sends_unique_reply_to(mailbox, monkeypatch):
    state, _, _, _, _ = mailbox
    monkeypatch.setattr(settings, "scheduler_enabled", True)
    monkeypatch.setattr(settings, "email_test_mode", True)
    monkeypatch.setattr(settings, "resend_api_key", SecretStr("fixture"))
    monkeypatch.setattr(settings, "email_from", "onboarding@resend.dev")
    at = state["occurred_at"].isoformat()
    row = {
        "followup_uuid": state["job"],
        "lead_uuid": str(uuid4()),
        "approved_at": at,
        "updated_at": at,
        "approved_by": str(uuid4()),
        "attempts": 0,
        "idempotency_key": str(uuid4()),
        "subject": "Test",
        "body": "Test",
    }
    db = Mock()
    db.update.side_effect = lambda table, data, **kw: {**row, **data}
    db.rows.return_value = []
    monkeypatch.setattr(followups, "check_message", Mock())
    monkeypatch.setattr(followups, "eligible_lead", Mock())
    posted = Mock(
        return_value=httpx.Response(
            200,
            json={"id": state["email"]},
            request=httpx.Request("POST", "https://api.resend.com/emails"),
        )
    )
    monkeypatch.setattr(followups.httpx, "post", posted)
    assert followups.dispatch(db, row)["status"] == "SENT"
    assert posted.call_args.kwargs["json"]["reply_to"] == [state["alias"]]
    assert posted.call_args.kwargs["json"]["to"] == [sender]
