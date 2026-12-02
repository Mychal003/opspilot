"""Decision policy: when is it safe to handle a ticket without an engineer?

Kept as plain, deterministic code (not inside the LLM prompt) so it is easy to audit,
unit-test and change - the LLM classifies, the policy decides.
"""

from __future__ import annotations

import re

from app.config import Settings
from app.models import (Action, Category, CheckResult, Classification, Priority, RunbookMatch,
                        Source, Ticket)

# Which diagnostic check actually re-tests what a monitoring sensor reported. An alert can only
# be closed as transient when that check ran and passed: "the host answers ping" says nothing
# about a full disk, high CPU or a down switch interface, so those alerts always escalate.
SENSOR_CHECKS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\b(ssl|tls|certificate)\b", re.I), "tls"),
    (re.compile(r"\bhttps?\b", re.I), "http"),
    (re.compile(r"\bping\b|went down|stopped reporting", re.I), "ping"),
    (re.compile(r"\bdns\b", re.I), "dns"),
    (re.compile(r"\b(tcp|port)\b", re.I), "tcp"),
]


def verifying_checks(ticket: Ticket) -> set[str]:
    """Checks that re-test the condition the alert reports (empty set = we cannot verify it)."""
    text = ticket.subject
    return {check for pattern, check in SENSOR_CHECKS if pattern.search(text)}


def transient_alert(ticket: Ticket, diagnostics: list[CheckResult]) -> bool:
    executed = [d for d in diagnostics if not d.skipped]
    needed = verifying_checks(ticket)
    return (bool(executed) and bool(needed) and all(d.ok for d in executed)
            and needed <= {d.check for d in executed})


def decide(ticket: Ticket, c: Classification, runbooks: list[RunbookMatch],
           diagnostics: list[CheckResult], settings: Settings) -> tuple[Action, str]:
    if c.category == Category.NOISE:
        return Action.IGNORE, "not an IT request (spam, phishing, newsletter or auto-reply)"

    if c.priority in (Priority.P1, Priority.P2):
        return Action.ESCALATE, f"high impact ({c.priority.value})"

    if ticket.source == Source.ALERT and transient_alert(ticket, diagnostics):
        checks = ", ".join(sorted(verifying_checks(ticket)))
        return Action.AUTO_RESOLVE, (f"transient alert: the {checks} check that re-tests the "
                                     "alerting sensor passes at triage time - closed and logged "
                                     "for trend review")
    if c.confidence < settings.min_confidence:
        return Action.ESCALATE, f"low classifier confidence ({c.confidence:.2f})"

    top = runbooks[0] if runbooks else None
    if top is None or top.score < settings.min_runbook_score:
        return Action.ESCALATE, "no matching runbook"
    if top.category != c.category:
        return Action.ESCALATE, (f"best runbook '{top.id}' is for {top.category.value}, "
                                 f"ticket classified as {c.category.value}")
    if ticket.source == Source.ALERT:
        return Action.ESCALATE, "monitoring alert requires an engineer"
    if not top.self_service:
        return Action.ESCALATE, f"runbook '{top.id}' requires an engineer"
    return Action.AUTO_RESOLVE, f"standard case covered by self-service runbook '{top.id}'"


def minutes_saved(action: Action, runbooks: list[RunbookMatch], settings: Settings) -> int:
    """Rough estimate of engineer time saved by the automation for one ticket."""
    if action == Action.IGNORE:
        return 2
    if action == Action.AUTO_RESOLVE:
        return runbooks[0].est_minutes if runbooks else settings.manual_triage_minutes
    # escalated: the engineer still works on it, but triage, diagnostics and lookup are done
    return settings.manual_triage_minutes
