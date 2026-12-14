from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import campaigns, crm, dashboard, engine, followups, marketing
from .config import settings

app = FastAPI(title="GrowthPilot X", version="0.1.0")
app.state.predictor = engine.predict
app.state.optimiser = engine.optimise
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Authorization", "Content-Type", "X-Business-UUID"],
)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={
            "detail": [{"loc": list(e["loc"]), "type": e["type"]} for e in exc.errors()]
        },
    )


@app.get("/")
def root():
    return {"service": app.title, "docs": "/docs", "health": "/health"}


@app.get("/health")
def health():
    return {"status": "healthy", "service": app.title, "version": app.version}


for module in (crm, marketing, dashboard, campaigns, followups):
    app.include_router(module.router, prefix="/api/v1")
