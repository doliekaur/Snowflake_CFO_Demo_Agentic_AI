import pandas as pd
import streamlit as st

from common import get_conn, page_header

R2R = "CFO_AGENTIC_DM.R2R"


@st.cache_data(ttl=300)
def count(table: str) -> int:
    return int(get_conn().query(f"SELECT COUNT(*) AS N FROM {R2R}.{table}", ttl=0).iloc[0, 0])


n_acct, n_brk, n_je = (count(t) for t in ("ACCOUNT_RECON_PRIORITY", "ROOT_CAUSE_ANALYSIS", "JE_APPROVAL_ROUTING"))

page_header(
    "Financial close · Business value",
    "Efficiency",
    "Effort to close this period under three operating models. Task times are benchmark assumptions "
    "(editable below) multiplied by this period's actual workload.",
)
st.markdown(":gray-badge[:material/person: Manual] :blue-badge[:material/auto_awesome: AI-assisted] "
            ":violet-badge[:material/hub: Multi-agent]")

# Minutes per unit of work: (step, workload driver, units, manual, AI-assisted single model, multi-agent)
defaults = pd.DataFrame(
    [
        ("Discover", "accounts", n_acct, 45, 20, 1),
        ("Lineage", "accounts", n_acct, 60, 30, 1),
        ("Monitoring", "accounts", n_acct, 120, 45, 2),
        ("Root cause", "breaks", n_brk, 180, 45, 2),
        ("Resolution", "journal entries", n_je, 60, 25, 1),
        ("Escalation", "journal entries", n_je, 30, 20, 1),
    ],
    columns=["STEP", "DRIVER", "UNITS", "MANUAL_MIN", "AI_MIN", "AGENT_MIN"],
)
with st.expander("Benchmark assumptions (minutes per unit)", icon=":material/tune:"):
    bench = st.data_editor(
        defaults, hide_index=True, use_container_width=True, disabled=["STEP", "DRIVER", "UNITS"],
        column_config={"STEP": "Agent step", "DRIVER": "Per", "UNITS": "Units this period",
                       "MANUAL_MIN": "Manual", "AI_MIN": "AI-assisted", "AGENT_MIN": "Multi-agent"},
    )

hours = pd.DataFrame({
    "Step": bench["STEP"],
    "Manual": bench["UNITS"] * bench["MANUAL_MIN"] / 60,
    "AI-assisted": bench["UNITS"] * bench["AI_MIN"] / 60,
    "Multi-agent": bench["UNITS"] * bench["AGENT_MIN"] / 60,
})
tot = hours[["Manual", "AI-assisted", "Multi-agent"]].sum()
# Multi-agent stage 1 runs in parallel, so elapsed time is the slowest stage-1 step plus the stage-2 chain.
stage1 = hours.loc[hours["Step"].isin(["Discover", "Lineage", "Monitoring"]), "Multi-agent"]
stage2 = hours.loc[~hours["Step"].isin(["Discover", "Lineage", "Monitoring"]), "Multi-agent"]
agent_elapsed = stage1.max() + stage2.sum()
saved = 1 - tot["Multi-agent"] / tot["Manual"] if tot["Manual"] else 0

m = st.columns(4)
m[0].metric("Manual effort", f"{tot['Manual']:.1f} h", border=True)
m[1].metric("AI-assisted effort", f"{tot['AI-assisted']:.1f} h",
            f"-{1 - tot['AI-assisted'] / tot['Manual']:.0%} vs manual", delta_color="inverse", border=True)
m[2].metric("Multi-agent effort", f"{tot['Multi-agent']:.1f} h", f"-{saved:.0%} vs manual",
            delta_color="inverse", border=True)
m[3].metric("Multi-agent elapsed", f"{agent_elapsed * 60:.0f} min", "stage 1 runs in parallel",
            delta_color="off", border=True)

left, right = st.columns([3, 2])
with left.container(border=True):
    st.markdown("**Hours by agent step**")
    st.bar_chart(hours.set_index("Step"), stack=False, y_label="Hours", x_label="",
                 color=["#B0BEC5", "#2CBBAB", "#00204A"])
with right.container(border=True):
    st.markdown("**Operating model comparison**")
    compare = pd.DataFrame(
        {
            "Manual": ["7-10 days", "Sampled (~60%)", "Hours per break", "Spreadsheets & email", "Sequential"],
            "AI-assisted": ["4-5 days", "~80%", "~45 min per break", "Single model, human-driven", "Sequential"],
            "Multi-agent": ["1-2 days", "100%", "Minutes", "Autonomous, rule-based routing", "Parallel + chained"],
        },
        index=["Close cycle", "Reconciliation coverage", "Investigation time", "Approvals", "Execution"],
    )
    st.dataframe(compare, use_container_width=True)
st.caption(":material/info: Close cycle, coverage and investigation targets come from the solution's KPI targets; "
           "the AI-assisted column and per-task minutes are illustrative assumptions, not measured results.")
