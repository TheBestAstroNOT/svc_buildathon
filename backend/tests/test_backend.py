from decimal import Decimal
from unittest.mock import Mock
from uuid import uuid4

import httpx
import pytest
from app import campaigns, crm, database, demo, followups, marketing
from app.config import settings
from app.main import app
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

client = TestClient(app)
B, U, L, P = map(str, [uuid4() for _ in range(4)])
AUTH = {"Authorization": "Bearer user-token", "X-Business-UUID": B}


@pytest.fixture(autouse=True)
def locked(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("Unexpected HTTP")

    monkeypatch.setattr(httpx, "request", blocked)
    monkeypatch.setattr(httpx, "post", blocked)
    monkeypatch.setattr(settings, "gemini_api_key", SecretStr(""))
    monkeypatch.setattr(settings, "scheduler_enabled", False)
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def owner():
    db = database.Workspace(B, U, "OWNER")
    app.dependency_overrides[database.workspace] = lambda: db
    return db


def test_api():
    for path in ["/", "/docs", "/redoc", "/openapi.json", "/health"]:
        assert client.get(path).status_code == 200
    assert client.get("/api/v1/leads").status_code == 401
    for origin in [settings.frontend_url, "https://foreign.example"]:
        res = client.options(
            "/health",
            headers={"Origin": origin, "Access-Control-Request-Method": "GET"},
        )
        assert ("access-control-allow-origin" in res.headers) == (
            origin == settings.frontend_url
        )


@pytest.mark.parametrize(
    "role,expected", [(None, 403), ("VIEWER", 200), ("EDITOR", 200)]
)
def test_authorization(monkeypatch, role, expected):
    calls = []

    def fake(method, path, **kw):
        calls.append(path)
        if path.endswith("/user"):
            assert kw["user_token"] == "user-token"
            return {"id": U}
        assert kw["params"]["business_uuid"] == "eq." + B
        if path.endswith("business_members"):
            assert kw["params"]["user_uuid"] == "eq." + U
            return [{"role": role}] if role else []
        return [{"lead_uuid": L}]

    monkeypatch.setattr(database, "call", fake)
    assert client.get("/api/v1/leads", headers=AUTH).status_code == expected
    if role != "EDITOR":
        assert client.post("/api/v1/leads", headers=AUTH, json={}).status_code == 403
    if not role:
        assert "/rest/v1/leads" not in calls


def test_invalid_token(monkeypatch):
    monkeypatch.setattr(settings, "supabase_url", "https://example.com")
    monkeypatch.setattr(settings, "supabase_anon_key", SecretStr("fake"))
    monkeypatch.setattr(httpx, "request", lambda *a, **k: httpx.Response(401))
    assert client.get("/api/v1/products", headers=AUTH).status_code == 401


@pytest.mark.parametrize("bad", [-1, "Infinity", "NaN", True])
def test_invalid_features(bad):
    with pytest.raises(ValidationError):
        crm.Features(total_visits=bad)


def test_import():
    report = crm.preview(
        "name,email,total_visits\nAva,a@example.com,\nB,a@example.com,3\nC,c@example.com,-1\nD,d@example.com,0",
        [],
    )
    assert [r["total_visits"] for r in report["accepted"]] == [None, 0]
    assert [r["reason"] for r in report["issues"]] == ["duplicate", "invalid"]
    with pytest.raises(HTTPException):
        crm.preview("marketing_consent\ntrue", [])


def test_create_lead(owner, monkeypatch):
    writes = []

    def save(method, path, **kw):
        assert method == "POST"
        writes.append(kw["data"][0])
        return [{"lead_uuid": L}]

    monkeypatch.setattr(database, "call", save)
    assert client.post("/api/v1/leads", json={"business_uuid": U}).status_code == 422
    assert (
        client.post("/api/v1/leads", json={"marketing_consent": True}).status_code
        == 422
    )
    assert client.post("/api/v1/leads", json={"total_visits": 1.5}).status_code == 201
    assert writes[0] == {"total_visits": 1.5, "business_uuid": B}
    assert writes[1]["actor_uuid"] == U


def test_missing_engine(owner):
    owner.one = lambda *a, **kw: crm.Features().model_dump()
    assert client.post(f"/api/v1/predictions/{L}/score").status_code == 503


def test_prediction_adapter(owner, monkeypatch):
    owner.one = lambda *a, **kw: crm.Features(total_visits=1.5).model_dump()
    owner.insert = lambda table, row: row

    def engine(request):
        assert request["features"]["total_visits"] == 1.5
        assert request["features"]["lead_source"] is None
        return {
            "prediction_mode": "MODEL",
            "priority_score": 10,
            "priority_category": "fixture",
            "model_version": "test",
            "explanation_scale": "fixture",
            "recommended_action": {},
            "validation_domain": "test",
            "provenance": {},
        }

    monkeypatch.setattr(app.state, "predictor", engine, raising=False)
    res = client.post(f"/api/v1/predictions/{L}/score")
    assert res.status_code == 200
    assert res.json()["conversion_probability"] is None


def test_content(owner):
    assert marketing.guard("Gain the essential skills needed to succeed in AI")["flags"]
    assert marketing.guard("Advance your career with AI")["flags"]
    assert marketing.guard("₹9,999", 9999)["flags"] == []
    assert marketing.guard("Guaranteed salary ₹999", 9999)["flags"]
    assert (
        marketing.retrieve(
            "python",
            [{"document_uuid": P, "version": 1, "extracted_text": "Python Course"}],
        )[0]["document_uuid"]
        == P
    )
    assert (
        client.post(
            "/api/v1/interactions/classify", json={"text": "Please unsubscribe"}
        ).json()["intent"]
        == "OPT_OUT"
    )
    assert (
        client.post("/api/v1/interactions/classify", json={"text": "Hello"}).status_code
        == 503
    )


@pytest.mark.parametrize("course", [name for name, _, _ in demo.COURSES])
def test_grounded_draft(owner, monkeypatch, course):
    rows = demo.fixtures()
    products = rows["products"]
    product = next(p for p in products if p["name"] == course)
    owner.one = lambda table, **kw: (
        rows["business_profiles"][0] if table == "business_profiles" else product
    )
    owner.rows = lambda table, **kw: (
        products
        if table == "products"
        else [dict(d, version=1) for d in rows["knowledge_documents"]]
    )

    def fake_generate(instruction, context, schema):
        assert len(context["excerpts"]) == 2
        for excerpt in context["excerpts"]:
            assert course in excerpt and str(product["price"]) in excerpt
            assert all(p["name"] not in excerpt for p in products if p != product)
        return schema(
            title=course, content=f"Request course details. INR {product['price']}"
        )

    monkeypatch.setattr(marketing, "generate", fake_generate)
    result = marketing.draft(
        owner,
        marketing.Brief(
            product_uuid=product["product_uuid"],
            platform="LinkedIn",
            content_type="Post",
            objective="Invite readers to request curriculum details",
        ),
    )
    refs = result["source_references"]
    assert {ref["title"] for ref in refs} == {course, "SkillForge course catalog"}
    assert all("text" not in ref for ref in refs)
    assert result["quality_report"]["flags"] == []


def test_money():
    assert campaigns.metrics([])["recorded_cost"] is None
    events = [{"event_kind": "COST", "amount": Decimal(v)} for v in ["0.1", "0.2"]]
    assert campaigns.metrics(events)["recorded_cost"] == "0.3"
    assert campaigns.metrics(events)["conversion_rate"] is None


def test_fixtures():
    rows = demo.fixtures()
    assert demo.render(rows) == demo.render(demo.fixtures())
    assert len(rows["leads"]) == 500 and len(rows["interactions"]) == 1500
    assert all(x["origin"] == "DEMO" for x in rows["campaign_events"])
    assert not any(
        x["status"] in ("SENT", "SCHEDULED", "SENDING") for x in rows["followups"]
    )


def test_worker_disabled():
    with pytest.raises(RuntimeError):
        followups.run_due()


def test_one_job_only(monkeypatch):
    monkeypatch.setattr(settings, "scheduler_enabled", True)
    monkeypatch.setattr(settings, "email_test_mode", True)
    monkeypatch.setattr(settings, "email_from", "onboarding@resend.dev")
    monkeypatch.setattr(settings, "test_email_recipient", "test@example.com")
    monkeypatch.setattr(settings, "resend_api_key", SecretStr("fake"))
    fetch = Mock(
        return_value=[
            {"business_uuid": B, "followup_uuid": L, "lead_uuid": P, "approved_by": U}
        ]
    )
    monkeypatch.setattr(followups, "call", fetch)
    send = Mock(return_value={"status": "SENT", "provider_message_id": "test-id"})
    monkeypatch.setattr(followups, "dispatch", send)
    save = Mock()
    monkeypatch.setattr(database.Workspace, "insert", save)
    followups.run_due(business_uuid=B, followup_uuid=L)
    params = fetch.call_args.kwargs["params"]
    assert params["business_uuid"] == "eq." + B and params["followup_uuid"] == "eq." + L
    assert params["limit"] == 1 and params["is_test"] == "eq.true"
    assert (
        save.call_args.args[0] == "interactions"
        and save.call_args.args[1]["origin"] == "TEST"
    )
    with pytest.raises(ValueError):
        followups.run_due(followup_uuid=L)
    with pytest.raises(RuntimeError):
        followups.run_due(business_uuid=B, followup_uuid=U)
    send.assert_called_once()


@pytest.mark.parametrize(
    "scenario,status",
    [
        ("optout", "CANCELLED"),
        ("cooldown", "CANCELLED"),
        ("timeout", "SENDING"),
        ("accepted", "SENT"),
        ("rejected", "FAILED"),
    ],
)
def test_dispatch(scenario, status, owner, monkeypatch):
    row = {
        "followup_uuid": L,
        "lead_uuid": L,
        "attempts": 0,
        "updated_at": "2026-12-14T00:00:00Z",
        "approved_by": U,
        "is_test": True,
        "channel": "EMAIL",
        "subject": "Test",
        "body": "Course info",
        "target_uuid": None,
        "idempotency_key": L,
    }

    def update(table, data, **filters):
        if data.get("status") == "SENDING":
            assert filters["status"] == "eq.SCHEDULED"
        row.update(data)
        return row

    owner.update = update
    owner.rows = lambda *a, **kw: [{}] if scenario == "cooldown" else []
    owner.one = lambda *a, **kw: {
        "marketing_consent": scenario != "optout",
        "status": "NEW",
        "product_uuid": None,
    }

    def send(url, **kwargs):
        assert kwargs["json"]["to"] == ["test@example.com"]
        assert kwargs["headers"]["Idempotency-Key"] == L
        if scenario == "timeout":
            raise httpx.ReadTimeout("timeout")
        assert scenario in ("accepted", "rejected")
        return httpx.Response(
            200 if scenario == "accepted" else 422,
            json={"id": "fixture"},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx, "post", send)
    monkeypatch.setattr(settings, "email_from", "demo@example.com")
    monkeypatch.setattr(settings, "test_email_recipient", "test@example.com")
    monkeypatch.setattr(settings, "resend_api_key", SecretStr("fake"))
    monkeypatch.setattr(settings, "scheduler_enabled", True)
    monkeypatch.setattr(settings, "email_test_mode", True)
    assert followups.dispatch(owner, row)["status"] == status


@pytest.mark.parametrize(
    "case,expected",
    [
        ("valid", 200),
        ("budget", 422),
        ("foreign", 422),
        ("stale", 409),
        ("duplicate", 422),
    ],
)
def test_optimiser(case, expected, owner, monkeypatch):
    features = crm.Features(total_visits=4).model_dump()
    prediction = {
        "lead_uuid": L,
        "prediction_uuid": U,
        "prediction_mode": "MODEL",
        "feature_snapshot": dict(features, total_visits=5 if case == "stale" else 4),
    }
    owner.one = lambda *a, **kw: {"budget": "20"}
    owner.rows = lambda table, **kw: {
        "products": [{"product_uuid": P, "contribution_margin": 100}],
        "leads": [dict(features, lead_uuid=L, product_uuid=P)],
        "lead_predictions": [prediction],
    }[table]
    owner.update = Mock()
    owner.insert = lambda table, data: data

    def engine(payload):
        target = {
            "lead_uuid": U if case == "foreign" else L,
            "product_uuid": P,
            "action": "email",
            "channel": "EMAIL",
            "estimated_cost": "21" if case == "budget" else "5",
        }
        return {
            "optimiser_version": "fixture",
            "assumptions": {},
            "risk_summary": {},
            "targets": [target, target] if case == "duplicate" else [target],
        }

    monkeypatch.setattr(app.state, "optimiser", engine, raising=False)
    result = client.post(f"/api/v1/campaigns/{B}/optimise")
    assert result.status_code == expected
    assert owner.update.called == (expected == 200)


def test_approval(owner):
    owner.one = lambda table, **kw: {
        "followups": {
            "lead_uuid": L,
            "is_test": True,
            "channel": "EMAIL",
            "subject": "Demo",
            "body": "Course info",
            "target_uuid": None,
        },
        "leads": {"marketing_consent": True, "status": "NEW", "product_uuid": None},
    }[table]
    owner.update = Mock(return_value={"status": "APPROVED"})
    owner.audit = Mock()
    path = f"/api/v1/followups/{L}/approve"
    assert client.post(path).status_code == 422
    params = {"reviewed_at": "2026-12-14T00:00:00Z"}
    owner.role = "EDITOR"
    assert client.post(path, params=params).status_code == 403
    owner.role = "OWNER"
    assert client.post(path, params=params).status_code == 200
    assert owner.update.call_args.kwargs["updated_at"].startswith("eq.2026-12-14")
