"""Exercise the actual team engine. Keep all persistence and provider calls isolated."""

import json
from datetime import UTC, datetime, timedelta
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5
from zipfile import ZipFile

import httpx
import pytest
from app import database, demo, followups, marketing, scheduler
from app.config import ROOT, settings
from app.main import app
from fastapi.testclient import TestClient
from pydantic import SecretStr

pytest.importorskip("intelligence")
client = TestClient(app)
evidence = {
    "purchase_intent": "high",
    "engagement_level": "high",
    "product_suitability": "strong",
}


@pytest.fixture
def workspace(monkeypatch):
    data = demo.fixtures()
    product = data["products"][0]
    product.update(
        is_active=True, contribution_margin=product["price"] - product["variable_cost"]
    )
    for doc in data["knowledge_documents"]:
        doc["version"] = 1
    data["products"] = [product]
    data["leads"] = [
        dict(
            r,
            marketing_consent=True,
            status="NEW",
            product_uuid=product["product_uuid"],
            lead_origin="Landing Page Submission",
            lead_source="Google",
            total_visits=3,
            total_time_spent_on_website=450,
        )
        for r in data["leads"][:3]
    ]
    for name in (
        "followups",
        "campaigns",
        "campaign_targets",
        "campaign_events",
        "interactions",
    ):
        data[name] = []
    db = database.Workspace(product["business_uuid"], str(uuid4()), "OWNER")
    data["business_members"] = [
        {"user_uuid": db.user, "role": "OWNER", "is_active": True}
    ]
    monkeypatch.setattr(settings, "verified_history_business_uuid", UUID(db.business))
    monkeypatch.setattr(settings, "ml_compatible_business_uuid", None)

    def matches(row, params):
        for k, v in params.items():
            if k in ("order", "select", "limit", "offset", "business_uuid"):
                continue
            actual = str(row.get(k))
            if v == "not.is.null" and row.get(k) is None:
                return False
            if v.startswith("lte.") and datetime.fromisoformat(
                actual
            ) > datetime.fromisoformat(v[4:]):
                return False
            if v.startswith("eq.") and actual.lower() != v[3:].lower():
                return False
            if v.startswith("in.(") and actual not in v[4:-1].split(","):
                return False
            if v.startswith("not.in.(") and actual in v[8:-1].split(","):
                return False
        return True

    keys = {
        "lead_predictions": "prediction_uuid",
        "campaigns": "campaign_uuid",
        "campaign_targets": "target_uuid",
        "followups": "followup_uuid",
        "campaign_events": "event_uuid",
    }

    def call(method, path, params=None, data=None):
        table = path.split("/")[-1]
        if method == "POST":
            for row in data:
                assert row["business_uuid"] == db.business
                row[keys.get(table, "audit_uuid")] = str(uuid4())
                row["created_at"] = datetime.now(UTC).isoformat()
                if table == "lead_predictions":
                    row["scored_at"] = row["created_at"]
                if table == "campaign_events":
                    row["occurred_at"] = row["created_at"]
                if table == "followups":
                    row.update(
                        channel="EMAIL",
                        attempts=0,
                        idempotency_key=str(uuid4()),
                        updated_at=datetime.now(UTC).isoformat(),
                    )
                if table == "campaigns":
                    row["status"] = "DRAFT"
                    row["updated_at"] = datetime.now(UTC).isoformat()
            tables[table].extend(data)
            return data
        assert params["business_uuid"] == "eq." + db.business
        rows = [r for r in tables[table] if matches(r, params)]
        if method == "PATCH":
            for r in rows:
                r.update(data)
                if table == "campaigns":
                    r["updated_at"] = datetime.now(UTC).isoformat()
        return rows

    tables = data

    def blocked(*args, **kwargs):
        raise AssertionError("Unexpected network request")

    monkeypatch.setattr(database, "call", call)
    monkeypatch.setattr(followups, "call", call)
    monkeypatch.setattr(httpx, "request", blocked)
    monkeypatch.setattr(httpx, "post", blocked)
    app.dependency_overrides[database.workspace] = lambda: db
    yield db, data, [r["lead_uuid"] for r in data["leads"]]
    app.dependency_overrides.clear()


def post(path, **kwargs):
    r = client.post("/api/v1/" + path, **kwargs)
    assert r.is_success, r.text
    return r.json()


@pytest.mark.parametrize("predictive", [False, True])
def test_engine_flow(workspace, monkeypatch, predictive):
    db, data, ids = workspace
    if predictive:
        from intelligence.config import MODEL_DIR

        if not (MODEL_DIR / "calibration_metadata.json").exists():
            pytest.skip("Trusted model not installed")
        monkeypatch.setattr(settings, "ml_compatible_business_uuid", UUID(db.business))
        data["leads"][2]["lead_source"] = None
    scores = post(
        "predictions/batch",
        json={"lead_uuids": ids, "evidence": {u: evidence for u in ids[:2]}},
    )
    for row in scores[2:] if predictive else scores:
        assert row["prediction_mode"] == "HEURISTIC"
        assert (
            row["conversion_probability"] is None
            and row["feature_contributions"] is None
        )
    assert scores[-1]["segment"] == "cold_start"
    if predictive:
        for row in scores[:2]:
            assert row["prediction_mode"] == "MODEL"
            assert 0 <= row["conversion_probability"] <= 1
            assert row["explanation_scale"] == "log_odds"
            assert len(row["feature_contributions"]) == 5
            explanation = row["provenance"]["explanation"]
            assert explanation["base_value"] + sum(
                v["contribution"] for v in row["feature_contributions"]
            ) == pytest.approx(explanation["raw_model_output"])
    else:
        assert scores[0]["segment"] == "high_priority"
    assert scores[0]["recommended_action"]["execution_status"] == "approval_required"
    campaign = post(
        "campaigns",
        json={"name": "Test", "objective": "Course enquiries", "budget": "10.00"},
    )
    path = "campaigns/" + campaign["campaign_uuid"]
    targets = post(path + "/optimise")
    assert len(targets) == 2 and {t["lead_uuid"] for t in targets} == set(ids[:2])
    assert all(t["action"] == "send_email" for t in targets)
    plan = data["campaigns"][0]
    assert plan["risk_summary"]["marketing_cost_inr"] == 10
    assert plan["assumptions"]["solver_status"] == "OPTIMAL"
    assert data["campaign_events"] == []
    post(path + "/approve")

    def generate(db, instruction, context, schema):
        assert (
            context["excerpts"] and context["campaign_objective"] == "Course enquiries"
        )
        return schema(title="Course information", content="Reply to request details.")

    monkeypatch.setattr(marketing, "generate", generate)
    batch = {"target_uuids": [t["target_uuid"] for t in targets]}
    drafts = post(path + "/draft-followups", json=batch)["created"]
    assert len(drafts) == 2 and drafts[0]["status"] == "PENDING_APPROVAL"
    assert not post(path + "/draft-followups", json=batch)["created"]
    job = drafts[0]
    route = "followups/" + job["followup_uuid"]
    data["campaign_events"].append(
        {
            "event_kind": "CONTACTED",
            "target_uuid": job["target_uuid"],
            "followup_uuid": None,
            "occurred_at": datetime.now(UTC).isoformat(),
        }
    )
    denied = client.post(
        "/api/v1/" + route + "/approve", params={"reviewed_at": job["updated_at"]}
    )
    assert denied.status_code == 409
    assert data["followups"][0]["status"] == "PENDING_APPROVAL"
    data["campaign_events"].clear()
    post(route + "/approve", params={"reviewed_at": job["updated_at"]})
    post(
        route + "/schedule",
        params={"at": (datetime.now(UTC) + timedelta(days=1)).isoformat()},
    )
    record = data["followups"][0]
    monkeypatch.setattr(settings, "scheduler_enabled", True)
    monkeypatch.setattr(settings, "email_test_mode", True)
    monkeypatch.setattr(settings, "email_from", "sender@example.com")
    monkeypatch.setattr(settings, "test_email_recipient", "test@example.com")
    monkeypatch.setattr(settings, "resend_api_key", SecretStr("fixture"))

    def provider(url, **kwargs):
        assert kwargs["json"]["to"] == ["test@example.com"]
        return httpx.Response(
            200, json={"id": "mock-only"}, request=httpx.Request("POST", url)
        )

    monkeypatch.setattr(httpx, "post", provider)
    from unittest.mock import Mock

    def poll_once():
        stop = Mock()
        stop.is_set.side_effect = lambda: stop.wait.called
        scheduler.serve(UUID(db.business), stop)
        stop.wait.assert_called_once_with(settings.scheduler_poll_seconds)

    poll_once()
    assert record["status"] == "SCHEDULED"
    record["scheduled_at"] = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()
    assert client.get("/api/v1/followups/queue-summary").json()["due"] == 1
    poll_once()
    poll_once()
    assert record["status"] == "SENT" and record["attempts"] == 1
    assert (
        len(data["interactions"]) == 1 and data["interactions"][0]["origin"] == "TEST"
    )
    assert data["audit_logs"][-1]["action"] == "DISPATCH_SENT"
    assert (
        client.get("/api/v1/" + path + "/performance").json()["outcomes"][
            "recorded_revenue"
        ]
        is None
    )
    post(
        path + "/events",
        json={
            "target_uuid": targets[0]["target_uuid"],
            "origin": "DEMO",
            "event_kind": "CONTACTED",
            "deduplication_key": "test-contact",
        },
    )
    assert (
        client.get("/api/v1/" + path + "/performance?origin=DEMO").json()["outcomes"][
            "contacted"
        ]
        == 1
    )
    assert (
        client.get("/api/v1/" + path + "/performance").json()["outcomes"]["contacted"]
        == 0
    )


@pytest.mark.parametrize(
    "failure", ["before_insert", "lost_response", "conflicting_target"]
)
def test_resume_allocation(workspace, monkeypatch, failure):
    db, data, ids = workspace
    post(f"predictions/{ids[0]}/score", json=evidence)
    campaign = post(
        "campaigns", json={"name": "Retry", "objective": "Enquiries", "budget": "5"}
    )
    path = "campaigns/" + campaign["campaign_uuid"]
    insert = db.insert

    def interrupted(table, rows):
        from fastapi import HTTPException

        assert table == "campaign_targets"
        if failure != "before_insert":
            insert(table, rows)
        raise HTTPException(502, "Interrupted")

    db.insert = interrupted
    assert client.post("/api/v1/" + path + "/optimise").status_code == 502
    saved = data["campaigns"][0]
    assert saved["status"] == "DRAFT"
    assert client.post("/api/v1/" + path + "/approve").status_code == 409
    db.insert = insert
    monkeypatch.setitem(app.state._state, "optimiser", None)
    if failure == "conflicting_target":
        data["campaign_targets"][0] = dict(
            data["campaign_targets"][0], estimated_cost="1"
        )
        assert client.post("/api/v1/" + path + "/optimise").status_code == 409
        assert saved["status"] == "DRAFT"
        return
    result = post(path + "/optimise")
    assert len(result) == 1 and saved["status"] == "PLANNED"
    assert "_pending_allocation_v1" not in saved["assumptions"]
    assert post(path + "/optimise") == result
    assert len(data["campaign_targets"]) == 1


def test_policy_blocks_unverified_and_recent_contacts(workspace, monkeypatch):
    _, data, ids = workspace
    path = f"predictions/{ids[0]}/score"
    data["interactions"].append(
        {
            "lead_uuid": ids[0],
            "direction": "OUTBOUND",
            "kind": "send_email",
            "interaction_uuid": str(uuid4()),
            "followup_uuid": None,
            "occurred_at": datetime.now(UTC).isoformat(),
        }
    )
    assert not post(path, json=evidence)["recommended_action"][
        "eligible_marketing_actions"
    ]
    data["interactions"].clear()
    monkeypatch.setattr(settings, "verified_history_business_uuid", None)
    assert not post(path, json=evidence)["recommended_action"][
        "eligible_marketing_actions"
    ]


def test_unavailable_model(workspace, monkeypatch, tmp_path):
    from intelligence import predictor

    db, data, ids = workspace
    monkeypatch.setattr(settings, "ml_compatible_business_uuid", UUID(db.business))
    monkeypatch.setattr(predictor, "MODEL_DIR", tmp_path)
    predictor.load_model.cache_clear()
    assert client.post(f"/api/v1/predictions/{ids[0]}/score").status_code == 503
    assert not data["lead_predictions"]


def test_handoff_reference_scores(workspace, monkeypatch):
    """Replay the separate, fictional v1 handoff without writing to Supabase."""
    archive = ROOT / "backend/generated/intelligence-v1.zip"
    if not archive.is_file():
        pytest.skip("Optional handoff reference data unavailable")
    db, data, _ = workspace
    with ZipFile(archive) as package:
        leads = json.loads(package.read("datasets/demo/skillforge_leads.json"))["leads"]
        reference = json.loads(
            package.read("artifacts/integration/hybrid_scoring_results.json")
        )["results"]
    expected = {r["lead_id"]: r for r in reference}
    assert len(leads) == len(expected) == 500
    by_id = {str(uuid5(NAMESPACE_URL, r["lead_id"])): r for r in leads}
    data["leads"] = [
        {
            **r["ml_features"],
            "lead_uuid": uid,
            "product_uuid": data["products"][0]["product_uuid"],
            "marketing_consent": r["email_consent"],
            "status": {
                "prospect": "NEW",
                "converted": "CONVERTED",
                "closed_lost": "LOST",
            }[r["lifecycle_status"]],
        }
        for uid, r in by_id.items()
    ]
    checked = 0
    for compatible in (True, False):
        monkeypatch.setattr(
            settings,
            "ml_compatible_business_uuid",
            UUID(db.business) if compatible else None,
        )
        ids = [
            uid
            for uid, r in by_id.items()
            if r["ml_context_compatible"] == compatible
            and r["lifecycle_status"] == "prospect"
        ]
        for start in range(0, len(ids), 100):
            batch = ids[start : start + 100]
            scores = post(
                "predictions/batch",
                json={
                    "lead_uuids": batch,
                    "evidence": {
                        uid: by_id[uid]["heuristic_features"] for uid in batch
                    },
                },
            )
            assert len(scores) == len(batch)
            for score in scores:
                ref = expected[by_id[score["lead_uuid"]]["lead_id"]]
                assert score["priority_category"] == ref["priority"]
                assert score["priority_score"] == pytest.approx(
                    ref["priority_score"], abs=1e-8
                )
                if ref["prediction_mode"] == "predictive_ml":
                    assert score["prediction_mode"] == "MODEL"
                    assert score["conversion_probability"] == pytest.approx(
                        ref["conversion_probability"], abs=1e-10
                    )
                else:
                    assert (
                        score["prediction_mode"] == "HEURISTIC"
                        and score["conversion_probability"] is None
                    )
                checked += 1
    for uid, row in by_id.items():
        if row["lifecycle_status"] != "prospect":
            assert expected[row["lead_id"]]["prediction_mode"] == "not_applicable"
            assert client.post(f"/api/v1/predictions/{uid}/score").status_code == 422
            checked += 1
    assert checked == 500
