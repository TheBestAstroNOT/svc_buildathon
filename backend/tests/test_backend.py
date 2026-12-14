from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Event, Lock
from unittest.mock import Mock
from uuid import UUID, uuid4

import httpx
import pytest
from app import campaigns, crm, database, demo, followups, marketing, scheduler
from app.config import settings
from app.main import app
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

client = TestClient(app)
B, U, L, P = map(str, [uuid4() for _ in range(4)])
AUTH = {"Authorization": "Bearer user-token", "X-Business-UUID": B}
STAMP = "2026-12-14T00:00:00Z"
RECORD = {"business_uuid": B, "created_at": STAMP}
MUTABLE = {**RECORD, "updated_at": STAMP}
LEAD = {**MUTABLE, "lead_uuid": L, "status": "NEW", "marketing_consent": False}
MESSAGE = {
    **MUTABLE,
    "followup_uuid": U,
    "lead_uuid": L,
    "channel": "EMAIL",
    "attempts": 0,
    "source_references": [],
    "body": "Course info",
    "is_test": True,
    "idempotency_key": P,
}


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


@pytest.mark.parametrize(
    "case,code",
    [
        ("ok", 200),
        ("retry", 200),
        ("mixed", 422),
        ("foreign", 404),
        ("revoked", 409),
        ("draft", 409),
        ("viewer", 403),
        ("quota", 429),
        ("partial", 200),
        ("oversized", 422),
    ],
)
def test_campaign_drafts(owner, monkeypatch, case, code):
    first, second = str(uuid4()), str(uuid4())
    target = {
        "target_uuid": first,
        "lead_uuid": L,
        "product_uuid": P,
        "channel": "email",
        "action": "invite",
    }
    other = dict(
        target,
        target_uuid=second,
        lead_uuid=U,
        action="call" if case == "mixed" else "invite",
    )
    if case == "viewer":
        owner.role = "VIEWER"
    owner.one = Mock(
        return_value={"status": "DRAFT" if case == "draft" else "APPROVED"}
    )

    def rows(table, **filters):
        if table == "campaign_targets":
            assert filters["campaign_uuid"] == "eq." + B
            return [target] if case == "foreign" else [target, other]
        if table == "followups":
            return (
                [target, other]
                if case == "retry"
                else [target]
                if case == "partial"
                else []
            )
        assert table == "leads"
        assert filters["marketing_consent"] == "eq.true"
        assert filters["product_uuid"] == "eq." + P
        assert filters["status"] == "not.in.(CONVERTED,LOST)"
        return (
            [{"lead_uuid": U}]
            if case in ("revoked", "partial")
            else [{"lead_uuid": U}, {"lead_uuid": L}]
        )

    owner.rows = rows
    owner.insert = Mock(
        side_effect=lambda table, data: [{**MESSAGE, **r} for r in data]
    )
    owner.audit = Mock()
    copy = {
        "title": "Review",
        "content": "Details",
        "source_references": [],
        "quality_report": {"flags": []},
    }
    generate = Mock(return_value=copy)
    if case == "quota":
        generate.side_effect = HTTPException(429, "Quota")
    monkeypatch.setattr(followups, "draft", generate)
    ids = [first] * 26 if case == "oversized" else [first, second, first]
    response = client.post(
        f"/api/v1/campaigns/{B}/draft-followups", json={"target_uuids": ids}
    )
    assert response.status_code == code
    if code != 200 or case == "retry":
        owner.insert.assert_not_called()
        owner.audit.assert_not_called()
        if case != "quota":
            generate.assert_not_called()
        if case == "retry":
            assert response.json() == {
                "created": [],
                "skipped_existing": [first, second],
            }
        return
    generate.assert_called_once()
    brief = generate.call_args.args[1]
    assert str(brief.campaign_uuid) == B and brief.objective == "invite"
    assert L not in brief.model_dump_json() and U not in brief.model_dump_json()
    owner.insert.assert_called_once()
    owner.audit.assert_called_once_with("FOLLOWUPS_DRAFTED", "campaigns", UUID(B))
    created = response.json()["created"]
    assert [r["target_uuid"] for r in created] == (
        [second] if case == "partial" else [first, second]
    )
    assert all(r["is_test"] and r["status"] == "PENDING_APPROVAL" for r in created)
    assert len({r["idempotency_key"] for r in created}) == len(created)
    for k, v in followups.pending_email(U, second, copy).items():
        assert created[-1][k] == v


def test_openapi_responses():
    import json
    from pathlib import Path

    spec = client.get("/openapi.json").json()
    snapshot = Path(__file__).resolve().parents[2] / "contracts/openapi.json"
    assert spec == json.loads(snapshot.read_text(encoding="utf-8"))
    for path, methods in spec["paths"].items():
        for operation in methods.values():
            responses = operation["responses"]
            for code, response in responses.items():
                if code.startswith("2"):
                    schema = response["content"]["application/json"]["schema"]
                    assert (
                        schema.get("$ref")
                        or schema.get("anyOf")
                        or schema.get("items", {}).get("$ref")
                    ), path
            if path.startswith("/api/"):
                assert (
                    responses["422"]["content"]["application/json"]["schema"]["$ref"]
                    == "#/components/schemas/Error"
                )


def test_response_filtering_and_failure_privacy(owner):
    owner.one = Mock(
        return_value={
            **LEAD,
            "email": "learner@skillforge.example",
            "internal": "private",
        }
    )
    response = client.get(f"/api/v1/leads/{L}")
    assert response.status_code == 200 and "internal" not in response.json()
    assert response.json()["total_visits"] is None
    owner.one.return_value = {**LEAD, "status": "private-invalid-value"}
    failure = client.get(f"/api/v1/leads/{L}")
    assert failure.status_code == 500 and failure.json() == {
        "detail": "Invalid service response"
    }
    assert "private-invalid-value" not in failure.text


def test_import_response_variants(owner):
    owner.rows = Mock(return_value=[])
    owner.insert = lambda table, data: data
    owner.audit = Mock()
    payload = {"csv_text": "name,total_visits\nA,\nB,-1"}
    preview = client.post("/api/v1/leads/import/preview", json=payload).json()
    assert preview["accepted"][0]["total_visits"] is None
    assert "marketing_consent" not in preview["accepted"][0]
    confirmation = client.post("/api/v1/leads/import/confirm", json=payload).json()
    assert confirmation == {"inserted": 1, "skipped": preview["issues"]}


def test_prediction_history_numeric_types(owner):
    row = {
        **RECORD,
        "prediction_uuid": P,
        "lead_uuid": L,
        "scored_at": STAMP,
        "prediction_mode": "VALIDATION_ERROR",
        "provenance": {},
        "feature_snapshot": {},
        "error_message": "Unsupported input",
    }
    owner.rows = Mock(
        return_value=[
            row,
            {
                **row,
                "prediction_mode": "MODEL",
                "model_version": "fixture",
                "feature_snapshot": {"total_visits": Decimal("1.5")},
                "conversion_probability": Decimal("0.3"),
                "feature_contributions": {"total_visits": Decimal("0.25")},
                "explanation_scale": "log_odds",
                "error_message": None,
            },
        ]
    )
    history = client.get(f"/api/v1/predictions/{L}/history").json()
    assert history[0]["conversion_probability"] is None
    assert history[1]["feature_snapshot"]["total_visits"] == 1.5
    assert history[1]["feature_contributions"]["total_visits"] == 0.25
    assert history[1]["conversion_probability"] == 0.3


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
        return [LEAD]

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
        return [{**LEAD, **writes[0]}]

    monkeypatch.setattr(database, "call", save)
    assert client.post("/api/v1/leads", json={"business_uuid": U}).status_code == 422
    assert (
        client.post("/api/v1/leads", json={"marketing_consent": True}).status_code
        == 422
    )
    assert client.post("/api/v1/leads", json={"total_visits": 1.5}).status_code == 201
    assert writes[0] == {"total_visits": 1.5, "business_uuid": B}
    assert writes[1]["actor_uuid"] == U


def test_missing_engine(owner, monkeypatch):
    monkeypatch.setitem(app.state._state, "predictor", None)
    owner.one = lambda *a, **kw: crm.Features().model_dump()
    assert client.post(f"/api/v1/predictions/{L}/score").status_code == 503


def test_prediction_adapter(owner, monkeypatch):
    owner.one = lambda *a, **kw: crm.Features(total_visits=1.5).model_dump()
    owner.insert = lambda table, row: {
        **RECORD,
        **row,
        "prediction_uuid": P,
        "scored_at": STAMP,
    }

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

    monkeypatch.setitem(app.state._state, "predictor", engine)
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

    def fake_generate(db, instruction, context, schema):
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
    with pytest.raises(RuntimeError):
        scheduler.serve(UUID(B), Event())


@pytest.fixture
def test_mail(monkeypatch):
    monkeypatch.setattr(settings, "scheduler_enabled", True)
    monkeypatch.setattr(settings, "email_test_mode", True)
    monkeypatch.setattr(settings, "email_from", "demo@example.com")
    monkeypatch.setattr(settings, "test_email_recipient", "test@example.com")
    monkeypatch.setattr(settings, "resend_api_key", SecretStr("fake"))


def test_poll_recovery_and_pagination(test_mail, monkeypatch, caplog):
    jobs = [
        {"business_uuid": B, "followup_uuid": uid, "scheduled_at": STAMP}
        for uid in (L, U, P)
    ]
    fetch = Mock(side_effect=[HTTPException(502, "private"), jobs[:2], jobs[2:]])
    monkeypatch.setattr(followups, "call", fetch)
    monkeypatch.setattr(followups, "BATCH_SIZE", 2)
    process = Mock(side_effect=[HTTPException(409, "private"), "SKIPPED", "SENT"])
    monkeypatch.setattr(followups, "process_job", process)
    stop = Mock()
    stop.is_set.side_effect = lambda: stop.wait.call_count == 3
    scheduler.serve(UUID(B), stop)
    assert process.call_count == 3 and "private" not in caplog.text
    filters = fetch.call_args.kwargs["params"]
    assert (
        filters["business_uuid"] == "eq." + B
        and "followup_uuid.gt." + U in filters["or"]
    )
    assert filters["approved_by"] == filters["approved_at"] == "not.is.null"
    assert filters["is_test"] == "eq.true" and filters["channel"] == "eq.EMAIL"
    assert filters["status"] == "eq.SCHEDULED" and filters["scheduled_at"].startswith(
        "lte."
    )


def test_competing_workers_send_once(test_mail, owner, monkeypatch):
    row = {
        **MESSAGE,
        "target_uuid": None,
        "status": "SCHEDULED",
        "approved_by": U,
        "approved_at": STAMP,
        "subject": "Demo",
    }
    job = row.copy()
    lock = Lock()

    def update(table, data, **filters):
        with lock:
            if filters["status"] != "eq." + row["status"]:
                raise HTTPException(409, "Claim lost")
            if data["status"] == "SENDING":
                assert filters["updated_at"] == "eq." + job["updated_at"]
            row.update(data)
            return row.copy()

    owner.update = update
    owner.rows = Mock(return_value=[])
    owner.one = Mock(
        return_value={"marketing_consent": True, "status": "NEW", "product_uuid": None}
    )
    provider = Mock(
        return_value=httpx.Response(
            200,
            json={"id": "test-only"},
            request=httpx.Request("POST", "https://example.com"),
        )
    )
    monkeypatch.setattr(httpx, "post", provider)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: followups.dispatch(owner, job), range(2)))
    assert results.count(None) == 1 and row["status"] == "SENT" and row["attempts"] == 1
    provider.assert_called_once()


def test_summary_scope_and_review(owner):
    owner.rows = Mock(
        return_value=[
            {
                "status": "SENDING",
                "followup_uuid": L,
                "claimed_at": STAMP,
                "failure_reason": "unknown",
            },
            {"status": "FAILED"},
        ]
    )
    path = "/api/v1/followups/queue-summary"
    owner.role = "EDITOR"
    assert client.get(path).status_code == 403
    owner.rows.assert_not_called()
    owner.role = "OWNER"
    result = client.get(path).json()
    assert result["review_required"] == [L] and result["failed"] == 1
    assert result["next_scheduled_at"] is None and result["due"] == 0


def test_invalid_dispatch_configuration(test_mail, monkeypatch):
    monkeypatch.setattr(settings, "email_test_mode", False)
    with pytest.raises(RuntimeError):
        scheduler.serve(UUID(B), Event())
    monkeypatch.setattr(settings, "email_test_mode", True)
    monkeypatch.setattr(
        settings, "test_email_recipient", "one@example.com,two@example.com"
    )
    with pytest.raises(RuntimeError):
        scheduler.serve(UUID(B), Event())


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
    save.side_effect = HTTPException(409, "Audit conflict")
    with pytest.raises(HTTPException, match="Audit conflict"):
        followups.run_due(business_uuid=B, followup_uuid=L)


@pytest.mark.parametrize(
    "scenario,status",
    [
        ("optout", "CANCELLED"),
        ("cooldown", "CANCELLED"),
        ("timeout", "SENDING"),
        ("accepted", "SENT"),
        ("rejected", "FAILED"),
        ("consent_renewed", "CANCELLED"),
        ("preflight_error", "FAILED"),
        ("provider_conflict", "SENDING"),
        ("claim_lost", None),
        ("revoked_owner", "CANCELLED"),
        ("late_optout", "CANCELLED"),
        ("approval_missing", "CANCELLED"),
    ],
)
def test_dispatch(scenario, status, owner, monkeypatch):
    row = {
        "followup_uuid": L,
        "lead_uuid": L,
        "attempts": 0,
        "updated_at": "2026-12-14T00:00:00Z",
        "approved_by": U,
        "approved_at": "2026-12-14T00:00:00Z",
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
            if scenario == "claim_lost":
                raise HTTPException(409, "Already claimed")
        row.update(data)
        return row

    owner.update = update
    owner.rows = lambda *a, **kw: [{}] if scenario == "cooldown" else []
    owner.one = lambda *a, **kw: {
        "marketing_consent": scenario != "optout",
        "consent_updated_at": "2026-12-15T00:00:00Z"
        if scenario == "consent_renewed"
        else "2026-12-01T00:00:00Z",
        "status": "NEW",
        "product_uuid": None,
    }
    if scenario == "preflight_error":
        owner.one = Mock(side_effect=HTTPException(502, "unavailable"))
    if scenario == "revoked_owner":
        owner.one = Mock(side_effect=HTTPException(404, "Owner membership revoked"))
    if scenario == "approval_missing":
        row["approved_at"] = None
    if scenario == "late_optout":
        owner.one = Mock(side_effect=[{}, owner.one(), {"marketing_consent": False}])

    def send(url, **kwargs):
        assert kwargs["json"]["to"] == ["test@example.com"]
        assert kwargs["headers"]["Idempotency-Key"] == L
        if scenario == "timeout":
            raise httpx.ReadTimeout("timeout")
        assert scenario in ("accepted", "rejected", "provider_conflict")
        return httpx.Response(
            {"accepted": 200, "rejected": 422, "provider_conflict": 409}[scenario],
            json={"id": "fixture"},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx, "post", send)
    monkeypatch.setattr(settings, "email_from", "demo@example.com")
    monkeypatch.setattr(settings, "test_email_recipient", "test@example.com")
    monkeypatch.setattr(settings, "resend_api_key", SecretStr("fake"))
    monkeypatch.setattr(settings, "scheduler_enabled", True)
    monkeypatch.setattr(settings, "email_test_mode", True)
    result = followups.dispatch(owner, row)
    if scenario == "claim_lost":
        assert result is None
    else:
        assert result["status"] == status


@pytest.mark.parametrize(
    "case,expected",
    [
        ("valid", 200),
        ("budget", 422),
        ("foreign", 422),
        ("stale", 409),
        ("incomplete", 409),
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
    if case == "incomplete":
        prediction["feature_snapshot"].pop("lead_origin")
    owner.one = lambda *a, **kw: {
        "budget": "20",
        "status": "DRAFT",
        "updated_at": "initial",
    }
    owner.rows = lambda table, **kw: {
        "products": [{"product_uuid": P, "contribution_margin": 100}],
        "leads": [dict(features, lead_uuid=L, product_uuid=P)],
        "lead_predictions": [prediction],
    }[table]
    owner.update = Mock(
        side_effect=lambda table, data, **kw: dict(data, updated_at="claimed")
    )
    owner.insert = lambda table, data: [{**RECORD, **r, "target_uuid": U} for r in data]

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

    monkeypatch.setitem(app.state._state, "optimiser", engine)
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
    owner.update = Mock(return_value={**MESSAGE, "status": "APPROVED"})
    owner.audit = Mock()
    path = f"/api/v1/followups/{L}/approve"
    assert client.post(path).status_code == 422
    params = {"reviewed_at": "2026-12-14T00:00:00Z"}
    owner.role = "EDITOR"
    assert client.post(path, params=params).status_code == 403
    owner.role = "OWNER"
    assert client.post(path, params=params).status_code == 200
    assert owner.update.call_args.kwargs["updated_at"].startswith("eq.2026-12-14")


def test_partial_edits(owner):
    def update(table, data, **kw):
        row = {**MUTABLE, "name": "Demo", "currency": "INR"}
        if table == "products":
            row.update(
                product_uuid=P,
                price=100,
                variable_cost=50,
                contribution_margin=50,
                cost_basis="ESTIMATED",
                is_active=True,
            )
        return {**row, **data}

    owner.update = Mock(side_effect=update)
    path = f"/api/v1/products/{P}"
    for change in [{"price": "99.90"}, {"is_active": False}, {"description": None}]:
        result = client.patch(path, json=change).json()
        assert owner.update.call_args.args[1] == change
        key = next(iter(change))
        assert result[key] == (99.90 if key == "price" else change[key])
    for change in [{"price": None}, {"name": " "}, {"business_uuid": B}]:
        assert client.patch(path, json=change).status_code == 422
    assert client.post("/api/v1/products", json={"name": "Demo"}).status_code == 422
    profile = {"brand_voice": "Friendly"}
    assert (
        client.patch("/api/v1/businesses/current", json=profile).json()["brand_voice"]
        == "Friendly"
    )


def test_batch_checks_scope_before_scoring(owner, monkeypatch):
    owner.rows = Mock(return_value=[dict(crm.Features().model_dump(), lead_uuid=L)])
    engine = Mock()
    monkeypatch.setitem(app.state._state, "predictor", engine)
    res = client.post("/api/v1/predictions/batch", json={"lead_uuids": [L, L, U]})
    assert res.status_code == 404
    engine.assert_not_called()
    owner.rows.assert_called_once()
    assert owner.rows.call_args.kwargs["lead_uuid"] == f"in.({L},{U})"


def test_edit_and_recheck_scheduled_copy(owner):
    post = {
        "product_uuid": P,
        "campaign_uuid": None,
        "title": "Demo",
        "content": "999 INR",
        "quality_report": {"flags": []},
        "updated_at": "2026-12-14T00:00:00Z",
    }
    owner.one = lambda table, **kw: (
        post if table == "content_posts" else {"price": 9999}
    )
    owner.update = Mock(
        side_effect=lambda table, data, **kw: {
            **MUTABLE,
            **data,
            "post_uuid": P,
            "platform": "LinkedIn",
            "content_type": "Post",
            "source_references": [],
        }
    )
    owner.audit = Mock()
    path = f"/api/v1/content/{P}"
    assert (
        client.post(
            path + "/schedule", params={"at": "2099-01-01T00:00:00Z"}
        ).status_code
        == 409
    )
    owner.update.assert_not_called()
    result = client.patch(
        path,
        params={"reviewed_at": post["updated_at"]},
        json={"title": "Demo", "content": "9,999 rupees"},
    ).json()
    assert result["status"] == "DRAFT" and result["scheduled_at"] is None
    assert result["quality_report"]["flags"] == []
    assert "updated_at" in owner.update.call_args.kwargs


def test_unallocated_copy_blocked(owner):
    owner.one = Mock(return_value={"status": "APPROVED"})
    owner.rows = Mock(return_value=[])
    with pytest.raises(HTTPException) as exc:
        marketing.allocated_campaign(owner, B, P)
    assert exc.value.status_code == 409
    assert owner.rows.call_args.kwargs["product_uuid"] == "eq." + P


@pytest.mark.parametrize("period,count", [("30d", 30), ("6m", 6), ("12m", 12)])
def test_dashboard_comparison(owner, monkeypatch, period, count):
    from datetime import datetime

    from app import dashboard

    clock = Mock(wraps=datetime)
    clock.now.return_value = datetime.fromisoformat("2026-01-01T12:00:00Z")
    monkeypatch.setattr(dashboard, "datetime", clock)
    owner.one = lambda *a, **kw: {"currency": "INR"}

    def rows(table, **filters):
        if table == "leads":
            return [
                {"status": "NEW", "lead_source": None},
                {"status": "LOST", "lead_source": "Google"},
            ]
        assert filters["origin"] == "eq.DEMO"

        def event(at, kind, amount=None):
            return {
                "occurred_at": at,
                "target_uuid": P,
                "event_kind": kind,
                "amount": amount,
            }

        return [
            event("2026-01-01T00:00:00Z", "CONTACTED"),
            event("2026-01-01T01:00:00Z", "CONVERTED", "25.50"),
            event("2026-01-01T01:00:00Z", "COST", "10.00"),
            event("2026-01-01T13:00:00Z", "CONVERTED", "100.00"),
            event(filters["occurred_at"][4:], "CONVERTED", "3.25"),
        ]

    owner.rows = rows
    data = client.get(f"/api/v1/analytics/dashboard?period={period}&origin=DEMO").json()
    assert len(data["revenue_series"]) == count
    assert data["revenue_series"][0]["previous"] == "3.25"
    assert data["revenue_series"][-1]["revenue"] == "25.50"
    assert data["current"]["conversion_rate"] == 1
    assert Decimal(data["current"]["revenue_to_spend"]) == Decimal("2.55")
    assert data["previous"]["revenue_to_spend"] is None
    assert data["active_leads"] == 1 and data["sources"][0]["share_percent"] == 50


def test_dashboard_empty(owner):
    owner.rows = Mock(return_value=[])
    owner.one = Mock(return_value={"currency": "INR"})
    response = client.get("/api/v1/analytics/dashboard").json()
    assert owner.rows.call_args_list[0].kwargs["origin"] == "eq.OBSERVED"
    assert response["sources"] == []
    assert response["current"]["recorded_revenue"] is None
    assert response["current"]["conversion_rate"] is None
    assert client.get("/api/v1/analytics/dashboard?period=7d").status_code == 422


def test_demo_reports_reconcile(owner):
    data = demo.fixtures()

    def rows(table, **kw):
        if table in ("campaign_events", "interactions"):
            return [r for r in data[table] if "eq." + r["origin"] == kw["origin"]]
        return data[table]

    owner.rows = rows
    reports = client.get("/api/v1/analytics/campaigns?origin=DEMO").json()
    overview = client.get("/api/v1/analytics/overview?origin=DEMO").json()
    assert len(reports) == 6
    assert sum(r["outcomes"]["contacted"] for r in reports) == 428
    assert sum(r["outcomes"]["converted_among_contacted"] for r in reports) == 43
    assert sum(
        Decimal(r["outcomes"]["recorded_revenue"] or 0) for r in reports
    ) == Decimal(overview["outcomes"]["recorded_revenue"])
    assert sum(overview["interactions_by_kind"].values()) == len(data["interactions"])
    assert all(r["estimated_cost"] is None for r in reports if not r["targets"])
    assert all(
        r["outcomes"]["recorded_cost"] is None
        for r in client.get("/api/v1/analytics/campaigns").json()
    )
