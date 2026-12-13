"""Triage workflow as a LangGraph state machine.

    classify ──► (noise?) ──────────────────────────► decide ──► END (ignore)
        │                                              ▲
        └──► diagnose ──► retrieve ────────────────────┘
                                                       │
                                                       └──► draft ──► END
"""

from __future__ import annotations

import logging
import time
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.config import Settings
from app.diagnostics import run_diagnostics, summarize
from app.llm import Classifier, Drafter
from app.models import (Action, Category, CheckResult, Classification, Priority, RunbookMatch,
                        Ticket, TriageResult)
from app.policy import decide, minutes_saved
from app.rag import Retriever

log = logging.getLogger("opspilot")


class TriageState(TypedDict, total=False):
    ticket: Ticket
    classification: Classification
    diagnostics: list[CheckResult]
    runbooks: list[RunbookMatch]
    action: Action
    action_reason: str
    draft: str | None


class TriagePipeline:
    def __init__(self, classifier: Classifier, drafter: Drafter, retriever: Retriever,
                 settings: Settings, drafting: bool = True):
        self.drafting = drafting  # evaluation turns drafting off: drafts are not scored
        self.classifier = classifier
        self.drafter = drafter
        self.retriever = retriever
        self.settings = settings
        self.graph = self._build()

    # ------------------------------------------------------------------ nodes
    def _classify(self, state: TriageState) -> TriageState:
        ticket = state["ticket"]
        try:
            classification = self.classifier.classify(ticket)
        except Exception as exc:  # never lose a ticket because the LLM failed
            log.exception("classification failed for %s", ticket.id)
            classification = Classification(
                category=Category.APPLICATION, priority=Priority.P2, confidence=0.0,
                affected_host=ticket.host, affected_port=ticket.port,
                summary=ticket.subject, reasoning=f"classifier error: {exc.__class__.__name__}",
            )
        return {"classification": classification}

    def _diagnose(self, state: TriageState) -> TriageState:
        c = state["classification"]
        host = c.affected_host or state["ticket"].host
        if not (self.settings.diagnostics_enabled and host):
            return {"diagnostics": []}
        results = run_diagnostics(host, c.affected_port or state["ticket"].port, c.category,
                                  self.settings.diagnostics_allowlist,
                                  self.settings.diagnostics_timeout_s,
                                  self.settings.diagnostics_ca_bundle)
        return {"diagnostics": results}

    def _retrieve(self, state: TriageState) -> TriageState:
        ticket, c = state["ticket"], state["classification"]
        query = f"{ticket.subject}\n{ticket.body}\n{c.summary}"
        failed = [d for d in state.get("diagnostics", []) if not d.ok and not d.skipped]
        if failed:
            query += "\n" + summarize(failed)
        return {"runbooks": self.retriever.search(query, category=c.category, k=3)}

    def _decide(self, state: TriageState) -> TriageState:
        action, reason = decide(state["ticket"], state["classification"],
                                state.get("runbooks", []), state.get("diagnostics", []),
                                self.settings)
        return {"action": action, "action_reason": reason}

    def _draft(self, state: TriageState) -> TriageState:
        runbooks = state.get("runbooks", [])
        runbook = self.retriever.runbooks.get(runbooks[0].id) if runbooks else None
        try:
            text = self.drafter.draft(state["ticket"], state["classification"], state["action"],
                                      runbook, state.get("diagnostics", []),
                                      state["action_reason"])
        except Exception:
            log.exception("drafting failed for %s", state["ticket"].id)
            text = None
        return {"draft": text}

    # ------------------------------------------------------------------ graph
    def _build(self):
        g = StateGraph(TriageState)
        g.add_node("classify", self._classify)
        g.add_node("diagnose", self._diagnose)
        g.add_node("retrieve", self._retrieve)
        g.add_node("decide", self._decide)
        g.add_node("draft", self._draft)

        g.add_edge(START, "classify")
        g.add_conditional_edges(
            "classify",
            lambda s: "decide" if s["classification"].category == Category.NOISE else "diagnose",
            {"decide": "decide", "diagnose": "diagnose"},
        )
        g.add_edge("diagnose", "retrieve")
        g.add_edge("retrieve", "decide")
        g.add_conditional_edges(
            "decide",
            lambda s: END if s["action"] == Action.IGNORE or not self.drafting else "draft",
            {END: END, "draft": "draft"},
        )
        g.add_edge("draft", END)
        return g.compile()

    # ------------------------------------------------------------------ public API
    def triage(self, ticket: Ticket) -> TriageResult:
        start = time.perf_counter()
        state = self.graph.invoke({"ticket": ticket})
        c: Classification = state["classification"]
        runbooks = state.get("runbooks", [])
        return TriageResult(
            ticket_id=ticket.id, category=c.category, priority=c.priority,
            confidence=c.confidence, summary=c.summary, reasoning=c.reasoning,
            diagnostics=state.get("diagnostics", []), runbooks=runbooks,
            action=state["action"], action_reason=state["action_reason"],
            draft_reply=state.get("draft"),
            est_minutes_saved=minutes_saved(state["action"], runbooks, self.settings),
            latency_ms=round((time.perf_counter() - start) * 1000, 1),
        )


def build_pipeline(settings: Settings, drafting: bool = True) -> TriagePipeline:
    from app.llm import ClaudeClassifier, ClaudeDrafter, KeywordClassifier, TemplateDrafter
    from app.rag import build_retriever

    retriever = build_retriever(settings.retriever, settings.runbooks_dir, settings.embedding_model)
    if settings.llm_backend == "anthropic":
        import os

        if not os.getenv("ANTHROPIC_API_KEY", "").strip():
            raise RuntimeError(
                "LLM_BACKEND=anthropic but ANTHROPIC_API_KEY is empty. Put it in .env in the "
                "project root, or use LLM_BACKEND=heuristic."
            )
        classifier = ClaudeClassifier(settings.classifier_model)
        drafter = ClaudeDrafter(settings.drafter_model) if drafting else TemplateDrafter()
    elif settings.llm_backend == "heuristic":
        classifier, drafter = KeywordClassifier(), TemplateDrafter()
    else:
        raise ValueError(f"unknown LLM_BACKEND: {settings.llm_backend}")
    return TriagePipeline(classifier, drafter, retriever, settings, drafting=drafting)
