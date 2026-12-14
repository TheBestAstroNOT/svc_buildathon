import csv
import io
import re
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    ValidationError,
    field_validator,
    with_config,
)
from rapidfuzz.fuzz import ratio
from typing_extensions import TypedDict

from . import responses as out
from .database import DB, Identity, call

router = APIRouter(tags=["CRM"])
Text = Annotated[str, Field(min_length=1, max_length=500)]
Money = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
Stage = out.Stage
Origin = out.Origin


class Input(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, allow_inf_nan=False
    )

    def data(self):
        return self.model_dump(mode="json", exclude_unset=True)


@with_config(Input.model_config)
class Business(TypedDict, total=False):
    name: Text
    description: Text | None
    industry: Text | None
    target_audience: Text | None
    brand_voice: Text | None
    business_objective: Text | None


@with_config(Input.model_config)
class ProductPatch(TypedDict, total=False):
    name: Text
    price: Money
    variable_cost: Money
    cost_basis: Literal["ESTIMATED", "ACTUAL"]
    description: Text | None
    is_active: bool


class Product(Input):
    name: Text
    price: Money
    variable_cost: Money
    cost_basis: Literal["ESTIMATED", "ACTUAL"]
    description: Text | None = None
    is_active: bool = True


class Features(Input):
    lead_origin: Text | None = None
    lead_source: Text | None = None
    total_visits: float | None = Field(None, ge=0, le=3.4028234e38)
    total_time_spent_on_website: float | None = Field(None, ge=0)
    page_views_per_visit: float | None = Field(None, ge=0)

    @field_validator(
        "total_visits",
        "total_time_spent_on_website",
        "page_views_per_visit",
        mode="before",
    )
    @classmethod
    def reject_bool(cls, v):
        if isinstance(v, bool):
            raise ValueError("Number required")  # noqa: TRY004 - Pydantic converts ValueError to a 422.
        return v


class Lead(Features):
    name: Text | None = None
    email: EmailStr | None = None
    phone: str | None = Field(None, pattern=r"^\+?[0-9 ()-]{7,24}$")
    product_uuid: UUID | None = None
    status: Stage = "NEW"
    marketing_consent: bool = False
    consent_source: Text | None = None

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value):
        if value is None:
            return None
        digits = re.sub(r"\D", "", value)
        if not 7 <= len(digits) <= 15:
            raise ValueError("Invalid phone length")
        return ("+" if value.startswith("+") else "") + digits

    def changes(self):
        data = self.data()
        if "consent_source" in data and "marketing_consent" not in data:
            raise HTTPException(422, "Specify consent decision")
        if "marketing_consent" in data:
            if self.marketing_consent and not self.consent_source:
                raise HTTPException(422, "Consent source required")
            data["consent_updated_at"] = datetime.now(UTC).isoformat()
            data["consent_source"] = self.consent_source
        return data


class Interaction(Input):
    kind: Text
    channel: Text
    direction: Literal["INBOUND", "OUTBOUND", "INTERNAL"]
    summary: Text | None = None
    origin: Origin


@router.get("/businesses", response_model=list[out.BusinessResponse])
def businesses(auth: Identity):
    return call("GET", "/rest/v1/business_profiles", user_token=auth[1])


@router.patch("/businesses/current", response_model=out.BusinessResponse)
def edit_business(body: Business, db: DB):
    db.require(owner=True)
    return db.update("business_profiles", body, business_uuid="eq." + db.business)


@router.get("/products", response_model=list[out.ProductResponse])
def products(db: DB):
    return db.rows("products", order="name,product_uuid")


@router.post("/products", status_code=201, response_model=out.ProductResponse)
def create_product(body: Product, db: DB):
    return db.insert("products", body.data())


@router.patch("/products/{uid}", response_model=out.ProductResponse)
def edit_product(uid: UUID, body: ProductPatch, db: DB):
    changes = {k: str(v) if isinstance(v, Decimal) else v for k, v in body.items()}
    return db.update("products", changes, product_uuid=f"eq.{uid}")


@router.get("/leads", response_model=out.LeadPage)
def leads(
    db: DB,
    status: Stage | None = None,
    q: str = Query("", max_length=100),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
):
    records = db.rows(
        "leads",
        order="created_at.desc,lead_uuid",
        **({"status": "eq." + status} if status else {}),
    )
    if q:
        records = [
            r
            for r in records
            if any(
                q.casefold() in (r[k] or "").casefold()
                for k in ("name", "phone", "email")
            )
        ]
    return {"total": len(records), "items": records[offset : offset + limit]}


@router.post("/leads", status_code=201, response_model=out.LeadResponse)
def create_lead(body: Lead, db: DB):
    row = db.insert("leads", body.changes())
    db.audit("CREATED", "leads", row["lead_uuid"])
    return row


@router.get("/leads/{uid}", response_model=out.LeadResponse)
def detail(uid: UUID, db: DB):
    return db.one("leads", lead_uuid=uid)


@router.patch("/leads/{uid}", response_model=out.LeadResponse)
def edit_lead(uid: UUID, body: Lead, db: DB):
    row = db.update("leads", body.changes(), lead_uuid=f"eq.{uid}")
    db.audit(
        "CONSENT_CHANGED"
        if "marketing_consent" in body.model_fields_set
        else "UPDATED",
        "leads",
        uid,
    )
    return row


@router.get("/leads/{uid}/interactions", response_model=list[out.InteractionResponse])
def history(uid: UUID, db: DB):
    return db.rows(
        "interactions", lead_uuid=f"eq.{uid}", order="occurred_at.desc,interaction_uuid"
    )


@router.post("/leads/{uid}/interactions", response_model=out.InteractionResponse)
def record(uid: UUID, body: Interaction, db: DB):
    if body.kind.upper() == "OPT_OUT" and body.origin == "OBSERVED":
        db.update(
            "leads",
            {
                "marketing_consent": False,
                "consent_source": "OPT_OUT",
                "consent_updated_at": datetime.now(UTC).isoformat(),
            },
            lead_uuid=f"eq.{uid}",
        )
        db.audit("OPT_OUT", "leads", uid)
    return db.insert("interactions", dict(body.data(), lead_uuid=str(uid)))


class Import(Input):
    csv_text: str = Field(min_length=1, max_length=1_000_000)


def contacts(row):
    return {
        x
        for x in (
            (row.get("email") or "").lower(),
            re.sub(r"\D", "", row.get("phone") or ""),
        )
        if x
    }


def preview(text, existing):
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")), strict=True)
    fields = reader.fieldnames or []
    allowed = set(Lead.model_fields) - {"marketing_consent", "consent_source"}
    if not fields or len(fields) != len(set(fields)) or set(fields) - allowed:
        raise HTTPException(
            422, "Unknown or duplicate CSV headers. Import cannot grant consent."
        )
    seen = {x for row in existing for x in contacts(row)}
    names = [(r.get("name") or "").casefold() for r in existing]
    accepted, issues = [], []
    for n, raw in enumerate(reader, 2):
        if n > 1001:
            raise HTTPException(422, "Import up to 1000 records at once")
        try:
            if (
                None in raw
                or None in raw.values()
                or not any(v.strip() for v in raw.values())
            ):
                raise ValueError
            lead = Lead.model_validate(
                {
                    k: v.strip() or None
                    for k, v in raw.items()
                    if k != "status" or v.strip()
                }
            )
        except (ValidationError, ValueError):
            issues.append({"row": n, "reason": "invalid"})
            continue
        row = lead.model_dump(
            mode="json", exclude={"marketing_consent", "consent_source"}
        )
        contact = contacts(row)
        name = (lead.name or "").casefold()
        if contact & seen:
            issues.append({"row": n, "reason": "duplicate"})
        elif name and any(ratio(name, other) >= 95 for other in names):
            issues.append({"row": n, "reason": "review similar name"})
        else:
            accepted.append(row)
            names.append(name)
            seen.update(contact)
    return {"accepted": accepted, "issues": issues}


@router.post("/leads/import/{operation}", response_model=out.Preview | out.Confirmation)
def import_csv(operation: Literal["preview", "confirm"], body: Import, db: DB):
    db.require()
    try:
        report = preview(
            body.csv_text,
            db.rows("leads", select="name,email,phone", order="lead_uuid"),
        )
    except csv.Error:
        raise HTTPException(422, "Malformed CSV") from None
    if operation == "preview":
        return report
    rows = db.insert("leads", report["accepted"])
    db.audit("CSV_IMPORT", "business_profiles", db.business)
    return {"inserted": len(rows), "skipped": report["issues"]}
