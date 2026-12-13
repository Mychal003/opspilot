"""Runtime settings, read from environment variables (see .env.example)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

try:  # load .env from the project root (real environment variables take precedence)
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
except ImportError:  # python-dotenv is optional in the container (Azure sets real env vars)
    pass


def _list(name: str, default: str) -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    # "anthropic" uses Claude; "heuristic" is the keyword baseline (no API key needed)
    llm_backend: str = field(default_factory=lambda: os.getenv("LLM_BACKEND", "anthropic"))
    classifier_model: str = field(
        default_factory=lambda: os.getenv("CLASSIFIER_MODEL", "claude-haiku-5-5")
    )
    drafter_model: str = field(
        default_factory=lambda: os.getenv("DRAFTER_MODEL", "claude-sonnet-5-5")
    )

    # "bm25" is lightweight (used in the container); "chroma" uses multilingual embeddings
    retriever: str = field(default_factory=lambda: os.getenv("RETRIEVER", "bm25"))
    embedding_model: str = field(
        default_factory=lambda: os.getenv(
            "EMBEDDING_MODEL", "paraphrase-multilingual-MiniLM-L12-v2"
        )
    )
    runbooks_dir: Path = field(
        default_factory=lambda: Path(os.getenv("RUNBOOKS_DIR", str(ROOT / "runbooks")))
    )

    # Diagnostics only ever touch hosts on this allowlist (exact names, *.suffix or CIDR)
    diagnostics_enabled: bool = field(
        default_factory=lambda: os.getenv("DIAGNOSTICS_ENABLED", "true").lower() == "true"
    )
    diagnostics_allowlist: list[str] = field(
        default_factory=lambda: _list(
            "DIAGNOSTICS_ALLOWLIST", "localhost,127.0.0.1,*.corp.example"
        )
    )
    diagnostics_timeout_s: float = field(
        default_factory=lambda: float(os.getenv("DIAGNOSTICS_TIMEOUT_S", "2.0"))
    )
    # PEM bundle of an internal CA, so certificates it issued are trusted by the TLS/HTTP checks
    diagnostics_ca_bundle: str | None = field(
        default_factory=lambda: os.getenv("DIAGNOSTICS_CA_BUNDLE") or None
    )

    # Decision policy
    min_confidence: float = field(
        default_factory=lambda: float(os.getenv("MIN_CONFIDENCE", "0.7"))
    )
    min_runbook_score: float = field(
        default_factory=lambda: float(os.getenv("MIN_RUNBOOK_SCORE", "0.3"))
    )
    # Minutes of engineer time a triage step takes manually (read, classify, look up runbook)
    manual_triage_minutes: int = field(
        default_factory=lambda: int(os.getenv("MANUAL_TRIAGE_MINUTES", "5"))
    )

    # API security
    api_key: str | None = field(default_factory=lambda: os.getenv("OPSPILOT_API_KEY") or None)
    meraki_shared_secret: str | None = field(
        default_factory=lambda: os.getenv("MERAKI_SHARED_SECRET") or None
    )
    # Fail closed: an endpoint whose secret is not configured rejects requests (503), unless
    # this is explicitly set for local development.
    allow_unauthenticated: bool = field(
        default_factory=lambda: os.getenv("OPSPILOT_ALLOW_UNAUTHENTICATED", "false").lower()
        == "true"
    )


def get_settings() -> Settings:
    return Settings()
