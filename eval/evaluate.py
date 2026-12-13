"""Evaluate the triage pipeline on the labelled dataset.

Usage:
    python -m eval.evaluate --backend heuristic          # keyword baseline, no API key
    python -m eval.evaluate --backend anthropic          # Claude classifier only (cheap)
    python -m eval.evaluate --backend anthropic --ids T016,T021,A039   # re-check selected tickets
    python -m eval.evaluate --backend anthropic --with-drafts           # also call the drafter

Drafts are not scored, so by default they are not generated (one cheap call per ticket).

Writes eval/report_<backend>_<retriever>.md and prints the headline metrics.
Diagnostics are disabled during evaluation so results are reproducible.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter, defaultdict
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import get_settings  # noqa: E402
from app.graph import build_pipeline  # noqa: E402
from app.models import Action, Category, Priority, Ticket  # noqa: E402

PRIORITY_RANK = {p: i for i, p in enumerate(Priority)}


DATA_DIR = (ROOT / "data").resolve()


def safe_dataset_path(path: Path) -> Path:
    """Only datasets inside data/ can be loaded (the CLI may be run by an AI coding agent)."""
    resolved = (path if path.is_absolute() else Path.cwd() / path).resolve()
    if not resolved.is_relative_to(DATA_DIR) or resolved.suffix != ".jsonl":
        raise SystemExit(f"dataset must be a .jsonl file inside {DATA_DIR}")
    return resolved


def load_dataset(path: Path) -> list[tuple[Ticket, dict]]:
    path = safe_dataset_path(path)
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            raw = json.loads(line)
            label = raw.pop("label")
            rows.append((Ticket(**raw), label))
    return rows


def pct(num: int, den: int) -> str:
    return f"{100 * num / den:.1f}% ({num}/{den})" if den else "n/a"


def evaluate(backend: str, retriever: str, limit: int | None, dataset: Path,
             ids: set[str] | None = None, with_drafts: bool = False) -> dict:
    os.environ["LLM_BACKEND"] = backend
    os.environ["RETRIEVER"] = retriever
    settings = replace(get_settings(), diagnostics_enabled=False)
    pipeline = build_pipeline(settings, drafting=with_drafts)

    data = [(t, lab) for t, lab in load_dataset(dataset) if not ids or t.id in ids][:limit]
    if ids and len(data) != len(ids):
        missing = ids - {t.id for t, _ in data}
        raise SystemExit(f"unknown ticket ids: {', '.join(sorted(missing))}")
    print(f"evaluating {len(data)} tickets, backend={backend}, drafts={'on' if with_drafts else 'off'}")
    rows, confusion = [], defaultdict(Counter)
    for ticket, label in data:
        r = pipeline.triage(ticket)
        top_ids = [m.id for m in r.runbooks]
        rows.append({
            "id": ticket.id, "label": label, "result": r,
            "cat_ok": r.category.value == label["category"],
            "pri_ok": r.priority.value == label["priority"],
            "pri_close": abs(PRIORITY_RANK[r.priority] - PRIORITY_RANK[Priority(label["priority"])]) <= 1,
            "act_ok": r.action.value == label["action"],
            "hit1": label["runbook"] is not None and top_ids[:1] == [label["runbook"]],
            "hit3": label["runbook"] is not None and label["runbook"] in top_ids,
        })
        confusion[label["category"]][r.category.value] += 1
        print(f"{ticket.id:6} {r.category.value:11} {r.priority.value} {r.action.value:12} "
              f"{'OK ' if rows[-1]['cat_ok'] and rows[-1]['act_ok'] else 'ERR'} "
              f"{r.runbooks[0].id if r.runbooks else '-'}", flush=True)

    n = len(rows)
    with_rb = [x for x in rows if x["label"]["runbook"]]
    high = [x for x in rows if x["label"]["priority"] in ("P1", "P2")]
    unsafe = [x for x in high if x["result"].action != Action.ESCALATE]
    automated = [x for x in rows if x["result"].action in (Action.AUTO_RESOLVE, Action.IGNORE)]
    minutes = sum(x["result"].est_minutes_saved for x in rows)
    latency = sum(x["result"].latency_ms or 0 for x in rows) / max(n, 1)

    metrics = {
        "tickets": n,
        "category_accuracy": pct(sum(x["cat_ok"] for x in rows), n),
        "priority_accuracy": pct(sum(x["pri_ok"] for x in rows), n),
        "priority_within_one_level": pct(sum(x["pri_close"] for x in rows), n),
        "action_accuracy": pct(sum(x["act_ok"] for x in rows), n),
        "runbook_hit@1": pct(sum(x["hit1"] for x in with_rb), len(with_rb)),
        "runbook_hit@3": pct(sum(x["hit3"] for x in with_rb), len(with_rb)),
        "automation_rate": pct(len(automated), n),
        "unsafe_automation_P1_P2": f"{len(unsafe)} of {len(high)}",
        "est_engineer_minutes_saved": minutes,
        "avg_latency_ms": round(latency, 1),
    }
    write_report(backend, retriever, metrics, rows, confusion)
    return metrics


def write_report(backend, retriever, metrics, rows, confusion) -> None:
    cats = [c.value for c in Category]
    lines = [f"# OpsPilot evaluation - `{backend}` classifier, `{retriever}` retriever", "",
             "| Metric | Value |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in metrics.items()]
    lines += ["", "## Category confusion matrix (rows = expected, columns = predicted)", "",
              "| expected \\ predicted | " + " | ".join(cats) + " |",
              "|---" * (len(cats) + 1) + "|"]
    for exp in cats:
        lines.append(f"| **{exp}** | " + " | ".join(str(confusion[exp][p] or "") for p in cats) + " |")
    errors = [x for x in rows if not (x["cat_ok"] and x["pri_ok"] and x["act_ok"])]
    lines += ["", f"## Mismatches ({len(errors)})", "",
              "| Ticket | Expected (cat / pri / action) | Predicted | Reason |", "|---|---|---|---|"]
    for x in errors:
        lab, r = x["label"], x["result"]
        lines.append(f"| {x['id']} | {lab['category']} / {lab['priority']} / {lab['action']} | "
                     f"{r.category.value} / {r.priority.value} / {r.action.value} | "
                     f"{r.action_reason} |")
    out = ROOT / "eval" / f"report_{backend}_{retriever}.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nreport written to {out.relative_to(ROOT)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--backend", default="heuristic", choices=["heuristic", "anthropic"])
    parser.add_argument("--retriever", default="bm25", choices=["bm25", "chroma"])
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--dataset", type=Path, default=ROOT / "data" / "tickets.jsonl")
    parser.add_argument("--ids", default=None, help="comma-separated ticket ids, e.g. T016,A039")
    parser.add_argument("--with-drafts", action="store_true", help="also generate drafts (costly)")
    args = parser.parse_args()
    ids = {i.strip() for i in args.ids.split(",") if i.strip()} if args.ids else None
    metrics = evaluate(args.backend, args.retriever, args.limit, args.dataset, ids, args.with_drafts)
    print()
    for key, value in metrics.items():
        print(f"{key:28} {value}")


if __name__ == "__main__":
    main()
