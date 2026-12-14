import base64
import hashlib
import hmac
import json
import time
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from app import database, webhooks
from app.config import settings
from app.main import app
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import SecretStr

client = TestClient(app)
endpoint = "/api/v1/webhooks/resend"
business, job, email, foreign = [str(uuid4()) for _ in range(4)]
history = f"/api/v1/followups/{job}/delivery"
key = b"local test fixture only"


@pytest.fixture
def store(monkeypatch):
    monkeypatch.setattr(
        settings,
        "resend_webhook_secret",
        SecretStr("whsec_" + base64.b64encode(key).decode()),
    )
    logs = {}

    def call(method, path, *, params=None, data=None):
        if path == "/rest/v1/followups":
            assert method == "GET"
            if "provider_message_id" in params:
                assert params["status"] == "eq.SENT" and params["channel"] == "eq.EMAIL"
                return (
                    [{"business_uuid": business, "followup_uuid": job}]
                    if params["provider_message_id"] == "eq." + email
                    else []
                )
            assert params["followup_uuid"] == "eq." + job
            return (
                [{"status": "SENT", "is_test": True}]
                if params["business_uuid"] == "eq." + business
                else []
            )
        assert path == "/rest/v1/audit_logs"
        if method == "POST":
            entry = data[0]
            assert entry["business_uuid"] == business and entry["entity_uuid"] == job
            if entry["audit_uuid"] in logs:
                raise HTTPException(409, "Duplicate")
            logs[entry["audit_uuid"]] = entry
            return data
        assert params["business_uuid"] == "eq." + business
        if "audit_uuid" in params:
            return [logs[params["audit_uuid"][3:]]]
        assert (
            params["entity_uuid"] == "eq." + job and params["actor_type"] == "eq.SYSTEM"
        )
        return list(logs.values())

    monkeypatch.setattr(webhooks, "call", call)
    monkeypatch.setattr(database, "call", call)
    app.dependency_overrides[database.workspace] = lambda: database.Workspace(
        business, "user", "VIEWER"
    )
    yield logs
    app.dependency_overrides.clear()


def payload(kind="delivered", at="2025-01-01T00:00:00Z", recipient_id=email):
    return json.dumps(
        {
            "type": "email." + kind,
            "created_at": at,
            "data": {
                "email_id": recipient_id,
                "subject": "private",
                "to": ["private@example.com"],
                "business_uuid": foreign,
                "bounce": {"message": "private"},
            },
        },
        indent=2,
    ).encode()


def signed(body, ident="msg_1", offset=0):
    stamp = str(int(time.time()) + offset)
    signature = hmac.new(
        key, f"{ident}.{stamp}.".encode() + body, hashlib.sha256
    ).digest()
    return {
        "svix-id": ident,
        "svix-timestamp": stamp,
        "svix-signature": "v1,bad v1," + base64.b64encode(signature).decode(),
    }


def send(body, ident="msg_1"):
    return client.post(endpoint, content=body, headers=signed(body, ident))


@pytest.mark.parametrize("kind", ["delivered", "bounced", "failed"])
def test_delivery_and_retry(store, kind):
    assert client.get(history).json()["delivery_status"] is None
    body = payload(kind)
    assert send(body).json() == {"result": "recorded"}
    assert send(body).json() == {"result": "duplicate"}
    assert len(store) == 1 and "private" not in json.dumps(store)
    result = client.get(history).json()
    assert result["dispatch_status"] == "SENT" and result["is_test"]
    assert result["delivery_status"] == kind.upper() and len(result["events"]) == 1
    app.dependency_overrides[database.workspace] = lambda: database.Workspace(
        foreign, "user", "OWNER"
    )
    assert client.get(history).status_code == 404


def test_event_order_and_conflict(store):
    assert send(payload("bounced", "2025-01-02T00:00:00Z")).status_code == 200
    assert send(payload("delivered"), "msg_2").status_code == 200
    assert send(payload("failed")).status_code == 409
    result = client.get(history).json()
    assert result["delivery_status"] == "BOUNCED"
    assert [e["status"] for e in result["events"]] == ["BOUNCED", "DELIVERED"]


def test_invalid_requests_never_touch_storage(store, monkeypatch):
    def blocked(*args, **kwargs):
        pytest.fail("Unexpected database call")

    monkeypatch.setattr(webhooks, "call", blocked)
    raw = payload()
    assert client.post(endpoint, content=raw).status_code == 422
    assert (
        client.post(endpoint, content=raw + b" ", headers=signed(raw)).status_code
        == 401
    )
    for offset in (-600, 600):
        assert (
            client.post(
                endpoint, content=raw, headers=signed(raw, offset=offset)
            ).status_code
            == 401
        )
    assert send(b"{").status_code == 400
    assert send(payload(recipient_id="bad")).status_code == 400
    assert send(b"x" * 262145).status_code == 413
    assert send(payload("opened")).json() == {"result": "ignored"}
    monkeypatch.setattr(settings, "resend_webhook_secret", SecretStr(""))
    assert send(raw).status_code == 503


def test_early_callback_and_unknown_message(store):
    assert (
        send(
            payload(recipient_id=foreign, at=datetime.now(UTC).isoformat())
        ).status_code
        == 503
    )
    assert send(payload(recipient_id=foreign)).json() == {"result": "ignored"}
    assert not store


def test_transient_failure(store, monkeypatch):
    original = webhooks.call

    def outage(method, *args, **kwargs):
        if method == "POST":
            raise HTTPException(502, "Unavailable")
        return original(method, *args, **kwargs)

    monkeypatch.setattr(webhooks, "call", outage)
    assert send(payload()).status_code == 502
    assert not store
    monkeypatch.setattr(webhooks, "call", original)
    assert send(payload()).json() == {"result": "recorded"}


def test_delivery_requires_auth():
    assert client.get(history).status_code == 401
