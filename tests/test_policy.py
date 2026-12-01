from app.models import (Action, Category, CheckResult, Classification, Priority, RunbookMatch,
                        Source, Ticket)
from app.policy import decide, minutes_saved


def ticket(source=Source.EMAIL):
    return Ticket(id="X1", source=source, subject="s", body="b")


def cls(category=Category.NETWORK, priority=Priority.P3, confidence=0.9):
    return Classification(category=category, priority=priority, confidence=confidence,
                          summary="-", reasoning="-")


def rb(self_service=True, category=Category.NETWORK, score=0.8):
    return RunbookMatch(id="rb-x", title="x", category=category, score=score,
                        self_service=self_service, est_minutes=15)


OK = CheckResult(check="dns", target="h", ok=True, detail="ok")
FAIL = CheckResult(check="tcp", target="h:443", ok=False, detail="refused")


def test_noise_is_ignored(settings):
    assert decide(ticket(), cls(Category.NOISE, Priority.P4), [], [], settings)[0] == Action.IGNORE


def test_high_priority_always_escalates(settings):
    for p in (Priority.P1, Priority.P2):
        assert decide(ticket(), cls(priority=p), [rb()], [], settings)[0] == Action.ESCALATE


def test_low_confidence_escalates(settings):
    action, reason = decide(ticket(), cls(confidence=0.4), [rb()], [], settings)
    assert action == Action.ESCALATE and "confidence" in reason


def test_self_service_runbook_auto_resolves(settings):
    assert decide(ticket(), cls(), [rb()], [], settings)[0] == Action.AUTO_RESOLVE


def test_engineer_runbook_escalates(settings):
    assert decide(ticket(), cls(), [rb(self_service=False)], [], settings)[0] == Action.ESCALATE


def test_weak_or_missing_runbook_escalates(settings):
    assert decide(ticket(), cls(), [], [], settings)[0] == Action.ESCALATE
    assert decide(ticket(), cls(), [rb(score=0.1)], [], settings)[0] == Action.ESCALATE


def test_runbook_from_other_category_escalates(settings):
    action, _ = decide(ticket(), cls(Category.HARDWARE), [rb(category=Category.NETWORK)], [], settings)
    assert action == Action.ESCALATE


def test_transient_alert_auto_resolves_but_not_p1(settings):
    alert = ticket(Source.ALERT)
    assert decide(alert, cls(priority=Priority.P2), [rb()], [OK], settings)[0] == Action.AUTO_RESOLVE
    assert decide(alert, cls(priority=Priority.P1), [rb()], [OK], settings)[0] == Action.ESCALATE
    assert decide(alert, cls(priority=Priority.P3), [rb()], [OK, FAIL], settings)[0] == Action.ESCALATE


def test_alert_never_gets_self_service_reply(settings):
    assert decide(ticket(Source.ALERT), cls(), [rb()], [], settings)[0] == Action.ESCALATE


def test_minutes_saved(settings):
    assert minutes_saved(Action.AUTO_RESOLVE, [rb()], settings) == 15
    assert minutes_saved(Action.ESCALATE, [rb()], settings) == settings.manual_triage_minutes
    assert minutes_saved(Action.IGNORE, [], settings) == 2
