"""Deterministic SkillForge fixtures. No network calls or real customer data."""

import csv
import hashlib
import json
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from random import Random
from uuid import NAMESPACE_URL, uuid5

from .config import ROOT

COURSES = [
    ("Python & Data Analytics", 9999, 4999),
    ("AI/ML Professional", 24999, 12999),
    ("Full-Stack Development", 19999, 10999),
    ("Embedded Systems & IoT", 14999, 7999),
]
ANCHOR = datetime(2026, 12, 14, 6, tzinfo=UTC)


def uid(table, n=0):
    return str(uuid5(NAMESPACE_URL, f"https://skillforge.example/{table}/{n}"))


def stamp(days):
    return (ANCHOR + timedelta(days=days)).isoformat()


def fixtures():
    rng = Random(42)
    rows = defaultdict(list)
    business = uid("business")

    def add(table, key, **data):
        record = {
            "business_uuid": business,
            key + "_uuid": uid(key, len(rows[table])),
            **data,
        }
        rows[table].append(record)
        return record[key + "_uuid"]

    add(
        "business_profiles",
        "business",
        name="SkillForge Academy",
        industry="EdTech",
        description="Fictional Indian professional education provider",
        target_audience="College students and working professionals",
        brand_voice="Professional, encouraging and informative",
        business_objective="Increase course enrollments",
        currency="INR",
    )
    for name, price, cost in COURSES:
        add(
            "products",
            "product",
            name=name,
            price=price,
            variable_cost=cost,
            cost_basis="ESTIMATED",
        )
        text = f"{name} at SkillForge Academy costs INR {price}. Ask for curriculum details."
        add(
            "knowledge_documents",
            "document",
            title=name,
            source_kind="TEXT",
            extracted_text=text,
            checksum=hashlib.sha256(text.encode()).hexdigest(),
            status="READY",
        )
    catalog = "SkillForge Academy course catalog (fictional demo)\n" + "\n".join(
        f"{name} — INR {price}" for name, price, _ in COURSES
    )
    add(
        "knowledge_documents",
        "document",
        title="SkillForge course catalog",
        source_kind="TEXT",
        extracted_text=catalog,
        checksum=hashlib.sha256(catalog.encode()).hexdigest(),
        status="READY",
    )
    for i in range(6):
        add(
            "campaigns",
            "campaign",
            name=f"Demo enrollment drive {i + 1}",
            objective="Course enquiries",
            budget=25000,
            status="COMPLETED" if i < 4 else "DRAFT",
            starts_at=stamp(-75 + i * 16),
            ends_at=stamp(-61 + i * 16),
        )
    for i in range(500):
        course = i % 4
        price = COURSES[course][1]
        converted = i % 10 == 0
        consent = i % 7 != 1
        age = 90 if i % 13 == 1 else rng.randint(2, 40)
        lid = add(
            "leads",
            "lead",
            name=f"Demo learner {i + 1:03}",
            email=f"learner{i + 1}@skillforge.example",
            product_uuid=uid("product", course),
            lead_origin="Landing Page Submission" if i % 17 else None,
            lead_source=rng.choice(
                ["Google", "Direct Traffic", "Referral Sites", None]
            ),
            total_visits=None if i % 11 == 0 else rng.randint(0, 24),
            total_time_spent_on_website=None if i % 19 == 0 else rng.randint(10, 1600),
            page_views_per_visit=None if i % 23 == 0 else round(rng.uniform(0, 7), 2),
            status="CONVERTED"
            if converted
            else rng.choice(["NEW", "CONTACTED", "QUALIFIED", "NEGOTIATION", "LOST"]),
            marketing_consent=consent,
            consent_source="Demo form" if consent else "Demo opt-out",
            consent_updated_at=stamp(-96),
            created_at=stamp(-100),
        )
        for j, kind in enumerate(
            ["VISIT", "ENQUIRY", "REQUEST_CURRICULUM" if i % 5 == 0 else "VISIT"]
        ):
            add(
                "interactions",
                "interaction",
                lead_uuid=lid,
                kind=kind,
                channel="WEB",
                direction="INBOUND",
                occurred_at=stamp(-age - 2 + j),
                origin="DEMO",
            )
        if i < 240:
            add(
                "followups",
                "followup",
                lead_uuid=lid,
                subject="Course information",
                body="Demo only. Request a course overview from SkillForge Academy.",
                status="CANCELLED"
                if not consent or converted
                else ("DRAFT" if i % 2 else "PENDING_APPROVAL"),
                scheduled_at=stamp((i % 15) - 7),
                is_test=True,
                idempotency_key=uid("send", i),
            )
        if not consent:
            continue
        campaign = (i // 4) % 4
        cid = uid("campaign", campaign)
        tid = add(
            "campaign_targets",
            "target",
            campaign_uuid=cid,
            lead_uuid=lid,
            product_uuid=uid("product", course),
            action="Demo outreach",
            channel="EMAIL",
            estimated_cost=10,
            margin_snapshot=price - COURSES[course][2],
        )
        for kind, amount in [("CONTACTED", None), ("COST", 10), ("CONVERTED", price)]:
            if kind == "CONVERTED" and not converted:
                continue
            add(
                "campaign_events",
                "event",
                campaign_uuid=cid,
                target_uuid=tid,
                event_kind=kind,
                amount=amount,
                occurred_at=stamp(-73 + 16 * campaign + (kind == "CONVERTED")),
                origin="DEMO",
                deduplication_key=f"{kind}-{i}",
            )
    for i in range(36):
        name = COURSES[i % 4][0]
        add(
            "content_posts",
            "post",
            product_uuid=uid("product", i % 4),
            campaign_uuid=uid("campaign", 4 + i % 2),
            content=f"Explore {name} with SkillForge Academy. Request a course overview.",
            platform=["LinkedIn", "Instagram", "Facebook"][i % 3],
            content_type="Post",
            scheduled_at=stamp(5 + i),
            status="DRAFT",
        )
    return rows


def render(rows):
    # Only fixed fixture keys and locally generated literals. Never use for user inputs.
    statements = [
        "-- Fictional demo only. Apply once on an empty demo workspace.",
        "begin;",
    ]
    for table, records in rows.items():
        cols = list(records[0])
        encoded = json.dumps(records, ensure_ascii=False).replace("'", "''")
        fields = ", ".join(cols)
        statements.append(
            f"insert into public.{table} ({fields}) select {fields} "
            f"from jsonb_populate_recordset(null::public.{table}, '{encoded}'::jsonb);"
        )
    return "\n".join(statements + ["commit;", ""])


if __name__ == "__main__":
    rows = fixtures()
    out = ROOT / "backend" / "generated"
    out.mkdir(exist_ok=True)
    (out / "skillforge.sql").write_text(render(rows), encoding="utf8")
    with (out / "import.csv").open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, ["name", "email", "total_visits", "lead_source"])
        writer.writeheader()
        for i in [*range(10), 2, 7]:
            writer.writerow(
                {
                    "name": f"Sample {i}",
                    "email": f"sample{i}@example.com",
                    "total_visits": i or None,
                    "lead_source": "Google",
                }
            )
    print({k: len(v) for k, v in rows.items()})
