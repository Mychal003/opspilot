# OpsPilot – AI-assisted triage for IT operations

![CI](https://github.com/Mychal003/opspilot/actions/workflows/ci.yml/badge.svg)

OpsPilot takes IT tickets (e-mail, forms) and monitoring alerts (PRTG, Meraki), and does the
first-line work an operations engineer would otherwise do by hand:

1. **Classifies** the ticket – category (network / server / access / application / hardware / noise)
   and priority **P1–P4** (impact × urgency).
2. **Runs read-only diagnostics** on the affected host – DNS, ping, TCP port, HTTP, TLS certificate
   expiry – restricted to an allowlist.
3. **Recommends a runbook** from a markdown knowledge base (BM25 or vector search).
4. **Decides** with an auditable policy: auto-resolve a standard case, escalate, or ignore spam.
5. **Drafts** a self-service reply for the user, or a handover note for the engineer.
6. **Measures** the outcome: automation rate, accuracy and estimated engineer time saved.

It runs on **Azure Container Apps** and is wired into an end-to-end **Azure Logic Apps** flow:
an e-mail arrives → OpsPilot triages it → the ticket is logged in **Dataverse** → the user gets
an automatic reply or an engineer gets a handover note → a **Power Apps** console shows the
tickets and the automation KPIs.

```mermaid
flowchart LR
    A["E-mail with [OPS] in the subject"] --> L[Azure Logic App]
    B[PRTG / Meraki webhook] -.-> API
    L -->|POST /triage| API
    subgraph API["OpsPilot API – Azure Container Apps"]
      C[classify<br/>Claude Haiku] --> D[diagnose<br/>DNS·ping·TCP·HTTP·TLS]
      D --> R[retrieve runbook<br/>BM25 / Chroma]
      R --> P[decide<br/>policy]
      P --> W[draft<br/>Claude Sonnet]
    end
    API --> L
    L --> S[(Dataverse<br/>ticket log)]
    L -->|escalate| T[E-mail to engineer<br/>with handover note]
    L -->|auto_resolve| U[Reply to user<br/>with self-service steps]
    S --> PA[Power Apps<br/>review console + KPIs]
    GH[GitHub Actions<br/>tests → image] -.->|ghcr.io| API
```

## Live demo on Azure

| | |
|---|---|
| ![API docs](docs/images/api-docs.png) | ![POST /triage](docs/images/api-triage.png) |
| **API on Azure Container Apps** – OpenAPI docs of the deployed service | **`POST /triage`** – authenticated with `X-API-Key` |
| ![Logic App run](docs/images/logicapp-run.png) | ![Logic App designer](docs/images/logicapp-designer.png) |
| **Logic App run** – e-mail trigger → loop guard → OpsPilot API → Dataverse → Switch | **Routing** – escalation e-mail vs. automatic reply |
| ![Power Apps – all tickets](docs/images/powerapp-all.png) | ![Power Apps – escalated](docs/images/powerapp-escalated.png) |
| **Power Apps console** – ticket list, KPIs (automation rate, minutes saved), AI summary and draft | **Filter: Escalated** – the P1 warehouse outage with the engineer handover note |

### How the Logic App works

1. **When a new email arrives (V3)** – only e-mails with `[OPS]` in the subject.
2. **Loop guard** – replies and forwards (`RE:`, `Odp:`, `FW:`) end the run, so the flow can never
   trigger itself with its own automatic replies.
3. **Html to text → HTTP `POST /triage`** (retries disabled to avoid duplicate replies) → **Parse JSON**
   with a schema that also accepts `draft_reply: null` for ignored spam.
4. **Add a new row** to the Dataverse table *OpsPilot Tickets*.
5. **Switch** on the decision: `escalate` → e-mail with the handover note, `auto_resolve` → reply to
   the sender with self-service steps, `ignore` → nothing.

The exported definition is in [`logicapp/workflow.json`](logicapp/workflow.json) (API key removed).

## Design decisions

- **The LLM classifies, the policy decides.** The rules for automatic handling live in
  [`app/policy.py`](app/policy.py) as plain code, so they are easy to audit and unit-test:
  P1/P2 always go to a human, low confidence escalates, only *self-service* runbooks of the same
  category can close a ticket, alerts never get a user-facing reply. A P3/P4 alert is closed as
  transient only when a check that re-tests the alerting sensor (HTTP, TLS, ping, DNS, TCP) passes:
  a host that answers ping says nothing about a full disk or high CPU, so those always escalate.
- **Safety first for diagnostics.** Checks are read-only, have short timeouts, do not follow
  redirects, and only touch hosts on `DIAGNOSTICS_ALLOWLIST` (exact names, `*.suffix`, CIDR).
- **Fail closed.** An endpoint whose secret (`OPSPILOT_API_KEY`, `MERAKI_SHARED_SECRET`) is not
  set answers 503 instead of running open; `OPSPILOT_ALLOW_UNAUTHENTICATED=true` is an explicit
  opt-in for local experiments.
- **Never lose a ticket.** If the classifier fails, the ticket is escalated as P2 instead of crashing.
- **Measured, not assumed.** `eval/evaluate.py` scores the pipeline on a labelled dataset, including
  *unsafe automation* (P1/P2 tickets not escalated – must be 0).
- **Baseline included.** A keyword classifier (`LLM_BACKEND=heuristic`) runs without an API key and
  shows how much the LLM adds.

## Results

Dataset: 42 synthetic tickets and alerts (EN + PL), 12 runbooks. Diagnostics and drafting are
disabled during evaluation (drafts are not scored), so the run costs one classifier call per ticket.

| Metric | Keyword baseline | Claude (Haiku 5.5) |
|---|---|---|
| Category accuracy | 97.6% | **100%** |
| Priority accuracy (exact) | 78.6% | **83.3%** |
| Priority within one level | 90.5% | **100%** |
| Action accuracy | 90.5% | **100%** |
| Runbook hit@1 / hit@3 | 97.2% / 100% | 97.2% / 100% |
| Automation rate (auto-resolved + ignored) | 28.6% | **38.1%** |
| Unsafe automation (P1/P2 not escalated) | 0 of 15 | **0 of 15** |
| Est. engineer minutes saved | 263 | **303** |
| Avg. latency per ticket (classification) | 2 ms | 2.3 s |

> Note: the keyword baseline was written against this dataset, so its score is optimistic.
> A held-out set of tickets is the honest comparison (see roadmap).

### What the first evaluation run taught me

- **One structured-output failure** (the model omitted a required field). The fallback worked as
  designed – the ticket was escalated as P2 instead of being lost – and I then made `reasoning` the
  first field of the schema (the model justifies before it decides) and added one retry.
- **Two labels were wrong, not the model.** A swelling laptop battery is a fire hazard (P2, not P3)
  and a branch office cut off from HQ is a whole site down (P1, not P2). Labels were corrected after
  review – evaluation data needs review too.
- **A contradiction in my own prompt** ("ERP client" listed under *application*) made Claude
  classify a slow ERP for a whole team as an application issue. The category definitions now say
  that a server-hosted system slow or down for a team is a *server* issue.
- **Borderline priorities are not stable between runs** (a branch-office VPN outage came out P1 in
  one run and P2 in the next). This is why the policy treats P1 and P2 the same way – both are
  escalated – so the *action* stays stable even when the exact priority does not.
- **Remaining disagreements are P3 vs P4** – all within one level and none of them changes the
  action. Priority is partly subjective; I did not tune the prompt further to avoid overfitting
  to 42 examples.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env          # add ANTHROPIC_API_KEY

pytest -q                                     # no API key needed
python -m eval.evaluate --backend heuristic   # baseline
python -m eval.evaluate --backend anthropic   # Claude
uvicorn app.api:app --reload                  # http://localhost:8000/docs
```

Example request:

```bash
curl -X POST localhost:8000/triage \
  -H "X-API-Key: change-me" -H "Content-Type: application/json" \
  -d '{"id": "T100", "subject": "VPN keeps disconnecting",
       "body": "My VPN drops every 5 minutes when I work from home."}'
```

Webhooks: `POST /alerts/prtg` (PRTG *Execute HTTP Action*, JSON body – see `app/alerts.py`) and
`POST /alerts/meraki` (Meraki Dashboard webhook, verified with the shared secret).

## Project structure

```
app/
  api.py          FastAPI endpoints (/triage, /alerts/prtg, /alerts/meraki, /health)
  graph.py        LangGraph workflow: classify → diagnose → retrieve → decide → draft
  llm.py          Claude classifier & drafter + keyword baseline
  policy.py       decision rules and time-saved estimate
  diagnostics.py  DNS / ping / TCP / HTTP / TLS checks with allowlist
  rag.py          runbook loading, BM25 and Chroma retrievers
  alerts.py       PRTG / Meraki payload → ticket
runbooks/         12 markdown runbooks (network, server, access, application, hardware)
data/             labelled tickets + sample webhook payloads
eval/             evaluation script and reports
tests/            pytest suite
logicapp/         Azure, Logic Apps and Power Apps setup, sample payloads
deploy/           deploy.ps1 – deploy to Azure Container Apps
.github/          CI workflow (tests + container image)
docs/images/      screenshots
```