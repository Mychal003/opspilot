"""Data models shared by the API, the triage graph and the evaluation script."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, Field, field_validator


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


MAX_SUBJECT_CHARS = 300
MAX_BODY_CHARS = 8000  # long e-mail threads are truncated, not rejected: never lose a ticket
# Ticket ids are stored as the Dataverse primary column (100 characters by default). An e-mail
# internetMessageId can be longer, so long ids are shortened instead of rejected.
MAX_ID_CHARS = 100
_ID_HASH_CHARS = 16


def shorten_id(value: str) -> str:
    """Return `value` unchanged if it fits, else a readable prefix plus a hash of the full value.

    Deterministic, so a retried request maps to the same id, and the hash keeps two long ids
    with a common prefix distinct.
    """
    if len(value) <= MAX_ID_CHARS:
        return value
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:_ID_HASH_CHARS]
    return f"{value[:MAX_ID_CHARS - _ID_HASH_CHARS - 1]}~{digest}"


class Ticket(BaseModel):
    id: str = Field(description=f"Shortened with a hash above {MAX_ID_CHARS} chars")
    source: Source = Source.EMAIL
    subject: str
    body: str
    reporter: str | None = Field(default=None, max_length=300)
    host: str | None = Field(default=None, max_length=253,
                             description="Affected host, if already known (alerts)")
    port: int | None = Field(default=None, ge=1, le=65535)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("id")
    @classmethod
    def _shorten_id(cls, value: str) -> str:
        return shorten_id(value)

    @field_validator("subject")
    @classmethod
    def _truncate_subject(cls, value: str) -> str:
        return value[:MAX_SUBJECT_CHARS]

    @field_validator("body")
    @classmethod
    def _truncate_body(cls, value: str) -> str:
        if len(value) <= MAX_BODY_CHARS:
            return value
        return value[:MAX_BODY_CHARS] + "\n[... truncated by OpsPilot ...]"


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
