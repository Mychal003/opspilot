"""Decision policy: when is it safe to handle a ticket without an engineer?

Kept as plain, deterministic code (not inside the LLM prompt) so it is easy to audit,
unit-test and change - the LLM classifies, the policy decides.
"""

from __future__ import annotations

from app.config import Settings
from app.models import (Action, Category, CheckResult, Classification, Priority, RunbookMatch,
                        Source, Ticket)


def decide(ticket: Ticket, c: Classification, runbooks: list[RunbookMatch],
           diagnostics: list[CheckResult], settings: Settings) -> tuple[Action, str]:
    if c.category == Category.NOISE:
        return Action.IGNORE, "not an IT request (spam, phishing, newsletter or auto-reply)"

    executed = [d for d in diagnostics if not d.skipped]
    if (ticket.source == Source.ALERT and c.priority != Priority.P1
            and executed and all(d.ok for d in executed)):
        return Action.AUTO_RESOLVE, ("transient alert: all diagnostics pass at triage time - "
                                     "closed and logged for trend review")

    if c.priority in (Priority.P1, Priority.P2):
        return Action.ESCALATE, f"high impact ({c.priority.value})"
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
