# OpsPilot – instructions for AI coding assistants

AI triage for IT tickets and monitoring alerts: FastAPI + LangGraph + Claude, deployed on
Azure Container Apps. Read `README.md` for the architecture and design decisions.

## Commands

```bash
pip install -r requirements-dev.txt                 # dev setup (Python 3.12)
pytest -q                                           # all tests, no API key or network needed
pytest -q --cov=app --cov-report=term-missing       # with coverage (CI sends it to SonarQube)
python -m eval.evaluate --backend heuristic         # evaluation without an API key
uvicorn app.api:app --reload                        # local API, docs at /docs
```

`python -m eval.evaluate --backend anthropic` calls the paid Claude API: ask before running it.

## Dependencies

Ranges live in `requirements.in` (runtime) and `requirements-test.in` (runtime + pytest).
`requirements.txt` and `requirements-test.txt` are generated lock files with sha256 hashes,
installed with `--require-hashes --only-binary :all:` in the Dockerfile and CI. Never edit them
by hand; after changing an `.in` file, regenerate all three lock files (commands are in their
headers):

```bash
uv pip compile requirements.in --universal --python-version 3.12 --generate-hashes --only-binary :all: -o requirements.txt
uv pip compile requirements-test.in --universal --python-version 3.12 --generate-hashes --only-binary :all: -o requirements-test.txt
uv pip compile requirements.in --universal --python-version 3.12 --only-binary :all: -o pylock.toml
```

`pylock.toml` (PEP 751) is what SonarQube's dependency analysis reads; `tests/test_lockfiles.py`
fails if it drifts from `requirements.txt`.

## Layout

- `app/graph.py` – LangGraph pipeline: classify → diagnose → retrieve → decide → draft
- `app/policy.py` – **all** automation decisions (auto-resolve / escalate / ignore)
- `app/llm.py` – Claude classifier and drafter, plus the keyword baseline
- `app/diagnostics.py` – read-only DNS / ping / TCP / HTTP / TLS checks behind an allowlist
- `app/rag.py` – runbook loading and BM25 / Chroma retrieval
- `app/api.py`, `app/alerts.py` – endpoints and PRTG / Meraki webhook parsing
- `runbooks/*.md` – YAML front matter (`id`, `category`, `self_service`, `est_minutes`, `keywords`)
- `data/tickets.jsonl` – labelled evaluation set; `eval/` – evaluation script and reports

## Rules that must not be broken

1. **The LLM classifies, the policy decides.** Never move a decision into a prompt. Any change
   to `app/policy.py` needs a test in `tests/test_policy.py`.
2. **P1 and P2 are always escalated.** Unsafe automation in the evaluation must stay 0.
3. **Never lose a ticket.** When the classifier or drafter fails, escalate; do not raise.
4. **Fail closed.** An endpoint whose secret is not configured answers 503. Do not add a
   default API key or weaken `OPSPILOT_ALLOW_UNAUTHENTICATED`.
5. **Diagnostics stay read-only**, with short timeouts, no redirects, allowlisted hosts only.
6. **No secrets in the repo.** Configuration comes from environment variables (`app/config.py`,
   documented in `.env.example`). Never read or print `.env`.
7. **Do not edit labels in `data/tickets.jsonl` to make a test or the evaluation pass.** A label
   change needs a written reason in the commit message.

## Conventions

- Tests use the keyword classifier and BM25 (fixtures in `tests/conftest.py`); they must not call
  the Claude API or the network. Mock external calls.
- Type hints everywhere, Pydantic models in `app/models.py`, `from __future__ import annotations`.
- New settings: add to `Settings` in `app/config.py` and to `.env.example`.
- TLS and HTTP diagnostics validate certificates; an internal CA goes in `DIAGNOSTICS_CA_BUNDLE`.
  Only `check_tls` may re-read a certificate it already rejected, to report why it failed.
- CI (`.github/workflows/ci.yml`) runs pytest, SonarQube Cloud and Trivy; GitHub Actions are
  pinned to full commit SHAs. Keep it that way when adding an action.

## Before you say a change is done

Run `pytest -q`. If you touched `app/policy.py`, `app/llm.py` or the prompts, also run the
heuristic evaluation and report the metrics that changed. Say what you did not verify.
