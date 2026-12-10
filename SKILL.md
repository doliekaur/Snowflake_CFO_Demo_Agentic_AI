---
name: cfo-r2r-agentic-reconciliation
description: multi-agent snowflake cortex workflow for record-to-report, financial close, balance sheet reconciliation, journal entry recommendations, root cause analysis, lineage tracing, and escalation management. use when implementing finance close automation, account reconciliations, controller dashboards, cfo demos, cortex agents, cortex analyst, cortex search, snowpark, streams, tasks, and semantic models.
---

# Objective
Implement an autonomous finance close and reconciliation solution using Snowflake Cortex Agents.

# Agents

## Discover Agent
- Inventory balance sheet accounts.
- Assign risk scores.
- Identify account owners.
- Prioritize reconciliations.

Input:
- ACCOUNT_MASTER
- GL_BALANCES

Output:
- ACCOUNT_RECON_PRIORITY

### Risk Score
Risk Score (0-100) measures how much attention an account needs during close; higher scores are reconciled first. It is computed in the `ACCOUNT_RECON_PRIORITY` dynamic table (1 hour target lag):

```
RISK_SCORE = inherent risk points + balance points
```

- Inherent risk points (max 60), from `ACCOUNT_MASTER.RISK_RATING`: HIGH = 60, MEDIUM = 35, LOW = 15.
- Balance points (max 40), from `GL_BALANCES.ENDING_BALANCE`: `LEAST(40, ROUND(ending_balance / 1600000 * 40))`. The $1,600,000 scale is a fixed value, so any balance at or above it earns the full 40 points.
- `RECON_PRIORITY` is `DENSE_RANK()` of the score, highest first.

The rating outweighs size, so a MEDIUM account never outranks a HIGH account. Open breaks and break history are not part of the score.

Scores for period 2025-09:

| Priority | Account | Rating | Ending balance | Rating pts | Balance pts | Risk Score |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Accounts Receivable | HIGH | 1,600,000 | 60 | 40 | 100 |
| 2 | Cash Main | HIGH | 1,050,000 | 60 | 26 | 86 |
| 3 | Inventory | HIGH | 845,000 | 60 | 21 | 81 |
| 4 | Accrued Liability | MEDIUM | 540,000 | 35 | 14 | 49 |
| 5 | Payroll Cash | MEDIUM | 250,000 | 35 | 6 | 41 |

## Lineage Agent
- Trace balances from source systems.
- Explain transformations.
- Produce audit-ready lineage.

Input:
- TRANSACTION_LINEAGE

Output:
- BALANCE_LINEAGE_VIEW

## Monitoring Agent
- Continuously reconcile bank, subledger, and GL records.
- Detect timing differences.
- Detect duplicates.
- Detect missing transactions.

Input:
- BANK_STATEMENTS
- GL_TRANSACTIONS

Output:
- RECON_BREAKS

## Root Cause Agent
Classify breaks into:
- Timing Difference
- Duplicate Posting
- Missing Posting
- Mapping Error
- FX Variance

Output:
- ROOT_CAUSE_ANALYSIS

## Resolution Agent
Generate:
- Proposed journal entries
- Supporting rationale
- Expected financial impact

Output:
- PROPOSED_JE

## Escalation Agent
Apply approval routing.

Rules:
- Below 10000 = Auto Approve
- 10000 to 100000 = Finance Manager
- Above 100000 = Controller

# Snowflake Implementation
Use:
- Cortex Agents
- Cortex Analyst
- Cortex Search
- Snowpark Python
- Dynamic Tables
- Streams
- Tasks
- Semantic Models

# Success Metrics
- Reduce close cycle from 7-10 days to 1-2 days.
- Achieve 100 percent reconciliation coverage.
- Reduce investigation effort from hours to minutes.

# Sample Questions
- Why does Cash Main account not reconcile?
- Explain root cause for RB1003.
- Generate adjustment entries.
- Show unresolved breaks above materiality threshold.
- Show complete balance lineage.
