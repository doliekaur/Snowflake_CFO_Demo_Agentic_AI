import pandas as pd
import streamlit as st

from common import fmt_usd, insights_panel, load_invoices, page_header

df = load_invoices()
open_df = df[df["IS_OPEN"]]
high = open_df[open_df["RISK_LEVEL"] == "High"]
due3 = open_df[open_df["FLAG_DUE_SOON"]]
delays = open_df[open_df["FLAG_APPROVAL_DELAY"]]

total_exp = open_df["AMOUNT_USD"].sum()
high_exp = high["AMOUNT_USD"].sum()
high_share = high_exp / total_exp if total_exp else 0

page_header(
    "Board briefing · Accounts payable",
    "Payment risk at a glance",
    f"{high_share:.0%} of open exposure ({fmt_usd(high_exp)}) sits in high risk invoices that need CFO attention.",
)

FLAGS = {
    "Approval delay": "FLAG_APPROVAL_DELAY",
    "PO mismatch": "FLAG_PO_MISMATCH",
    "High value": "FLAG_HIGH_VALUE",
    "Due within 3 days": "FLAG_DUE_SOON",
    "On hold": "FLAG_ON_HOLD",
}
drivers = pd.DataFrame(
    {
        "Driver": list(FLAGS),
        "Invoices": [int(open_df[c].sum()) for c in FLAGS.values()],
        "Exposure USD": [open_df.loc[open_df[c], "AMOUNT_USD"].sum() for c in FLAGS.values()],
    }
).sort_values("Exposure USD", ascending=False)
vend = (
    high.groupby("VENDOR_NAME", as_index=False)["AMOUNT_USD"].sum()
    .sort_values("AMOUNT_USD", ascending=False)
)

insights = []
if len(drivers):
    top = drivers.iloc[0]
    insights.append(("trending_up", f"**{top['Driver']}** is the largest risk driver: "
                                    f"{top['Invoices']} invoices, {fmt_usd(top['Exposure USD'])} exposed."))
if len(vend):
    v = vend.iloc[0]
    share = v["AMOUNT_USD"] / high_exp if high_exp else 0
    insights.append(("domain", f"**{v['VENDOR_NAME']}** accounts for {share:.0%} of high risk exposure."))
if len(due3):
    insights.append(("schedule", f"**{len(due3)} invoices** ({fmt_usd(due3['AMOUNT_USD'].sum())}) fall due "
                                 "within 3 days; prioritize approvals to avoid late payment."))
if len(delays):
    insights.append(("hourglass_top", f"**{len(delays)} invoices** have waited more than 7 days for approval."))
insights_panel(insights)

cols = st.columns(4)
cols[0].metric("Total open exposure", fmt_usd(total_exp), border=True, help=f"{len(open_df)} open invoices")
cols[1].metric("High risk exposure", fmt_usd(high_exp), border=True,
               help=f"{len(high)} high risk invoices (score 80+)")
cols[2].metric("Due within 3 days", f"{len(due3)}", border=True, help=f"{fmt_usd(due3['AMOUNT_USD'].sum())} due")
cols[3].metric("Approval bottlenecks", f"{len(delays)}", border=True,
               help="Open invoices pending approval more than 7 days")

left, right = st.columns(2)
with left:
    with st.container(border=True):
        st.subheader("Exposure concentrates in the high risk tier")
        by_level = (
            open_df.groupby("RISK_LEVEL", as_index=False)["AMOUNT_USD"].sum()
            .set_index("RISK_LEVEL").reindex(["High", "Medium", "Low"]).fillna(0)
        )
        st.bar_chart(by_level, y="AMOUNT_USD", y_label="Open exposure (USD)", x_label="Risk level")

with right:
    with st.container(border=True):
        st.subheader("What is driving the risk")
        st.dataframe(
            drivers, hide_index=True,
            column_config={
                "Exposure USD": st.column_config.ProgressColumn(
                    "Exposure", format="$%,.0f", min_value=0, max_value=float(drivers["Exposure USD"].max() or 1)
                ),
            },
        )

with st.container(border=True):
    st.subheader(":material/priority_high: Escalate these high risk invoices first")
    st.dataframe(
        high.sort_values(["RISK_SCORE", "AMOUNT_USD"], ascending=False)[
            ["INVOICE_ID", "VENDOR_NAME", "AMOUNT_USD", "RISK_SCORE", "ROOT_CAUSE", "DAYS_PENDING", "DUE_IN_DAYS", "APPROVER"]
        ],
        hide_index=True,
        column_config={
            "INVOICE_ID": "Invoice",
            "VENDOR_NAME": "Vendor",
            "AMOUNT_USD": st.column_config.NumberColumn("Amount", format="$%,.0f"),
            "RISK_SCORE": st.column_config.ProgressColumn("Risk score", min_value=0, max_value=145, format="%d"),
            "ROOT_CAUSE": "Root cause",
            "DAYS_PENDING": "Days pending",
            "DUE_IN_DAYS": "Due in (days)",
            "APPROVER": "Approver",
        },
    )

with st.container(border=True):
    st.subheader("A few vendors hold most high risk exposure")
    st.bar_chart(vend.set_index("VENDOR_NAME"), y="AMOUNT_USD", y_label="High risk exposure (USD)",
                 x_label="Vendor", horizontal=True)
