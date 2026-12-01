import json
import sys
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import Settings  # noqa: E402
from app.graph import TriagePipeline  # noqa: E402
from app.llm import KeywordClassifier, TemplateDrafter  # noqa: E402
from app.models import Ticket  # noqa: E402
from app.rag import BM25Retriever, load_runbooks  # noqa: E402


@pytest.fixture(scope="session")
def settings() -> Settings:
    return replace(Settings(), llm_backend="heuristic", retriever="bm25",
                   diagnostics_enabled=False, api_key=None, meraki_shared_secret=None)


@pytest.fixture(scope="session")
def runbooks(settings):
    return load_runbooks(settings.runbooks_dir)


@pytest.fixture(scope="session")
def retriever(runbooks):
    return BM25Retriever(runbooks)


@pytest.fixture(scope="session")
def pipeline(settings, retriever) -> TriagePipeline:
    return TriagePipeline(KeywordClassifier(), TemplateDrafter(), retriever, settings)


@pytest.fixture(scope="session")
def dataset() -> list[tuple[Ticket, dict]]:
    rows = []
    for line in (ROOT / "data" / "tickets.jsonl").read_text(encoding="utf-8").splitlines():
        raw = json.loads(line)
        label = raw.pop("label")
        rows.append((Ticket(**raw), label))
    return rows
