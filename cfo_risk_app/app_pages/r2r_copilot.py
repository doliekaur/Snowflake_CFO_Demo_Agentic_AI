import streamlit as st

from common import page_header, parse_agent_response, stream_agent

R2R_AGENT = "CFO_AGENTIC_DM.R2R.R2R_CLOSE_AGENT"

page_header(
    "Financial close · Cortex agent",
    "R2R copilot",
    "Ask about reconciliation breaks, root causes, adjustment entries and balance lineage.",
)

if "r2r_messages" not in st.session_state:
    st.session_state.r2r_messages = []

SAMPLES = [
    "Why does Cash Main account not reconcile?",
    "Explain root cause for RB1003.",
    "Generate adjustment entries.",
    "Show unresolved breaks above materiality threshold.",
    "Show complete balance lineage.",
]

with st.container(horizontal=True):
    for i, q in enumerate(SAMPLES):
        if st.button(q, key=f"r2r_sample_{i}", icon=":material/auto_awesome:"):
            st.session_state.r2r_pending = q
    if st.button("Clear chat", icon=":material/delete:", key="r2r_clear"):
        st.session_state.r2r_messages = []

for msg in st.session_state.r2r_messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("routes"):
            with st.expander("Tools used", icon=":material/hub:"):
                for r in msg["routes"]:
                    st.write(r)

prompt = st.chat_input("Ask about the financial close", submit_mode="disable") or st.session_state.pop("r2r_pending", None)
if prompt:
    st.session_state.r2r_messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        status = st.status("Querying R2R close agent...")
        history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.r2r_messages]
        result: dict = {}
        try:
            streamed = st.write_stream(stream_agent(history, result, agent=R2R_AGENT))
            answer, routes = parse_agent_response(result["response"])
            answer = answer or streamed
            with status:
                for r in routes:
                    st.write(r)
            status.update(label="Tools used", state="complete")
        except Exception as exc:
            answer, routes = f"The agent call failed: {exc}", []
            st.markdown(answer)
            status.update(label="Agent error", state="error")

    st.session_state.r2r_messages.append({"role": "assistant", "content": answer, "routes": routes})
