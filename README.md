# Agentic Record-to-Report Financial Close & Reconciliation Platform

## Overview
Multi-agent finance close process built using Snowflake Cortex Agents.

Agents:
1. Discover Agent
2. Lineage Agent
3. Monitoring Agent
4. Root Cause Agent
5. Resolution Agent
6. Escalation Agent

## Architecture
Discover -> Lineage -> Monitoring -> Root Cause -> Resolution -> Escalation

## Snowflake Components
- Cortex Agents
- Cortex Analyst
- Cortex Search
- Snowpark Python
- Dynamic Tables
- Streams & Tasks

## Sample Questions
- Why does Cash Main account not reconcile?
- Show unresolved breaks above $50,000.
- Generate adjustment entries.

## KPI Targets
- Close cycle: 7-10 days to 1-2 days
- Reconciliation coverage: 100%
- Investigation time: Minutes
