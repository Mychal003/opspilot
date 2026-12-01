# OpsPilot evaluation - `heuristic` classifier, `bm25` retriever

| Metric | Value |
|---|---|
| tickets | 42 |
| category_accuracy | 97.6% (41/42) |
| priority_accuracy | 78.6% (33/42) |
| priority_within_one_level | 90.5% (38/42) |
| action_accuracy | 90.5% (38/42) |
| runbook_hit@1 | 97.2% (35/36) |
| runbook_hit@3 | 100.0% (36/36) |
| automation_rate | 28.6% (12/42) |
| unsafe_automation_P1_P2 | 0 of 15 |
| est_engineer_minutes_saved | 263 |
| avg_latency_ms | 6.5 |

## Category confusion matrix (rows = expected, columns = predicted)

| expected \ predicted | network | server | access | application | hardware | noise |
|---|---|---|---|---|---|---|
| **network** | 12 | 1 |  |  |  |  |
| **server** |  | 9 |  |  |  |  |
| **access** |  |  | 7 |  |  |  |
| **application** |  |  |  | 5 |  |  |
| **hardware** |  |  |  |  | 4 |  |
| **noise** |  |  |  |  |  | 4 |

## Mismatches (11)

| Ticket | Expected (cat / pri / action) | Predicted | Reason |
|---|---|---|---|
| T002 | network / P3 / auto_resolve | network / P3 / escalate | low classifier confidence (0.60) |
| T007 | access / P4 / escalate | access / P2 / escalate | high impact (P2) |
| T009 | hardware / P4 / auto_resolve | hardware / P2 / escalate | high impact (P2) |
| T010 | hardware / P4 / auto_resolve | hardware / P3 / auto_resolve | standard case covered by self-service runbook 'rb-printer-issues' |
| T012 | application / P3 / auto_resolve | application / P2 / escalate | high impact (P2) |
| T014 | network / P3 / escalate | server / P3 / escalate | best runbook 'rb-dns-resolution' is for network, ticket classified as server |
| T015 | network / P2 / escalate | network / P1 / escalate | high impact (P1) |
| T023 | application / P4 / auto_resolve | application / P2 / escalate | high impact (P2) |
| T026 | hardware / P2 / escalate | hardware / P3 / escalate | best runbook 'rb-vpn-connectivity' is for network, ticket classified as hardware |
| A037 | network / P3 / escalate | network / P2 / escalate | high impact (P2) |
| A039 | network / P1 / escalate | network / P3 / escalate | monitoring alert requires an engineer |
