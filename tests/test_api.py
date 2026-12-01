import json
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.api as api_module

SAMPLES = Path(__file__).resolve().parent.parent / "data" / "alerts"


@pytest.fixture()
def client(pipeline, settings, monkeypatch):
    secured = replace(settings, api_key="test-key", meraki_shared_secret="meraki-secret")
    monkeypatch.setattr(api_module, "get_settings", lambda: secured)
    api_module.app.state.pipeline = pipeline
    with TestClient(api_module.app) as c:
        yield c
    del api_module.app.state.pipeline


TICKET = {"id": "API1", "subject": "Forgot my password",
          "body": "I forgot my password, please reset it", "reporter": "a@corp.example"}


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_triage_requires_api_key(client):
    assert client.post("/triage", json=TICKET).status_code == 401
    assert client.post("/triage", json=TICKET, headers={"X-API-Key": "wrong"}).status_code == 401


def test_triage(client):
    resp = client.post("/triage", json=TICKET, headers={"X-API-Key": "test-key"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["category"] == "access" and body["action"] == "auto_resolve"
    assert body["runbooks"][0]["id"] == "rb-account-lockout"


def test_prtg_webhook(client):
    payload = json.loads((SAMPLES / "prtg_http_down.json").read_text())
    resp = client.post("/alerts/prtg", json=payload, headers={"X-API-Key": "test-key"})
    assert resp.status_code == 200 and resp.json()["action"] == "escalate"


def test_meraki_webhook_checks_shared_secret(client):
    payload = json.loads((SAMPLES / "meraki_ap_down.json").read_text())
    assert client.post("/alerts/meraki", json=payload).status_code == 401
    payload["sharedSecret"] = "meraki-secret"
    resp = client.post("/alerts/meraki", json=payload)
    assert resp.status_code == 200 and resp.json()["category"] == "network"


def test_openapi_spec_is_available(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert {"/triage", "/alerts/prtg", "/alerts/meraki"} <= set(paths)
