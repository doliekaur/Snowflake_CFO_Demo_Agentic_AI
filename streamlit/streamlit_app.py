import json
import os
import streamlit as st

S = "CFO_AGENTIC_DM.R2R"
st.set_page_config(page_title="Agentic R2R Close", layout="wide")
session = st.connection(
    "snowflake", connection_name=os.getenv("SNOWFLAKE_DEFAULT_CONNECTION_NAME") or "default"
).session()
session.sql("USE WAREHOUSE COMPUTE_WH").collect()


def q(sql, params=None):
    return session.sql(sql, params=params).to_pandas()


st.title("Agentic Record-to-Report Close & Reconciliation")
st.caption("Snowflake Cortex multi-agent pipeline | Period 2025-09")

# Pipeline overview
st.markdown(
    """
**Stage 1 (parallel):** Discover | Lineage | Monitoring &nbsp;&nbsp;→&nbsp;&nbsp;
**Stage 2 (sequential):** Root Cause → Resolution → Escalation
"""
)

with st.sidebar:
    st.header("Controls")
    if st.button("Run full agent chain", type="primary"):
        with st.spinner("Running RUN_R2R_CHAIN()..."):
            res = session.sql(f"CALL {S}.RUN_R2R_CHAIN()").collect()[0][0]
        st.success(res)
    materiality = st.number_input("Materiality threshold ($)", value=10000, step=5000)

je = q(f"SELECT * FROM {S}.JE_APPROVAL_ROUTING")
brk = q(f"SELECT * FROM {S}.ROOT_CAUSE_ANALYSIS")
acct = q(f"SELECT * FROM {S}.ACCOUNT_RECON_PRIORITY ORDER BY RECON_PRIORITY")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Accounts covered", f"{len(acct)} / {len(acct)}", "100% coverage")
c2.metric("Open breaks", len(brk), f"${brk['AMOUNT'].sum():,.0f}")
c3.metric("Proposed JEs", len(je), f"${je['AMOUNT'].sum():,.0f}")
c4.metric("Auto-approved", int((je["APPROVAL_ROUTE"] == "Auto Approve").sum()))

tabs = st.tabs(["1 Discover", "2 Lineage", "3 Monitoring", "4 Root Cause",
                "5 Resolution", "6 Escalation", "Ask the Agent"])

with tabs[0]:
    st.subheader("Account inventory & reconciliation priority")
    st.dataframe(acct, use_container_width=True, hide_index=True)
    st.bar_chart(acct.set_index("ACCOUNT_NAME")["RISK_SCORE"])

with tabs[1]:
    st.subheader("Audit-ready balance lineage")
    lin = q(f"SELECT * FROM {S}.BALANCE_LINEAGE_VIEW ORDER BY TRANSACTION_ID, HOP_SEQ")
    st.code(lin["FULL_PATH"].iloc[0] if len(lin) else "", language=None)
    st.dataframe(lin, use_container_width=True, hide_index=True)

with tabs[2]:
    st.subheader("Bank vs GL reconciliation")
    l, r = st.columns(2)
    l.write("Bank statements")
    l.dataframe(q(f"SELECT * FROM {S}.BANK_STATEMENTS"), hide_index=True)
    r.write("GL transactions")
    r.dataframe(q(f"SELECT * FROM {S}.GL_TRANSACTIONS"), hide_index=True)
    st.write("Detected breaks")
    st.dataframe(q(f"SELECT * FROM {S}.RECON_BREAKS"), use_container_width=True, hide_index=True)

with tabs[3]:
    st.subheader("Root cause classification")
    for _, row in brk.iterrows():
        flag = "[MATERIAL]" if row["AMOUNT"] >= materiality else "[below threshold]"
        with st.expander(f"{flag} {row['BREAK_ID']} | {row['ROOT_CAUSE']} | ${row['AMOUNT']:,.0f}"):
            st.write(row["EXPLANATION"])

with tabs[4]:
    st.subheader("Proposed journal entries")
    st.dataframe(je[["JE_ID", "BREAK_ID", "DR_ACCOUNT", "CR_ACCOUNT", "AMOUNT",
                     "RATIONALE", "CASH_IMPACT", "SOURCE"]],
                 use_container_width=True, hide_index=True)

with tabs[5]:
    st.subheader("Approval routing")
    st.caption("< $10k Auto Approve | $10k-$100k Finance Manager | > $100k Controller")
    for route in ["Controller", "Finance Manager", "Auto Approve"]:
        sub = je[je["APPROVAL_ROUTE"] == route]
        st.markdown(f"**{route}** ({len(sub)})")
        st.dataframe(sub[["JE_ID", "DR_ACCOUNT", "CR_ACCOUNT", "AMOUNT", "APPROVAL_STATUS"]],
                     use_container_width=True, hide_index=True)

with tabs[6]:
    st.subheader("Ask the R2R agent")
    samples = ["Why does Cash Main account not reconcile?",
               "Explain root cause for RB1003.",
               "Show unresolved breaks above materiality threshold.",
               "Show complete balance lineage."]
    question = st.selectbox("Sample questions", samples)
    question = st.text_input("Or type your own", value=question)
    if st.button("Ask"):
        with st.spinner("Searching evidence and reasoning..."):
            search = session.sql(
                "SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW(?, ?)",
                params=[f"{S}.R2R_EVIDENCE_SEARCH",
                        json.dumps({"query": question, "columns": ["content", "doc_type"], "limit": 6})],
            ).collect()[0][0]
            evidence = "\n".join(r["content"] for r in json.loads(search)["results"])
            context = (
                f"Materiality threshold: {materiality}\n"
                f"Breaks:\n{brk[['BREAK_ID','ROOT_CAUSE','AMOUNT','STATUS']].to_csv(index=False)}\n"
                f"Proposed JEs:\n{je[['JE_ID','BREAK_ID','DR_ACCOUNT','CR_ACCOUNT','AMOUNT','APPROVAL_ROUTE']].to_csv(index=False)}\n"
                f"Evidence:\n{evidence}"
            )
            prompt = ("You are a finance controller assistant. Answer concisely using only the context; "
                      f"cite break and JE IDs.\n\nContext:\n{context}\n\nQuestion: {question}")
            answer = session.sql("SELECT AI_COMPLETE('mistral-large2', ?)", params=[prompt]).collect()[0][0]
        st.markdown(answer)
        with st.expander("Retrieved evidence (Cortex Search)"):
            st.text(evidence)
