"""Classifiers and reply drafters.

- ClaudeClassifier / ClaudeDrafter: LLM-based (Claude Haiku for classification,
  Claude Sonnet for drafting), structured output validated by Pydantic.
- KeywordClassifier / TemplateDrafter: deterministic baseline with no API calls. Used for
  tests, offline runs and as a baseline to measure how much the LLM actually adds.
"""

from __future__ import annotations

import re
from typing import Protocol

from langchain_core.exceptions import OutputParserException
from pydantic import ValidationError

from app.diagnostics import summarize
from app.models import Action, Category, CheckResult, Classification, Priority, Source, Ticket
from app.rag import Runbook


class Classifier(Protocol):
    def classify(self, ticket: Ticket) -> Classification: ...


class Drafter(Protocol):
    def draft(self, ticket: Ticket, classification: Classification, action: Action,
              runbook: Runbook | None, diagnostics: list[CheckResult],
              action_reason: str = "") -> str: ...


def ticket_text(ticket: Ticket) -> str:
    parts = [f"Ticket ID: {ticket.id}", f"Source: {ticket.source.value}"]
    if ticket.reporter:
        parts.append(f"Reporter: {ticket.reporter}")
    if ticket.host:
        parts.append(f"Affected host (from monitoring): {ticket.host}")
    parts += [f"Subject: {ticket.subject}", f"Body:\n{ticket.body}"]
    return "\n".join(parts)


def section(markdown: str, heading: str) -> str:
    """Return the content of a '## heading' section of a runbook."""
    match = re.search(rf"^## {re.escape(heading)}\s*\n(.*?)(?=^## |\Z)", markdown, re.S | re.M)
    return match.group(1).strip() if match else ""


def looks_polish(text: str) -> bool:
    return bool(re.search(r"[ąćęłńóśźż]|\b(nie|się|mam|dzień dobry|proszę)\b", text.lower()))


# --------------------------------------------------------------------------- LLM (Claude)

CLASSIFIER_SYSTEM = """You are the triage engine of an IT Operations Center in a manufacturing company.
Classify each incoming ticket or monitoring alert.

Categories:
- network: connectivity, VPN, DNS / name resolution, Wi-Fi and access points, switches, ports, cabling
- server: servers and VMs, server-hosted systems (ERP, WMS, portals, intranet) that are down, hang,
  time out or are slow for many users, disk space, CPU/memory, TLS certificates
- access: accounts, passwords, lockouts, MFA, permissions and access requests
- application: problems with end-user applications on the user's own device (Outlook, Teams,
  Office) or a Microsoft 365 service outage. If a server-hosted system is slow or down for a whole
  team, choose server, not application.
- hardware: printers, laptops, monitors, peripherals, hardware requests
- noise: spam, phishing, marketing, newsletters, automatic replies - anything that is not an IT request

Priority (impact x urgency):
- P1: business-critical service down, a whole site / many users (>10) blocked, production stopped,
  core network device down, or a suspected security incident
- P2: a critical system degraded or a team / floor blocked; production server alert (Down);
  certificate already expired on a service used by customers or suppliers
- P3: a single user blocked or degraded; non-production or warning-level alert
- P4: question, how-to, request, minor annoyance with a workaround; always P4 for noise

Rules:
- Judge the impact described, not the tone ("URGENT" alone does not make P1).
- Phishing that asks for a password is noise for triage purposes.
- Extract the affected hostname / IP and port only if explicitly mentioned.
- confidence: 0.9+ only when category and priority are obvious; 0.5-0.7 when the ticket is vague.
- summary: 1-2 sentences in English for the on-call engineer: what is broken, who is affected, since when."""


class ClaudeClassifier:
    def __init__(self, model: str):
        from langchain_anthropic import ChatAnthropic

        llm = ChatAnthropic(model=model, max_tokens=1024, max_retries=2)
        self._llm = llm.with_structured_output(Classification)

    def classify(self, ticket: Ticket) -> Classification:
        messages = [("system", CLASSIFIER_SYSTEM), ("human", ticket_text(ticket))]
        try:
            result = self._llm.invoke(messages)
        except (ValidationError, OutputParserException):
            # the model occasionally returns incomplete structured output - one retry is enough
            result = self._llm.invoke(messages)
        if ticket.host and not result.affected_host:
            result.affected_host = ticket.host
        if ticket.port and not result.affected_port:
            result.affected_port = ticket.port
        return result


DRAFT_USER_REPLY = """Write a reply e-mail to the user who reported this IT ticket.
- Answer in the same language as the ticket (Polish or English).
- Use ONLY the self-service steps from the runbook below; do not invent steps, links or promises.
- Be short and friendly: one sentence of acknowledgement, the numbered steps, then:
  "If this does not solve the problem, reply to this e-mail and an engineer will take over."
- Mention the ticket ID. No subject line. Plain text."""

DRAFT_HANDOVER = """Write a handover note for the on-call engineer who takes over this ticket.
Plain text, max 12 lines, in English, with these parts:
SUMMARY: ... | PRIORITY & WHY: ... | DIAGNOSTICS: what the automatic checks found and what it
suggests (or that they were skipped) | SUGGESTED NEXT STEPS: 2-4 steps taken from the runbook
(if a runbook is provided) | WHY ESCALATED: ...
Use only facts from the ticket, the diagnostics and the runbook."""


DRAFT_ALERT_CLOSURE = """Write a short closure note (max 5 lines, English) for a monitoring alert that
was closed automatically because all diagnostics passed at triage time. State what alerted,
what the checks showed, and that the event is logged for trend review (a recurring transient
alert should become a problem ticket). Use only the facts provided."""


class ClaudeDrafter:
    def __init__(self, model: str):
        from langchain_anthropic import ChatAnthropic

        self._llm = ChatAnthropic(model=model, max_tokens=800, max_retries=2)

    def draft(self, ticket: Ticket, classification: Classification, action: Action,
              runbook: Runbook | None, diagnostics: list[CheckResult],
              action_reason: str = "") -> str:
        if ticket.source == Source.ALERT and action == Action.AUTO_RESOLVE:
            instructions = DRAFT_ALERT_CLOSURE
        elif action == Action.AUTO_RESOLVE:
            instructions = DRAFT_USER_REPLY
        else:
            instructions = DRAFT_HANDOVER
        context = [
            ticket_text(ticket),
            f"\nClassification: {classification.category.value}, {classification.priority.value} "
            f"(confidence {classification.confidence:.2f}). Summary: {classification.summary}",
            f"Decision: {action.value} - {action_reason}",
            f"Diagnostics: {summarize(diagnostics)}",
            f"\nRunbook: {runbook.title}\n{runbook.body}" if runbook else "\nRunbook: none matched",
        ]
        msg = self._llm.invoke([("system", instructions), ("human", "\n".join(context))])
        return msg.content if isinstance(msg.content, str) else str(msg.content)


# --------------------------------------------------------------------------- baseline

NOISE_PATTERNS = [
    "congratulations", "you have been selected", "claim your prize", "unsubscribe", "webinar",
    "out of office", "automatic reply", "verify your account", "verify your password",
    "password at http", "register now",
]

CATEGORY_KEYWORDS: dict[Category, list[str]] = {
    Category.NETWORK: ["vpn", "wi-fi", "wifi", "wireless", "dns", "resolve", "resolved", "network",
                       "switch", "interface", "access point", "meraki", "cable", "sieć", "port"],
    Category.SERVER: ["server", "serwer", "disk", "cpu", "memory", "certificate", "ssl", "tls",
                      "not responding", "nie odpowiada", "zawiesiła", "hang", "timeout", "slow",
                      "portal", "erp", "wms", "connection is not private"],
    Category.ACCESS: ["password", "hasło", "locked", "account", "access", "dostęp", "dostępu",
                      "permission", "uprawnienia", "log in", "sign in", "zalogować"],
    Category.APPLICATION: ["outlook", "teams", "e-mail", "email", "calendar", "kalendarz", "office"],
    Category.HARDWARE: ["printer", "drukarka", "print", "monitor", "laptop", "battery", "keyboard"],
}

P1_SIGNALS = ["nobody", "none of", "everyone", "all users", "whole plant", "cały", "core switch",
              "completely blocked", "attack", "suspicious", "production stopped", "wysyłki stoją",
              "dependent devices", "primary dns"]
P2_SIGNALS = ["whole", "team", "floor", "production", "status: down", "suppliers", "customers",
              "30 people", "extremely slow", "expired"]
P4_SIGNALS = ["how do i", "how to", "request", "would like", "not a big problem", "annoying",
              "potrzebuję dostępu", "question"]

# Bounded repetition (DNS labels are at most 63 characters) keeps matching linear on long,
# attacker-controlled e-mail bodies.
HOST_RE = re.compile(
    r"(?<![@\w.-])((?:[a-z0-9-]{1,63}\.){1,10}(?:example|local|corp|com|net|org|pl))\b", re.I
)


class KeywordClassifier:
    def classify(self, ticket: Ticket) -> Classification:
        subject, body = ticket.subject.lower(), ticket.body.lower()
        text = f"{subject} {body}"

        if any(p in text for p in NOISE_PATTERNS):
            return Classification(category=Category.NOISE, priority=Priority.P4, confidence=0.8,
                                  summary=f"Not an IT request: {ticket.subject}",
                                  reasoning="matched spam / phishing / auto-reply pattern")

        scores = {cat: sum(2 * (k in subject) + (k in body) for k in kws)
                  for cat, kws in CATEGORY_KEYWORDS.items()}
        best = max(scores, key=scores.get)
        total = sum(scores.values()) or 1
        confidence = round(min(0.9, max(0.5, scores[best] / total)), 2) if scores[best] else 0.4
        category = best if scores[best] else Category.APPLICATION

        if any(s in text for s in P1_SIGNALS):
            priority = Priority.P1
        elif any(s in text for s in P2_SIGNALS):
            priority = Priority.P2
        elif any(s in text for s in P4_SIGNALS):
            priority = Priority.P4
        else:
            priority = Priority.P3

        host = ticket.host
        if not host and (m := HOST_RE.search(ticket.body)):
            host = m.group(1)
        return Classification(
            category=category, priority=priority, confidence=confidence,
            affected_host=host, affected_port=ticket.port,
            summary=f"{ticket.subject} (reported by {ticket.reporter or 'unknown'})",
            reasoning=f"keyword scores: { {c.value: s for c, s in scores.items() if s} }",
        )


class TemplateDrafter:
    def draft(self, ticket: Ticket, classification: Classification, action: Action,
              runbook: Runbook | None, diagnostics: list[CheckResult],
              action_reason: str = "") -> str:
        if action == Action.AUTO_RESOLVE and ticket.source == Source.ALERT:
            return (f"AUTO-CLOSED: {ticket.subject}\n"
                    f"DIAGNOSTICS: {summarize(diagnostics)}\n"
                    f"REASON: {action_reason}. If this alert repeats, open a problem ticket.")
        if action == Action.AUTO_RESOLVE and runbook:
            steps = section(runbook.body, "User self-service steps")
            if looks_polish(f"{ticket.subject} {ticket.body}"):
                return (f"Dzień dobry,\n\ndziękujemy za zgłoszenie {ticket.id}. "
                        f"Proszę spróbować poniższych kroków:\n\n{steps}\n\n"
                        "Jeśli to nie rozwiąże problemu, proszę odpowiedzieć na tę wiadomość - "
                        "zgłoszeniem zajmie się inżynier.\n\nIT Operations Center")
            return (f"Hello,\n\nthank you for ticket {ticket.id}. Please try these steps:\n\n{steps}\n\n"
                    "If this does not solve the problem, reply to this e-mail and an engineer "
                    "will take over.\n\nIT Operations Center")
        next_steps = section(runbook.body, "Engineer steps") if runbook else "No runbook matched."
        return (f"SUMMARY: {classification.summary}\n"
                f"PRIORITY: {classification.priority.value} ({classification.category.value})\n"
                f"DIAGNOSTICS: {summarize(diagnostics)}\n"
                f"RUNBOOK: {runbook.title if runbook else '-'}\n"
                f"SUGGESTED NEXT STEPS:\n{next_steps}\n"
                f"WHY ESCALATED: {action_reason}")
