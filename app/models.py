"""Data models shared by the API, the triage graph and the evaluation script."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, Field


class Source(str, Enum):
    EMAIL = "email"
    FORM = "form"
    ALERT = "alert"


class Category(str, Enum):
    NETWORK = "network"          # connectivity, VPN, DNS, Wi-Fi, switches
    SERVER = "server"            # servers, VMs, services, disks, processes, certificates
    ACCESS = "access"            # accounts, passwords, permissions
    APPLICATION = "application"  # end-user applications (Outlook, Teams, ERP client)
    HARDWARE = "hardware"        # printers, laptops, peripherals
    NOISE = "noise"              # spam, phishing, newsletters, not an IT request


class Priority(str, Enum):
    P1 = "P1"  # critical: business-critical service down or many users / a whole site affected
    P2 = "P2"  # high: a critical system degraded or a team blocked, no workaround
    P3 = "P3"  # medium: a single user blocked or degraded
    P4 = "P4"  # low: question, request, minor issue with a workaround


class Action(str, Enum):
    AUTO_RESOLVE = "auto_resolve"  # standard case: send self-service reply / close as transient
    ESCALATE = "escalate"          # hand over to an engineer with summary, diagnostics, runbook
    IGNORE = "ignore"              # spam / phishing / not actionable


class Ticket(BaseModel):
    id: str
    source: Source = Source.EMAIL
    subject: str
    body: str
    reporter: str | None = None
    host: str | None = Field(default=None, description="Affected host, if already known (alerts)")
    port: int | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Classification(BaseModel):
    """Structured output of the classifier (LLM or keyword baseline).

    `reasoning` is the first field on purpose: the model writes its justification before it
    commits to a category and priority.
    """

    reasoning: str = Field(default="", description="Short justification of category and priority")
    category: Category
    priority: Priority
    confidence: float = Field(ge=0.0, le=1.0, description="How sure the classifier is, 0-1")
    affected_host: str | None = Field(
        default=None, description="Hostname or IP mentioned as affected, if any"
    )
    affected_port: int | None = Field(default=None, description="TCP port mentioned, if any")
    summary: str = Field(description="One or two sentence incident summary for an engineer")


class CheckResult(BaseModel):
    check: str            # dns | ping | tcp | http | tls | allowlist
    target: str
    ok: bool
    detail: str
    latency_ms: float | None = None
    skipped: bool = False


class RunbookMatch(BaseModel):
    id: str
    title: str
    category: Category
    score: float
    self_service: bool
    est_minutes: int


class TriageResult(BaseModel):
    ticket_id: str
    category: Category
    priority: Priority
    confidence: float
    summary: str
    reasoning: str
    diagnostics: list[CheckResult] = []
    runbooks: list[RunbookMatch] = []
    action: Action
    action_reason: str
    draft_reply: str | None = Field(
        default=None, description="Reply to the user (auto_resolve) or handover note (escalate)"
    )
    est_minutes_saved: int = 0
    latency_ms: float | None = None
