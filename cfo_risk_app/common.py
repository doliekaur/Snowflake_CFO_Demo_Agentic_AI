import json
import os

import pandas as pd
import streamlit as st

SCORED_VIEW = "CFO_AGENTIC_DM.GOLD.INVOICE_RISK_SCORED_VW"
ORCHESTRATOR = "CFO_AGENTIC_DM.AGENTS.CFO_ORCHESTRATOR_AGENT"


def get_conn():
    return st.connection(
        os.getenv("SNOWFLAKE_DEFAULT_CONNECTION_NAME") or "default", type="snowflake"
    )


@st.cache_data(ttl=300)
def load_invoices() -> pd.DataFrame:
    df = get_conn().query(
        f"""
        SELECT INVOICE_ID, VENDOR_NAME, VENDOR_RISK_TIER, AMOUNT_USD, STATUS, IS_OPEN,
               APPROVER, APPROVAL_STATUS, DAYS_PENDING, MATCH_STATUS, PO_NUMBER, PO_VARIANCE_USD,
               DUE_IN_DAYS, DUE_BUCKET, RISK_SCORE, RISK_LEVEL, ROOT_CAUSE, RECOMMENDED_ACTION,
               FLAG_APPROVAL_DELAY, FLAG_DUE_SOON, FLAG_HIGH_VALUE, FLAG_PO_MISMATCH, FLAG_ON_HOLD
        FROM {SCORED_VIEW}
        """,
        ttl=0,
    )
    df.columns = [c.upper() for c in df.columns]
    df["AMOUNT_USD"] = df["AMOUNT_USD"].astype(float)
    return df


def fmt_usd(value: float) -> str:
    if abs(value) >= 1_000_000:
        return f"${value / 1_000_000:,.2f}M"
    if abs(value) >= 1_000:
        return f"${value / 1_000:,.0f}K"
    return f"${value:,.0f}"


def page_header(eyebrow: str, title: str, subtitle: str) -> None:
    """Boardroom-style header: eyebrow label, serif headline, one-line takeaway."""
    st.caption(f":blue[**{eyebrow.upper()}**]")
    st.title(title)
    st.markdown(f":gray[{subtitle}]")


def insights_panel(items: list[tuple[str, str]]) -> None:
    """Fabric-style AI insights card. items: (material icon name, markdown text)."""
    with st.container(border=True):
        st.markdown(":blue-badge[:material/auto_awesome: AI insights] :gray[Generated from live Snowflake data]")
        for icon, text in items:
            st.markdown(f":material/{icon}: {text}")


def run_agent(messages: list[dict], agent: str = ORCHESTRATOR) -> dict:
    """Call a Cortex agent (default: orchestrator) via DATA_AGENT_RUN with the full conversation."""
    body = json.dumps(
        {
            "messages": [
                {"role": m["role"], "content": [{"type": "text", "text": m["content"]}]}
                for m in messages
            ]
        }
    )
    # Snowpark qmark binding works in both SiS and local runs (SiS cursors reject %s).
    raw = (
        get_conn()
        .session()
        .sql("SELECT SNOWFLAKE.CORTEX.DATA_AGENT_RUN(?, ?)", params=[agent, body])
        .collect()[0][0]
    )
    return json.loads(raw)


def parse_agent_response(resp: dict) -> tuple[str, list[str]]:
    """Return final answer text and the list of specialist agents that were routed to."""
    texts, routes = [], []
    for item in resp.get("content", []):
        kind = item.get("type")
        if kind == "text":
            texts.append(item.get("text", ""))
        elif kind == "tool_use":
            tool = item.get("tool_use", {})
            inp = tool.get("input", {}) or {}
            if tool.get("name") == "agent_router" and inp.get("display_name"):
                routes.append(f"{inp['display_name']}: {inp.get('query', '')}")
            else:
                routes.append(tool.get("name", "tool"))
    return "\n\n".join(t for t in texts if t), routes
