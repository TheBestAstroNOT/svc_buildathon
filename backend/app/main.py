from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError, ResponseValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import campaigns, crm, dashboard, engine, followups, marketing, webhooks
from . import responses as out
from .config import settings

app = FastAPI(title="GrowthPilot X", version="0.1.0")
app.state.predictor = engine.predict
app.state.optimiser = engine.optimise
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Authorization", "Content-Type", "X-Business-UUID"],
    expose_headers=["Retry-After"],
)


@app.exception_handler(ResponseValidationError)
async def invalid_response(request: Request, exc: ResponseValidationError):
    return JSONResponse(status_code=500, content={"detail": "Invalid service response"})


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={
            "detail": [{"loc": list(e["loc"]), "type": e["type"]} for e in exc.errors()]
        },
    )


@app.get("/", response_model=out.Service)
def root():
    return {"service": app.title, "docs": "/docs", "health": "/health"}


@app.get("/health", response_model=out.Health)
def health():
    return {"status": "healthy", "service": app.title, "version": app.version}


app.include_router(webhooks.receiver, prefix="/api/v1")

for module in (crm, marketing, dashboard, campaigns, followups, webhooks):
    app.include_router(
        module.router,
        prefix="/api/v1",
        responses={
            code: {"model": out.Error}
            for code in (401, 403, 404, 409, 422, 500, 502, 503)
        }
        | {
            429: {
                "model": out.Error,
                "description": "Request budget exhausted or upstream provider rate limited",
                "headers": {
                    "Retry-After": {
                        "description": "Seconds before retrying when a retry time is available.",
                        "schema": {"type": "integer", "minimum": 1},
                    }
                },
            }
        },
    )
