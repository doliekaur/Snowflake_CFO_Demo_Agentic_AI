import streamlit as st

from common import page_header, parse_agent_response, stream_agent

page_header(
    "Intelligence · Cortex agents",
    "AI copilot",
    "Ask in plain English. The orchestrator routes to Detector, Analyst, Advisor and Summary agents.",
)
st.markdown(
    ":blue-badge[:material/radar: Monitor] :blue-badge[:material/search: Detect] "
    ":blue-badge[:material/psychology: Explain] :blue-badge[:material/lightbulb: Recommend] "
    ":blue-badge[:material/summarize: Summarize]"
)

if "messages" not in st.session_state:
    st.session_state.messages = []

SAMPLES = [
    "What invoices should I worry about today?",
    "How much cash is exposed to high-risk invoices?",
    "Why is INV1055 high risk and what should we do?",
    "Generate a CFO AP risk summary.",
]

with st.container(horizontal=True):
    for i, q in enumerate(SAMPLES):
        if st.button(q, key=f"sample_{i}", icon=":material/auto_awesome:"):
            st.session_state.pending = q
    if st.button("Clear chat", icon=":material/delete:", key="clear"):
        st.session_state.messages = []

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("routes"):
            with st.expander("Agents used", icon=":material/hub:"):
                for r in msg["routes"]:
                    st.write(r)

prompt = st.chat_input("Ask about invoice payment risk", submit_mode="disable") or st.session_state.pop("pending", None)
if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        status = st.status("Routing to specialist agents...")
        history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.messages]
        result: dict = {}
        try:
            streamed = st.write_stream(stream_agent(history, result))
            answer, routes = parse_agent_response(result["response"])
            answer = answer or streamed
            with status:
                for r in routes:
                    st.write(r)
            status.update(label="Agents used", state="complete")
        except Exception as exc:
            answer, routes = f"The agent call failed: {exc}", []
            st.markdown(answer)
            status.update(label="Agent error", state="error")

    st.session_state.messages.append({"role": "assistant", "content": answer, "routes": routes})
