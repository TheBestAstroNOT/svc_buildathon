"""HTTPX adapter for Supabase Auth and the Data API. Never accept caller-supplied filters."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Annotated
from uuid import UUID

import httpx
from fastapi import Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import settings
from .rate_limits import check_api

bearer = HTTPBearer(auto_error=False)


def call(method, path, *, user_token=None, params=None, data=None):
    key = (
        settings.supabase_anon_key if user_token else settings.supabase_service_role_key
    ).get_secret_value()
    if not key or not settings.supabase_url.startswith("https://"):
        raise HTTPException(503, "Configure Supabase credentials on the backend")
    headers = {"apikey": key, "Prefer": "return=representation"}
    if user_token or not key.startswith("sb_secret_"):
        headers["Authorization"] = "Bearer " + (user_token or key)
    try:
        res = httpx.request(
            method,
            settings.supabase_url.rstrip("/") + path,
            headers=headers,
            params=params,
            json=data,
            timeout=12,
        )
        if res.status_code in (401, 403) and user_token:
            raise HTTPException(401, "Invalid or expired access token")
        if res.status_code == 409:
            raise HTTPException(
                409, "Conflicting record or invalid workspace relationship"
            )
        if res.status_code == 400:
            raise HTTPException(422, "Record failed database validation")
        res.raise_for_status()
        return res.json(parse_float=Decimal)
    except (httpx.HTTPError, ValueError):
        raise HTTPException(502, "Supabase request failed") from None


def identity(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
):
    if not credentials:
        raise HTTPException(401, "Bearer token required")
    token = credentials.credentials
    user = call("GET", "/auth/v1/user", user_token=token)
    user_uuid = str(UUID(user["id"]))
    check_api(user_uuid)
    return user_uuid, token


Identity = Annotated[tuple[str, str], Depends(identity)]


@dataclass
class Workspace:
    business: str
    user: str
    role: str

    def require(self, owner=False):
        if self.role not in (("OWNER",) if owner else ("OWNER", "EDITOR")):
            raise HTTPException(403, "Insufficient workspace permissions")

    def filters(self, **filters):
        return {**filters, "business_uuid": "eq." + self.business}

    def rows(self, table, *, order="created_at.desc", limit=None, **filters):
        result = []
        while True:
            size = min(limit or 500, 500)
            page = call(
                "GET",
                "/rest/v1/" + table,
                params=self.filters(
                    **filters, order=order, limit=size, offset=len(result)
                ),
            )
            result.extend(page)
            if len(page) < size or (limit and len(result) >= limit):
                return result[:limit]

    def one(self, table, **keys):
        rows = self.rows(table, limit=1, **{k: f"eq.{v}" for k, v in keys.items()})
        if not rows:
            raise HTTPException(404, "Record not found in this workspace")
        return rows[0]

    def insert(self, table, data):
        self.require()
        many = isinstance(data, list)
        payload = [
            dict(row, business_uuid=self.business) for row in (data if many else [data])
        ]
        if not payload:
            return []
        rows = call("POST", "/rest/v1/" + table, data=payload)
        return rows if many else rows[0]

    def update(self, table, data, **filters):
        self.require()
        if not filters or not data or "business_uuid" in data:
            raise HTTPException(422, "Expected a scoped nonempty update")
        rows = call(
            "PATCH", "/rest/v1/" + table, params=self.filters(**filters), data=data
        )
        if not rows:
            raise HTTPException(409, "Missing record or concurrent change")
        return rows[0]

    def audit(self, action, table, uid):
        self.insert(
            "audit_logs",
            {
                "actor_type": "USER",
                "actor_uuid": self.user,
                "action": action,
                "entity_type": table,
                "entity_uuid": str(uid),
            },
        )


def workspace(auth: Identity, x_business_uuid: Annotated[UUID, Header()]):
    uid, token = auth
    business = str(x_business_uuid)
    rows = call(
        "GET",
        "/rest/v1/business_members",
        user_token=token,
        params={
            "business_uuid": "eq." + business,
            "user_uuid": "eq." + uid,
            "is_active": "eq.true",
            "select": "role",
        },
    )
    if not rows:
        raise HTTPException(403, "Active membership required")
    return Workspace(business, uid, rows[0]["role"])


DB = Annotated[Workspace, Depends(workspace)]
