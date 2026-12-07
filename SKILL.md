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
