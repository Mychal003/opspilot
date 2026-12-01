import json
from pathlib import Path

from app.alerts import MerakiAlert, PRTGAlert, meraki_to_ticket, prtg_to_ticket
from app.models import Source

SAMPLES = Path(__file__).resolve().parent.parent / "data" / "alerts"


def test_meraki_webhook_to_ticket():
    alert = MerakiAlert(**json.loads((SAMPLES / "meraki_ap_down.json").read_text()))
    t = meraki_to_ticket(alert)
    assert t.source == Source.ALERT and t.host == "ap-wro-2f-04"
    assert "APs went down" in t.subject and "Wroclaw Office" in t.body


def test_prtg_notification_to_ticket():
    alert = PRTGAlert(**json.loads((SAMPLES / "prtg_http_down.json").read_text()))
    t = prtg_to_ticket(alert)
    assert t.source == Source.ALERT and t.host == "wms.corp.example"
    assert t.subject == "[PRTG] DOWN: HTTP on srv-wms01"
    assert " " not in t.id
