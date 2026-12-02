from app.graph import TriagePipeline
from app.llm import TemplateDrafter
from app.models import Action, Category, Priority, Ticket


def test_standard_case_gets_self_service_reply(pipeline, dataset):
    ticket = dict((t.id, t) for t, _ in dataset)["T001"]
    r = pipeline.triage(ticket)
    assert r.action == Action.AUTO_RESOLVE
    assert r.runbooks[0].id == "rb-vpn-connectivity"
    assert "T001" in r.draft_reply and "VPN" in r.draft_reply
    assert r.est_minutes_saved == 15


def test_polish_ticket_gets_polish_reply(pipeline, dataset):
    ticket = dict((t.id, t) for t, _ in dataset)["T010"]
    r = pipeline.triage(ticket)
    assert r.action == Action.AUTO_RESOLVE
    assert r.draft_reply.startswith("Dzień dobry")


def test_escalation_gets_handover_note(pipeline, dataset):
    ticket = dict((t.id, t) for t, _ in dataset)["A031"]
    r = pipeline.triage(ticket)
    assert r.action == Action.ESCALATE
    assert r.draft_reply.startswith("SUMMARY:") and "WHY ESCALATED" in r.draft_reply


def test_noise_skips_retrieval_and_drafting(pipeline, dataset):
    ticket = dict((t.id, t) for t, _ in dataset)["T028"]
    r = pipeline.triage(ticket)
    assert r.category == Category.NOISE and r.action == Action.IGNORE
    assert r.runbooks == [] and r.draft_reply is None


class BrokenClassifier:
    def classify(self, ticket):
        raise RuntimeError("LLM unavailable")


def test_classifier_failure_escalates_instead_of_crashing(settings, retriever):
    p = TriagePipeline(BrokenClassifier(), TemplateDrafter(), retriever, settings)
    r = p.triage(Ticket(id="Z1", subject="VPN broken", body="cannot connect"))
    assert r.action == Action.ESCALATE and r.priority == Priority.P2
    assert "classifier error" in r.reasoning


def test_transient_alert_gets_closure_note(settings, retriever, monkeypatch):
    from dataclasses import replace

    import app.graph as graph_module
    from app.models import CheckResult, Source

    ok = [CheckResult(check="tcp", target="h:443", ok=True, detail="port open"),
          CheckResult(check="http", target="https://h:443/", ok=True, detail="HTTP 200")]
    monkeypatch.setattr(graph_module, "run_diagnostics", lambda *a, **k: ok)
    from app.llm import KeywordClassifier

    p = TriagePipeline(KeywordClassifier(), TemplateDrafter(), retriever,
                       replace(settings, diagnostics_enabled=True))
    r = p.triage(Ticket(id="A1", source=Source.ALERT, host="srv.corp.example",
                        subject="[PRTG] WARNING: HTTP on srv", body="Status: Warning. timeout"))
    assert r.action == Action.AUTO_RESOLVE
    assert r.draft_reply.startswith("AUTO-CLOSED")


def test_claude_classifier_retries_invalid_structured_output():
    from pydantic import ValidationError

    from app.llm import ClaudeClassifier
    from app.models import Classification

    good = Classification(category=Category.NETWORK, priority=Priority.P3, confidence=0.9,
                          summary="s", reasoning="r")

    class FlakyLLM:
        calls = 0

        def invoke(self, messages):
            FlakyLLM.calls += 1
            if FlakyLLM.calls == 1:
                Classification.model_validate({})  # raises ValidationError
            return good

    clf = ClaudeClassifier.__new__(ClaudeClassifier)  # skip API client construction
    clf._llm = FlakyLLM()
    assert clf.classify(Ticket(id="R1", subject="s", body="b")) == good
    assert FlakyLLM.calls == 2
    assert ValidationError  # imported for clarity of what is being retried


def test_long_ticket_is_truncated_not_rejected():
    from app.models import MAX_BODY_CHARS

    t = Ticket(id="L1", subject="s" * 1000, body="x" * (MAX_BODY_CHARS * 3))
    assert len(t.subject) == 300
    assert t.body.startswith("x" * MAX_BODY_CHARS) and t.body.endswith("truncated by OpsPilot ...]")


def test_long_id_is_shortened_with_hash_not_rejected():
    from app.models import MAX_ID_CHARS

    short = "<CAF=abc@mail.gmail.com>"
    assert Ticket(id=short, subject="s", body="b").id == short

    prefix = "<" + "A" * 250
    a = Ticket(id=prefix + "1@mail.example>", subject="s", body="b").id
    b = Ticket(id=prefix + "2@mail.example>", subject="s", body="b").id
    assert len(a) == len(b) == MAX_ID_CHARS
    assert a.startswith("<AAA") and a != b                                   # unique per message
    assert Ticket(id=prefix + "1@mail.example>", subject="s", body="b").id == a  # stable on retry
