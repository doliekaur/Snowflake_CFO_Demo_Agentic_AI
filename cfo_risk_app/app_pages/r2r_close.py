import pandas as pd
import streamlit as st

from common import fmt_usd, get_conn, insights_panel, page_header

R2R = "CFO_AGENTIC_DM.R2R"


@st.cache_data(ttl=300)
def load(table: str, order: str = "") -> pd.DataFrame:
    df = get_conn().query(f"SELECT * FROM {R2R}.{table} {order}", ttl=0)
    df.columns = [c.upper() for c in df.columns]
    return df


acct = load("ACCOUNT_RECON_PRIORITY", "ORDER BY RECON_PRIORITY")
brk = load("ROOT_CAUSE_ANALYSIS", "ORDER BY AMOUNT DESC")
je = load("JE_APPROVAL_ROUTING", "ORDER BY AMOUNT DESC")
for df in (acct, brk, je):
    for c in ("AMOUNT", "ENDING_BALANCE", "CASH_IMPACT"):
        if c in df:
            df[c] = df[c].astype(float)

with st.sidebar:
    materiality = st.number_input("Materiality threshold (USD)", value=10000, step=5000)
    if st.button("Run R2R agent chain", icon=":material/play_arrow:", type="primary"):
        with st.spinner("Running Discover, Lineage, Monitoring, Root Cause, Resolution, Escalation..."):
            msg = get_conn().session().sql(f"CALL {R2R}.RUN_R2R_CHAIN()").collect()[0][0]
        load.clear()
        st.toast(msg, icon=":material/check_circle:")
        st.rerun()

material = brk[brk["AMOUNT"] >= materiality]
page_header(
    "Financial close · Record to report",
    "Close & reconciliation",
    f"{len(brk)} open breaks ({fmt_usd(brk['AMOUNT'].sum())}) across {len(acct)} accounts; "
    f"{len(material)} exceed the {fmt_usd(materiality)} materiality threshold.",
)

st.markdown(
    ":blue-badge[:material/inventory: Discover] :blue-badge[:material/account_tree: Lineage] "
    ":blue-badge[:material/radar: Monitoring] :gray[parallel] :material/arrow_forward: "
    ":orange-badge[:material/psychology: Root cause] :material/arrow_forward: "
    ":orange-badge[:material/edit_note: Resolution] :material/arrow_forward: "
    ":orange-badge[:material/gavel: Escalation] :gray[sequential]"
)

insights = []
if len(brk):
    top = brk.iloc[0]
    insights.append(("priority_high", f"**{top['BREAK_ID']}** ({top['ROOT_CAUSE']}, {fmt_usd(top['AMOUNT'])}) "
                                      "is the largest open break on Cash Main."))
ctrl = je[je["APPROVAL_ROUTE"] == "Controller"]
if len(ctrl):
    insights.append(("gavel", f"**{len(ctrl)} journal entries** ({fmt_usd(ctrl['AMOUNT'].sum())}) need Controller sign-off."))
auto = je[je["APPROVAL_ROUTE"] == "Auto Approve"]
insights.append(("bolt", f"**{len(auto)} of {len(je)}** proposed entries were auto-approved under $10K."))
insights_panel(insights)

cols = st.columns(4)
cols[0].metric("Reconciliation coverage", f"{len(acct)}/{len(acct)}", border=True, help="Accounts inventoried by Discover")
cols[1].metric("Open breaks", fmt_usd(brk["AMOUNT"].sum()), border=True, help=f"{len(brk)} breaks")
cols[2].metric("Proposed adjustments", fmt_usd(je["AMOUNT"].sum()), border=True, help=f"{len(je)} journal entries")
cols[3].metric("Pending approval", f"{int((je['APPROVAL_STATUS'] == 'PENDING').sum())}", border=True)

st.markdown(
    """
<style>
div[data-baseweb="tab-list"] {
    gap: .5rem; padding: .45rem; border-radius: 14px;
    background: linear-gradient(90deg, #EAF6FC 0%, #F4F8FB 100%); border: 1px solid #D6E9F3;
}
div[data-baseweb="tab-list"] button[role="tab"] {
    padding: .7rem 1.3rem; border-radius: 10px; background: #FFFFFF;
    border: 1px solid #E2ECF2; transition: all .15s ease-in-out;
}
div[data-baseweb="tab-list"] button[role="tab"] p { font-weight: 600; font-size: 1.2rem; color: #11567F; }
div[data-baseweb="tab-list"] button[role="tab"] [data-testid="stIconMaterial"] { font-size: 1.4rem; }
div[data-baseweb="tab-list"] button[role="tab"]:hover { border-color: #29B5E8; box-shadow: 0 2px 6px rgba(41,181,232,.18); }
div[data-baseweb="tab-list"] button[role="tab"][aria-selected="true"] {
    background: linear-gradient(135deg, #29B5E8 0%, #11567F 100%); border-color: transparent;
    box-shadow: 0 3px 10px rgba(17,86,127,.28);
}
div[data-baseweb="tab-list"] button[role="tab"][aria-selected="true"] p,
div[data-baseweb="tab-list"] button[role="tab"][aria-selected="true"] span { color: #FFFFFF; }
div[data-baseweb="tab-highlight"], div[data-baseweb="tab-border"] { display: none; }
</style>
""",
    unsafe_allow_html=True,
)

tabs = st.tabs([":material/inventory: Discover", ":material/account_tree: Lineage", ":material/radar: Monitoring",
                ":material/psychology: Root cause", ":material/edit_note: Resolution", ":material/gavel: Escalation"])

USD = "$%,.0f"
RISK_COLOR = {"HIGH": "red", "MEDIUM": "orange", "LOW": "green"}
CAUSE_STYLE = {
    "Timing Difference": ("orange", "schedule"),
    "Duplicate Posting": ("violet", "content_copy"),
    "Missing Posting": ("red", "help"),
    "Mapping Error": ("blue", "alt_route"),
    "FX Variance": ("green", "currency_exchange"),
}
ROUTE_STYLE = {
    "Auto Approve": ("green", "bolt", "Under $10K"),
    "Finance Manager": ("orange", "person", "$10K to $100K"),
    "Controller": ("red", "shield_person", "Over $100K"),
}


def agent_card(icon: str, name: str, stage: str, role: str, inputs: str, output: str) -> None:
    """Header card describing what an agent does and which tables it reads and writes."""
    stage_badge = ":blue-badge[Stage 1 · parallel]" if stage == "parallel" else ":orange-badge[Stage 2 · sequential]"
    with st.container(border=True):
        st.markdown(f"### :material/{icon}: {name} agent &nbsp; {stage_badge}")
        st.markdown(f":gray[{role}]")
        st.markdown(f":material/input: **Reads** `{inputs}` &nbsp;&nbsp; :material/output: **Writes** `{output}`")


with tabs[0]:
    agent_card("inventory", "Discover", "parallel",
               "Inventories balance sheet accounts, scores risk, assigns owners and prioritizes reconciliations.",
               "ACCOUNT_MASTER, GL_BALANCES", "ACCOUNT_RECON_PRIORITY")
    high = acct[acct["RISK_RATING"] == "HIGH"]
    m = st.columns(3)
    m[0].metric("Accounts inventoried", len(acct), border=True)
    m[1].metric("High risk accounts", len(high), border=True)
    m[2].metric("Balance under review", fmt_usd(acct["ENDING_BALANCE"].sum()), border=True)

    left, right = st.columns([3, 2])
    with left.container(border=True):
        st.markdown("**Reconciliation queue** :gray[· ranked by risk score]")
        view = acct.assign(RISK=acct["RISK_RATING"].map(lambda r: f"{r.title()}"))
        st.dataframe(
            view[["RECON_PRIORITY", "ACCOUNT_NAME", "OWNER", "RISK", "ENDING_BALANCE", "RISK_SCORE"]],
            hide_index=True, use_container_width=True,
            column_config={
                "RECON_PRIORITY": st.column_config.NumberColumn("#", width="small"),
                "ACCOUNT_NAME": "Account", "OWNER": "Owner", "RISK": "Risk rating",
                "ENDING_BALANCE": st.column_config.NumberColumn("Balance", format=USD),
                "RISK_SCORE": st.column_config.ProgressColumn("Risk score", min_value=0, max_value=100, format="%d"),
            },
        )
    with right.container(border=True):
        st.markdown("**Ownership**")
        for _, r in acct.iterrows():
            color = RISK_COLOR.get(r["RISK_RATING"], "gray")
            st.markdown(f":{color}-badge[{r['RISK_RATING'].title()}] **{r['ACCOUNT_NAME']}** :gray[· {r['OWNER']}]")

with tabs[1]:
    agent_card("account_tree", "Lineage", "parallel",
               "Traces balances from source systems through each transformation to the trial balance.",
               "TRANSACTION_LINEAGE", "BALANCE_LINEAGE_VIEW")
    lin = load("BALANCE_LINEAGE_VIEW", "ORDER BY TRANSACTION_ID, HOP_SEQ")
    for txn, hops in lin.groupby("TRANSACTION_ID"):
        with st.container(border=True):
            st.markdown(f"**Transaction {txn}** :gray[· {len(hops)} hops · audit ready]")
            systems = list(hops["SOURCE_SYSTEM"]) + [hops["TARGET_SYSTEM"].iloc[-1]]
            flow = st.columns(len(systems) * 2 - 1)
            for i, sysname in enumerate(systems):
                with flow[i * 2].container(border=True):
                    st.markdown(f"<div style='text-align:center'><b>{sysname}</b></div>", unsafe_allow_html=True)
                if i < len(hops):
                    flow[i * 2 + 1].markdown(
                        "<div style='text-align:center;font-size:1.6rem;padding-top:.4rem'>&rarr;</div>",
                        unsafe_allow_html=True)
            for _, h in hops.iterrows():
                st.markdown(f":blue-badge[Hop {h['HOP_SEQ']}] **{h['SOURCE_SYSTEM']} → {h['TARGET_SYSTEM']}** "
                            f":gray[{h['TRANSFORMATION']}]")

with tabs[2]:
    agent_card("radar", "Monitoring", "parallel",
               "Continuously reconciles bank and GL records, detecting timing differences, duplicates and missing postings.",
               "BANK_STATEMENTS, GL_TRANSACTIONS", "RECON_BREAKS")
    bank, gl, rb = load("BANK_STATEMENTS"), load("GL_TRANSACTIONS"), load("RECON_BREAKS")
    for df in (bank, gl, rb):
        df["AMOUNT"] = df["AMOUNT"].astype(float)
    m = st.columns(4)
    m[0].metric("Bank total", fmt_usd(bank["AMOUNT"].sum()), border=True)
    m[1].metric("GL total", fmt_usd(gl["AMOUNT"].sum()), border=True)
    m[2].metric("Net difference", fmt_usd(bank["AMOUNT"].sum() - gl["AMOUNT"].sum()), border=True)
    m[3].metric("Breaks detected", len(rb), border=True)

    left, right = st.columns(2)
    txn_cfg = {"TXN_ID": "Txn", "TXN_DATE": "Date", "POSTING_DATE": "Posted",
               "AMOUNT": st.column_config.NumberColumn("Amount", format=USD)}
    with left.container(border=True):
        st.markdown(":material/account_balance: **Bank statements**")
        st.dataframe(bank, hide_index=True, use_container_width=True, column_config=txn_cfg)
    with right.container(border=True):
        st.markdown(":material/menu_book: **GL transactions**")
        st.dataframe(gl, hide_index=True, use_container_width=True, column_config=txn_cfg)
    with st.container(border=True):
        st.markdown(":material/report: **Detected breaks**")
        st.dataframe(
            rb[["BREAK_ID", "DETECTION_TYPE", "BANK_TXN", "GL_TXN", "TXN_DATE", "POSTING_DATE", "AMOUNT", "STATUS"]],
            hide_index=True, use_container_width=True,
            column_config={"BREAK_ID": "Break", "DETECTION_TYPE": "Detected as", "BANK_TXN": "Bank txn",
                           "GL_TXN": "GL txn", "TXN_DATE": "Bank date", "POSTING_DATE": "GL date",
                           "AMOUNT": st.column_config.NumberColumn("Amount", format=USD), "STATUS": "Status"},
        )

with tabs[3]:
    agent_card("psychology", "Root cause", "sequential",
               "Classifies each break as Timing Difference, Duplicate Posting, Missing Posting, Mapping Error or FX Variance.",
               "RECON_BREAKS", "ROOT_CAUSE_ANALYSIS")
    by_cause = brk.groupby("ROOT_CAUSE", as_index=False)["AMOUNT"].sum()
    with st.container(border=True):
        st.markdown("**Break amount by root cause**")
        st.bar_chart(by_cause.set_index("ROOT_CAUSE"), y="AMOUNT", horizontal=True, x_label="Amount (USD)", y_label="",
                     height=180)
    cards = st.columns(max(len(brk), 1))
    for col, (_, row) in zip(cards, brk.iterrows()):
        color, icon = CAUSE_STYLE.get(row["ROOT_CAUSE"], ("gray", "help"))
        with col.container(border=True, height="stretch"):
            st.markdown(f":{color}-badge[:material/{icon}: {row['ROOT_CAUSE']}]")
            st.markdown(f"### {row['BREAK_ID']}")
            st.markdown(f"**{fmt_usd(row['AMOUNT'])}** &nbsp; "
                        + (":red-badge[Material]" if row["AMOUNT"] >= materiality else ":gray-badge[Below threshold]"))
            st.caption(str(row["EXPLANATION"]).strip())

with tabs[4]:
    agent_card("edit_note", "Resolution", "sequential",
               "Generates proposed journal entries with supporting rationale and expected financial impact.",
               "ROOT_CAUSE_ANALYSIS", "PROPOSED_JE")
    m = st.columns(3)
    m[0].metric("Proposed entries", len(je), border=True)
    m[1].metric("Agent generated", int((je["SOURCE"] == "AGENT").sum()), border=True)
    m[2].metric("Net cash impact", fmt_usd(je["CASH_IMPACT"].fillna(0).sum()), border=True)
    for _, r in je.iterrows():
        src = ":blue-badge[:material/smart_toy: Agent]" if r["SOURCE"] == "AGENT" else ":gray-badge[Manual]"
        with st.container(border=True):
            c1, c2, c3 = st.columns([2, 3, 1.2])
            c1.markdown(f"**{r['JE_ID']}** &nbsp; {src}")
            c1.caption(f"Break {r['BREAK_ID']}" if pd.notna(r["BREAK_ID"]) else "Not linked to a break")
            c2.markdown(f":green[**Dr**] {r['DR_ACCOUNT']}  \n:red[**Cr**] {r['CR_ACCOUNT']}")
            c2.caption(r["RATIONALE"])
            c3.metric("Amount", fmt_usd(r["AMOUNT"]))

with tabs[5]:
    agent_card("gavel", "Escalation", "sequential",
               "Applies approval routing rules to every proposed entry.",
               "PROPOSED_JE", "JE_APPROVAL_ROUTING")
    lanes = st.columns(3)
    for lane, route in zip(lanes, ["Auto Approve", "Finance Manager", "Controller"]):
        color, icon, rule = ROUTE_STYLE[route]
        sub = je[je["APPROVAL_ROUTE"] == route]
        with lane.container(border=True, height="stretch"):
            st.markdown(f"#### :{color}[:material/{icon}: {route}]")
            st.caption(rule)
            st.metric("Total", fmt_usd(sub["AMOUNT"].sum()), f"{len(sub)} entries", delta_color="off")
            for _, r in sub.iterrows():
                status = ":green-badge[Approved]" if r["APPROVAL_STATUS"] == "APPROVED" else ":orange-badge[Pending]"
                with st.container(border=True):
                    st.markdown(f"**{r['JE_ID']}** · {fmt_usd(r['AMOUNT'])}  \n{status}")
                    st.caption(f"Dr {r['DR_ACCOUNT']} / Cr {r['CR_ACCOUNT']}")
            if sub.empty:
                st.caption("No entries in this lane.")

