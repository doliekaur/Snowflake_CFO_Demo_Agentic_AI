import json
import os

import pandas as pd
import requests
import streamlit as st

SCORED_VIEW = "CFO_AGENTIC_DM.GOLD.INVOICE_RISK_SCORED_VW"
ORCHESTRATOR = "CFO_AGENTIC_DM.AGENTS.CFO_ORCHESTRATOR_AGENT"
APPROVERS = "CFO_AGENTIC_DM.R2R.APPROVERS"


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


def load_viewer_level() -> None:
    """Store the viewer's identity and approval level (from R2R.APPROVERS) in session state.

    The viewer is identified via st.user; with no identity or no active APPROVERS row, the level is None.
    """
    try:
        info = st.user.to_dict()
    except Exception:
        info = {}
    ids = [str(info[k]).upper() for k in ("user_name", "login_name", "email") if info.get(k)]
    st.session_state.viewer_identity = ids[0] if ids else None
    st.session_state.approver_user, st.session_state.approver_level = None, None
    if not ids:
        return
    marks = ", ".join("?" * len(ids))
    rows = get_conn().session().sql(
        f"SELECT user_name, approval_level FROM {APPROVERS} WHERE active AND UPPER(user_name) IN ({marks})",
        params=ids,
    ).collect()
    if rows:
        st.session_state.approver_user, st.session_state.approver_level = rows[0][0], rows[0][1]


def fmt_usd(value: float) -> str:
    if abs(value) >= 1_000_000:
        return f"${value / 1_000_000:,.2f}M"
    if abs(value) >= 1_000:
        return f"${value / 1_000:,.1f}K"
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


def _agent_body(messages: list[dict]) -> str:
    return json.dumps(
        {
            "messages": [
                {"role": m["role"], "content": [{"type": "text", "text": m["content"]}]}
                for m in messages
            ]
        }
    )


def run_agent(messages: list[dict], agent: str = ORCHESTRATOR) -> dict:
    """Call a Cortex agent (default: orchestrator) via DATA_AGENT_RUN with the full conversation."""
    body = _agent_body(messages)
    # Snowpark qmark binding works in both SiS and local runs (SiS cursors reject %s).
    raw = (
        get_conn()
        .session()
        .sql("SELECT SNOWFLAKE.CORTEX.DATA_AGENT_RUN(?, ?)", params=[agent, body])
        .collect()[0][0]
    )
    return json.loads(raw)


def _stream_agent_rest(messages: list[dict], agent: str, result: dict, on_event=None):
    """Yield answer text deltas from the Cortex Agents REST :run endpoint (SSE).

    The final full response (same shape as DATA_AGENT_RUN output) is stored in result["response"].
    If given, on_event(event_name, data) is called for every parsed SSE event.
    """
    raw = get_conn().raw_connection
    db, schema, name = agent.split(".")
    url = f"https://{raw.host}/api/v2/databases/{db}/schemas/{schema}/agents/{name}:run"
    headers = {
        "Authorization": f'Snowflake Token="{raw.rest.token}"',
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
    }
    with requests.post(url, headers=headers, data=_agent_body(messages), stream=True, timeout=(10, 600)) as resp:
        resp.raise_for_status()
        resp.encoding = "utf-8"
        event, data_lines = None, []
        for line in resp.iter_lines(decode_unicode=True):
            if line is None:
                continue
            if line.startswith("event:"):
                event = line[len("event:"):].strip()
                continue
            if line.startswith("data:"):
                data_lines.append(line[len("data:"):].lstrip())
                continue
            if line:
                continue
            # Blank line terminates an SSE event; data may span several data: lines.
            payload, data_lines = "\n".join(data_lines), []
            current, event = event, None
            if not payload:
                continue
            try:
                data = json.loads(payload)
            except ValueError:
                continue  # non-JSON sentinels such as [DONE]
            if on_event:
                on_event(current, data)
            if current == "response.text.delta":
                yield data.get("text", "")
            elif current == "response":
                result["response"] = data
            elif current == "error":
                raise RuntimeError(data.get("message", "Agent stream error"))


def stream_agent(messages: list[dict], result: dict, agent: str = ORCHESTRATOR, on_event=None):
    """Stream an agent answer for st.write_stream; fall back to DATA_AGENT_RUN if streaming is unavailable.

    After the generator is exhausted, result["response"] holds the full agent response.
    """
    chunks = []
    try:
        for chunk in _stream_agent_rest(messages, agent, result, on_event):
            chunks.append(chunk)
            yield chunk
    except Exception:
        if chunks:
            raise
        result.clear()
    if "response" in result:
        return
    if chunks:
        result["response"] = {"content": [{"type": "text", "text": "".join(chunks)}]}
        return
    result["response"] = run_agent(messages, agent=agent)
    yield parse_agent_response(result["response"])[0]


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
