"""Normalise monitoring webhooks (Meraki, PRTG) into tickets."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from app.models import Source, Ticket


class MerakiAlert(BaseModel):
    """Subset of the Meraki Dashboard webhook payload (extra fields are kept, not required)."""

    model_config = ConfigDict(extra="allow")

    alertId: str
    alertType: str
    alertLevel: str | None = None
    occurredAt: str | None = None
    organizationName: str | None = None
    networkName: str | None = None
    deviceName: str | None = None
    deviceModel: str | None = None
    deviceSerial: str | None = None
    sharedSecret: str | None = None
    alertData: dict = {}


class PRTGAlert(BaseModel):
    """Body of a PRTG 'Execute HTTP Action' notification.

    Configure the notification to POST JSON with PRTG placeholders, e.g.
    {"device": "%device", "host": "%host", "group": "%group", "sensor": "%name",
     "status": "%status", "message": "%message", "datetime": "%datetime"}
    """

    model_config = ConfigDict(extra="allow")

    device: str
    host: str | None = None
    group: str | None = None
    sensor: str
    status: str
    message: str = ""
    datetime: str | None = None


def meraki_to_ticket(alert: MerakiAlert) -> Ticket:
    device = alert.deviceName or alert.deviceSerial or "unknown device"
    body = (
        f"Meraki alert. Organization: {alert.organizationName}. Network: {alert.networkName}. "
        f"Alert: {alert.alertType}. Device: {device} ({alert.deviceModel}). "
        f"Level: {alert.alertLevel}. Occurred at: {alert.occurredAt}."
    )
    if alert.alertData:
        body += f" Details: {alert.alertData}"
    return Ticket(id=f"MERAKI-{alert.alertId}", source=Source.ALERT, reporter="meraki",
                  host=alert.deviceName, subject=f"[Meraki] {alert.alertType}: {device}", body=body)


def prtg_to_ticket(alert: PRTGAlert) -> Ticket:
    host = alert.host or alert.device
    body = (
        f"PRTG alert. Device: {alert.device} ({host}). Group: {alert.group}. "
        f"Sensor: {alert.sensor}. Status: {alert.status}. Message: {alert.message}. "
        f"Time: {alert.datetime}."
    )
    stamp = (alert.datetime or "").replace(" ", "T").replace(":", "").replace(".", "")
    return Ticket(id=f"PRTG-{alert.device}-{alert.sensor}-{stamp}".replace(" ", "_"),
                  source=Source.ALERT, reporter="prtg", host=host,
                  subject=f"[PRTG] {alert.status.upper()}: {alert.sensor} on {alert.device}",
                  body=body)
