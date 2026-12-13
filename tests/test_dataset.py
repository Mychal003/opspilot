"""The labelled dataset must be valid and consistent with the decision policy."""

from app.models import Action, Category, Classification, Priority, Source
from app.policy import decide


def test_labels_use_valid_values(dataset, runbooks):
    runbook_ids = {rb.id for rb in runbooks}
    ids = set()
    for ticket, label in dataset:
        assert ticket.id not in ids, f"duplicate id {ticket.id}"
        ids.add(ticket.id)
        Category(label["category"])
        Priority(label["priority"])
        Action(label["action"])
        assert label["runbook"] is None or label["runbook"] in runbook_ids, ticket.id


def test_dataset_covers_every_category_and_alerts(dataset):
    categories = {label["category"] for _, label in dataset}
    assert categories == {c.value for c in Category}
    assert sum(t.source == Source.ALERT for t, _ in dataset) >= 8


def test_expected_action_follows_policy(dataset, runbooks, settings):
    """With a perfect classifier and retriever, the policy must reproduce every label."""
    by_id = {rb.id: rb for rb in runbooks}
    for ticket, label in dataset:
        c = Classification(category=label["category"], priority=label["priority"],
                           confidence=1.0, summary="-", reasoning="-")
        matches = [by_id[label["runbook"]].to_match(1.0)] if label["runbook"] else []
        action, reason = decide(ticket, c, matches, [], settings)
        assert action.value == label["action"], f"{ticket.id}: {reason}"


def test_evaluation_only_loads_datasets_from_data_dir(tmp_path):
    from pathlib import Path

    import pytest

    from eval.evaluate import ROOT, load_dataset

    assert load_dataset(ROOT / "data" / "tickets.jsonl")  # the real dataset still loads

    outside = tmp_path / "tickets.jsonl"
    outside.write_text("", encoding="utf-8")
    for bad in (outside, Path("data/../app/config.py"), Path("../etc/passwd")):
        with pytest.raises(SystemExit):
            load_dataset(bad)
