# Agentic Record-to-Report Financial Close & Reconciliation Platform

## Overview
A CFO-facing demo of an agentic Record-to-Report (R2R) financial close and reconciliation platform, built with Snowflake Cortex Agents.

## Business Problem
Month-end close typically takes 7-10 days. Most of that time goes to manual work: reconciling bank, subledger and GL records, investigating breaks (mismatches), working out why they happened, drafting adjusting journal entries and routing them for approval. This demo shows AI agents doing that work so the close takes 1-2 days, every account gets reconciled, and investigations take minutes instead of hours.

## Architecture
Discover -> Lineage -> Monitoring -> Root Cause -> Resolution -> Escalation

| Agent | What it does | Input -> Output |
| --- | --- | --- |
| Discover | Lists balance sheet accounts, scores their risk, assigns owners and decides which to reconcile first | `ACCOUNT_MASTER`, `GL_BALANCES` -> `ACCOUNT_RECON_PRIORITY` |
| Lineage | Traces each balance back to its source systems and builds an audit-ready trail | `TRANSACTION_LINEAGE` -> `BALANCE_LINEAGE_VIEW` |
| Monitoring | Keeps reconciling bank records against the GL and flags timing differences, duplicates and missing transactions | `BANK_STATEMENTS`, `GL_TRANSACTIONS` -> `RECON_BREAKS` |
| Root Cause | Sorts each break into a type: timing difference, duplicate posting, missing posting, mapping error or FX variance | -> `ROOT_CAUSE_ANALYSIS` |
| Resolution | Proposes journal entries with a rationale and the expected financial impact | -> `PROPOSED_JE` |
| Escalation | Routes entries for approval by amount | - |

### Escalation Rules
- Below $10,000: auto-approved
- $10,000 to $100,000: Finance Manager
- Above $100,000: Controller

## Repository Contents
- **Sample data:** CSVs in the root folder (`ACCOUNT_MASTER`, `GL_BALANCES`, `GL_TRANSACTIONS`, `BANK_STATEMENTS`, `RECON_BREAKS`, `TRANSACTION_LINEAGE`, `PROPOSED_JE`).
  - These CSVs are raw seed inputs. The agent chain (`CFO_AGENTIC_DM.R2R.RUN_R2R_CHAIN`) rebuilds `RECON_BREAKS` and `PROPOSED_JE` in Snowflake from them, adding the account, bank/GL transaction and break links. The CSV versions of those two files load into `RECON_BREAKS_SEED` and `PROPOSED_JE_SEED`.
  - Breaks are detected from the data: RB1001 is a missing GL amount (B1002/G1002), RB1002 a duplicate GL posting (G1005 repeats G1004, which matches bank row B1004), and RB1003 a timing difference (B1003/G1003). PJE001 and PJE002 are manual entries with no break behind them.
- **`cfo_risk_app/`:** Streamlit app that reads data from the `CFO_AGENTIC_DM.R2R` schema. It has three pages:
  - **Close & reconciliation:** a dashboard of close status and breaks.
  - **R2R copilot:** a chat page for plain-English questions.
  - **Efficiency:** tracks the close-time and coverage targets.
  - **Materiality threshold** (sidebar, default $10,000): the dollar amount at or above which a break counts as "material", meaning big enough to matter for the financial statements. It only affects the display: the page subtitle counts breaks at or above it, and the Root cause tab badges each break as **Material** or **Below threshold**. At $10,000 only RB1003 ($25,000) is material, while RB1001 ($1,000) and RB1002 ($1,500) are below it. It does not filter data or change approval routing, which follows the fixed [Escalation Rules](#escalation-rules) in `JE_APPROVAL_ROUTING`.
  - **Manual entries:** the Resolution tab lists agent-proposed entries (`PJE-RB100x`, one per break) separately from manual seed entries (PJE001, PJE002). Break-related totals, including "Proposed adjustments", count agent entries only. Manual entries still go through approval routing and are badged "Manual · no break" on the Escalation tab.
- **`streamlit/`:** an older standalone R2R close app.
- **`SKILL.md`:** the full agent specification.

## Snowflake Components
- Cortex Agents
- Cortex Analyst (with semantic models)
- Cortex Search
- Snowpark Python
- Dynamic Tables
- Streams & Tasks (for continuous monitoring)

## Sample Questions
- Why does Cash Main account not reconcile?
- Explain root cause for RB1003.
- Show unresolved breaks above $50,000.
- Generate adjustment entries.
- Show complete balance lineage.

## KPI Targets
- Close cycle: 7-10 days to 1-2 days
- Reconciliation coverage: 100%
- Investigation time: Minutes
