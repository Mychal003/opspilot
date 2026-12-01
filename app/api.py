"""HTTP API called by Azure Logic Apps (or any webhook source).

Run locally:  uvicorn app.api:app --reload
Docs:         http://localhost:8000/docs   (OpenAPI spec at /openapi.json)
"""

from __future__ import annotations

import hmac
import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Request

from app.alerts import MerakiAlert, PRTGAlert, meraki_to_ticket, prtg_to_ticket
from app.config import get_settings
from app.graph import TriagePipeline, build_pipeline
from app.models import Ticket, TriageResult

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("opspilot")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    if not hasattr(app.state, "pipeline"):  # tests may inject their own pipeline
        app.state.pipeline = build_pipeline(settings)
    app.state.settings = settings
    log.info("OpsPilot ready: llm=%s retriever=%s diagnostics=%s",
             settings.llm_backend, settings.retriever, settings.diagnostics_enabled)
    yield


app = FastAPI(
    title="OpsPilot",
    version="0.1.0",
    description="AI-assisted triage for IT operations tickets and monitoring alerts.",
    lifespan=lifespan,
)


def require_api_key(request: Request, x_api_key: str | None = Header(default=None)) -> None:
    expected = request.app.state.settings.api_key
    if expected and not (x_api_key and hmac.compare_digest(x_api_key, expected)):
        raise HTTPException(status_code=401, detail="invalid or missing X-API-Key")


def pipeline(request: Request) -> TriagePipeline:
    return request.app.state.pipeline


def _run(p: TriagePipeline, ticket: Ticket) -> TriageResult:
    result = p.triage(ticket)
    log.info("triaged %s -> %s %s %s (%.0f ms)", ticket.id, result.category.value,
             result.priority.value, result.action.value, result.latency_ms or 0)
    return result


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/triage", response_model=TriageResult, dependencies=[Depends(require_api_key)])
def triage(ticket: Ticket, p: TriagePipeline = Depends(pipeline)) -> TriageResult:
    """Triage a ticket from e-mail, a form or any other source."""
    return _run(p, ticket)


@app.post("/alerts/prtg", response_model=TriageResult, dependencies=[Depends(require_api_key)])
def alert_prtg(alert: PRTGAlert, p: TriagePipeline = Depends(pipeline)) -> TriageResult:
    """Webhook target for PRTG 'Execute HTTP Action' notifications."""
    return _run(p, prtg_to_ticket(alert))


@app.post("/alerts/meraki", response_model=TriageResult)
def alert_meraki(alert: MerakiAlert, request: Request,
                 p: TriagePipeline = Depends(pipeline)) -> TriageResult:
    """Webhook target for Meraki Dashboard alerts (authenticated by the shared secret)."""
    secret = request.app.state.settings.meraki_shared_secret
    if secret and not hmac.compare_digest(alert.sharedSecret or "", secret):
        raise HTTPException(status_code=401, detail="invalid Meraki shared secret")
    return _run(p, meraki_to_ticket(alert))
