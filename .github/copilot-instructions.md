# OpsPilot – repository instructions for GitHub Copilot

Python 3.12, FastAPI, LangGraph, Pydantic v2, pytest. Full project guide: `CLAUDE.md`.

- Automation decisions live only in `app/policy.py` as deterministic code, never in a prompt.
  Changes there need a test in `tests/test_policy.py`.
- P1/P2 tickets are always escalated. If a classifier or drafter call fails, escalate instead
  of raising.
- Endpoints fail closed: with no secret configured they return 503. No default keys.
- Diagnostics are read-only and limited to the allowlist in `DIAGNOSTICS_ALLOWLIST`.
- Configuration comes from environment variables (`app/config.py`, `.env.example`); never
  hard-code secrets.
- Tests must not call the Claude API or the network: use the keyword classifier and BM25
  fixtures from `tests/conftest.py`.
- Do not change labels in `data/tickets.jsonl` to make tests pass.
- GitHub Actions are pinned to full commit SHAs with the version in a comment.
- Verify with `pytest -q` before proposing a change as complete.
