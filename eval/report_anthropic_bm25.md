# OpsPilot evaluation - `anthropic` classifier, `bm25` retriever

| Metric | Value |
|---|---|
| tickets | 42 |
| category_accuracy | 100.0% (42/42) |
| priority_accuracy | 83.3% (35/42) |
| priority_within_one_level | 100.0% (42/42) |
| action_accuracy | 100.0% (42/42) |
| runbook_hit@1 | 97.2% (35/36) |
| runbook_hit@3 | 100.0% (36/36) |
| automation_rate | 38.1% (16/42) |
| unsafe_automation_P1_P2 | 0 of 15 |
| est_engineer_minutes_saved | 303 |
| avg_latency_ms | 2268.8 |

## Category confusion matrix (rows = expected, columns = predicted)

| expected \ predicted | network | server | access | application | hardware | noise |
|---|---|---|---|---|---|---|
| **network** | 13 |  |  |  |  |  |
| **server** |  | 9 |  |  |  |  |
| **access** |  |  | 7 |  |  |  |
| **application** |  |  |  | 5 |  |  |
| **hardware** |  |  |  |  | 4 |  |
| **noise** |  |  |  |  |  | 4 |

## Mismatches (7)

| Ticket | Expected (cat / pri / action) | Predicted | Reason |
|---|---|---|---|
| T009 | hardware / P4 / auto_resolve | hardware / P3 / auto_resolve | standard case covered by self-service runbook 'rb-printer-issues' |
| T010 | hardware / P4 / auto_resolve | hardware / P3 / auto_resolve | standard case covered by self-service runbook 'rb-printer-issues' |
| T016 | network / P2 / escalate | network / P1 / escalate | high impact (P1) |
| T023 | application / P4 / auto_resolve | application / P3 / auto_resolve | standard case covered by self-service runbook 'rb-outlook-teams-issues' |
| T024 | access / P3 / auto_resolve | access / P4 / auto_resolve | standard case covered by self-service runbook 'rb-account-lockout' |
| A039 | network / P1 / escalate | network / P2 / escalate | high impact (P2) |
| T041 | access / P4 / escalate | access / P3 / escalate | runbook 'rb-shared-drive-access' requires an engineer |
