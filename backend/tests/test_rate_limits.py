import json
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock
from uuid import uuid4

import httpx
import pytest
from app import crm, database, rate_limits
from app.config import settings
from app.main import app
from fastapi.testclient import TestClient
from google import genai
from google.genai.errors import APIError
from pydantic import SecretStr

client = TestClient(app)
USER, OTHER, THIRD, BUSINESS, SECOND, PRODUCT, LEAD, CAMPAIGN, TARGET = (
    str(uuid4()) for _ in range(9)
)
STAMP = "2026-12-14T00:00:00Z"


@pytest.fixture
def providers(monkeypatch):
    clock = SimpleNamespace(now=100.0)
    monkeypatch.setattr(
        rate_limits, "budget", rate_limits.RollingBudget(clock=lambda: clock.now)
    )
    monkeypatch.setattr(settings, "gemini_api_key", SecretStr("test-only"))
    monkeypatch.setattr(settings, "gemini_model", "test-model")
    monkeypatch.setattr(settings, "api_requests_per_user_per_minute", 30)
    monkeypatch.setattr(settings, "gemini_requests_per_user_per_minute", 3)
    monkeypatch.setattr(settings, "gemini_requests_per_workspace_per_minute", 5)
    monkeypatch.setattr(settings, "gemini_requests_per_service_per_minute", 10)
    target = {
        "target_uuid": TARGET,
        "lead_uuid": LEAD,
        "product_uuid": PRODUCT,
        "channel": "EMAIL",
        "action": "email",
    }
    saved = Mock()

    def db(method, path, *, user_token=None, params=None, data=None):
        if path == "/auth/v1/user":
            return {"id": user_token}
        if path.endswith("/business_members"):
            return [{"role": "OWNER"}]
        if method == "POST":
            saved(data)
            defaults = {"created_at": STAMP, "updated_at": STAMP}
            if path.endswith("/content_posts"):
                defaults.update(post_uuid=TARGET, status="DRAFT")
            if path.endswith("/followups"):
                defaults.update(
                    followup_uuid=TARGET,
                    attempts=0,
                    channel="EMAIL",
                    idempotency_key=TARGET,
                )
            return [{**defaults, **row} for row in data]
        return {
            "business_profiles": [
                {
                    "business_uuid": BUSINESS,
                    "created_at": STAMP,
                    "updated_at": STAMP,
                    "name": "SkillForge",
                    "brand_voice": None,
                    "target_audience": None,
                    "currency": "INR",
                }
            ],
            "products": [{"product_uuid": PRODUCT, "name": "Course", "price": 999}],
            "leads": [
                {
                    "lead_uuid": LEAD,
                    "product_uuid": PRODUCT,
                    "marketing_consent": True,
                    "status": "NEW",
                }
            ],
            "campaigns": [
                {"campaign_uuid": CAMPAIGN, "status": "APPROVED", "objective": "Demo"}
            ],
            "campaign_targets": [target],
            "knowledge_documents": [],
            "followups": [],
        }[path.split("/")[-1]]

    monkeypatch.setattr(database, "call", db)
    monkeypatch.setattr(crm, "call", db)
    monkeypatch.setattr(settings, "resend_webhook_secret", SecretStr(""))
    sdk = MagicMock()

    def respond(**request):
        if "intent" in request["config"].response_json_schema["properties"]:
            result = {"intent": "QUESTION", "requires_human_attention": False}
        else:
            result = {
                "title": "Course information",
                "content": "Ask us about the course.",
            }
        return SimpleNamespace(text=json.dumps(result))

    generate = sdk.return_value.__enter__.return_value.models.generate_content
    generate.side_effect = respond
    monkeypatch.setattr(genai, "Client", sdk)
    return clock, sdk, generate, saved


def headers(user=USER, business=BUSINESS):
    return {
        "Authorization": "Bearer " + user,
        "X-Business-UUID": business,
        "Origin": settings.frontend_url,
    }


def classify(user=USER, business=BUSINESS, text="Can you tell me about this course?"):
    return client.post(
        "/api/v1/interactions/classify",
        json={"text": text},
        headers=headers(user, business),
    )


def test_gemini_budget_shared_by_all_endpoints(providers):
    clock, sdk, generate, saved = providers
    assert classify().status_code == 200
    content = {
        "product_uuid": PRODUCT,
        "platform": "LinkedIn",
        "objective": "Demo",
        "content_type": "Post",
    }
    assert (
        client.post(
            "/api/v1/content/generate", json=content, headers=headers()
        ).status_code
        == 200
    )
    body = {"lead_uuid": LEAD, "objective": "Invite to demo"}
    assert (
        client.post(
            "/api/v1/followups/generate", json=body, headers=headers()
        ).status_code
        == 200
    )
    batch_path = f"/api/v1/campaigns/{CAMPAIGN}/draft-followups"
    batch = {"target_uuids": [TARGET]}
    writes = saved.call_count
    blocked = client.post(batch_path, json=batch, headers=headers())
    assert blocked.status_code == 429 and blocked.headers["Retry-After"] == "60"
    assert blocked.headers["Cache-Control"] == "no-store"
    assert blocked.headers["access-control-expose-headers"] == "Retry-After"
    assert saved.call_count == writes and generate.call_count == 3
    assert sdk.call_args.kwargs["http_options"].retry_options.attempts == 1
    clock.now += 60
    assert client.post(batch_path, json=batch, headers=headers()).status_code == 200
    assert generate.call_count == 4


def test_workspace_and_service_budgets(providers, monkeypatch):
    _, _, generate, _ = providers
    monkeypatch.setattr(settings, "gemini_requests_per_workspace_per_minute", 1)
    monkeypatch.setattr(settings, "gemini_requests_per_service_per_minute", 2)
    assert classify().status_code == 200
    assert classify(OTHER).status_code == 429
    assert classify(OTHER, SECOND).status_code == 200
    assert classify(THIRD, str(uuid4())).status_code == 429
    assert generate.call_count == 2


def test_user_budget_cannot_be_reset_by_switching_workspace(providers, monkeypatch):
    _, _, generate, _ = providers
    monkeypatch.setattr(settings, "gemini_requests_per_user_per_minute", 1)
    assert classify().status_code == 200
    assert classify(USER, SECOND).status_code == 429
    assert classify(text="Please unsubscribe me").status_code == 200
    assert classify(OTHER, SECOND).status_code == 200
    assert generate.call_count == 2


def test_api_budget_leaves_health_webhooks_and_other_users_available(
    providers, monkeypatch
):
    clock, _, _, _ = providers
    monkeypatch.setattr(settings, "api_requests_per_user_per_minute", 1)
    assert client.get("/api/v1/businesses", headers=headers()).status_code == 200
    clock.now += 29.25
    denied = client.get("/api/v1/businesses", headers=headers())
    assert denied.status_code == 429 and denied.headers["Retry-After"] == "31"
    assert client.get("/health").status_code == 200
    assert client.post("/api/v1/webhooks/resend").status_code == 422
    assert client.get("/api/v1/businesses", headers=headers(OTHER)).status_code == 200
    clock.now += 30.75
    assert client.get("/api/v1/businesses", headers=headers()).status_code == 200


def test_upstream_throttling_preserves_retry_after(providers):
    _, _, generate, _ = providers
    generate.side_effect = APIError(
        429, {}, httpx.Response(429, headers={"Retry-After": "20"})
    )
    response = classify()
    assert response.status_code == 429 and response.headers["Retry-After"] == "20"
    generate.assert_called_once()


@pytest.mark.parametrize(
    ("code", "status"),
    [(400, 502), (403, 503), (500, 503), (502, 503), (503, 503), (504, 504)],
)
def test_gemini_provider_errors_are_diagnosable_without_leaking_details(
    providers, caplog, code, status
):
    _, _, generate, saved = providers
    generate.side_effect = APIError(
        code,
        {"error": {"message": "private Gemini material"}},
        httpx.Response(code, headers={"Retry-After": "15"}),
    )
    response = classify()
    assert response.status_code == status
    assert f"code={code} output=Intent" in caplog.text
    assert "private Gemini material" not in caplog.text + response.text
    if code >= 500:
        assert response.headers["Retry-After"] == "15"
    generate.assert_called_once()
    saved.assert_not_called()


@pytest.mark.parametrize(
    ("failure", "status"), [(httpx.ReadTimeout, 504), (httpx.ConnectError, 503)]
)
def test_gemini_transport_errors_are_distinct(providers, failure, status, caplog):
    _, _, generate, _ = providers
    generate.side_effect = failure("private network detail")
    response = classify()
    assert response.status_code == status
    assert "private network detail" not in caplog.text + response.text
    assert "Gemini" in caplog.text
    generate.assert_called_once()


def test_concurrent_attempts_share_atomic_budget():
    budget = rate_limits.RollingBudget()
    limits = {("user", USER): 3, ("workspace", BUSINESS): 8}
    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(lambda _: budget.retry_after(limits), range(30)))
    assert results.count(None) == 3
    assert all(seconds > 0 for seconds in results if seconds is not None)


def test_bounded_state_recovers_after_idle_window():
    clock = SimpleNamespace(now=100.0)
    budget = rate_limits.RollingBudget(clock=lambda: clock.now, max_buckets=1)
    assert budget.retry_after({("user", USER): 3}) is None
    assert budget.retry_after({("user", OTHER): 3}) == 60
    clock.now += 60
    assert budget.retry_after({("user", OTHER): 3}) is None
