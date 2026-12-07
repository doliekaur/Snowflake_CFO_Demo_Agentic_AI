import streamlit as st

from common import fmt_usd, insights_panel, load_invoices, page_header

page_header(
    "Operations · Invoice level",
    "Risk command center",
    "Filter the invoice book to isolate exposure by vendor, approver and risk tier.",
)

df = load_invoices()

with st.container(border=True):
    c1, c2, c3, c4 = st.columns(4)
    vendors = c1.multiselect("Vendor", sorted(df["VENDOR_NAME"].dropna().unique()))
    levels = c2.pills("Risk level", ["High", "Medium", "Low"], selection_mode="multi", default=["High", "Medium"])
    tiers = c3.multiselect("Vendor risk tier", sorted(df["VENDOR_RISK_TIER"].dropna().unique()))
    approvers = c4.multiselect("Approver", sorted(df["APPROVER"].dropna().unique()))
    open_only = st.toggle("Open invoices only", value=True)

f = df
if vendors:
    f = f[f["VENDOR_NAME"].isin(vendors)]
if levels:
    f = f[f["RISK_LEVEL"].isin(levels)]
if tiers:
    f = f[f["VENDOR_RISK_TIER"].isin(tiers)]
if approvers:
    f = f[f["APPROVER"].isin(approvers)]
if open_only:
    f = f[f["IS_OPEN"]]

appr = (
    f[f["FLAG_APPROVAL_DELAY"]].groupby("APPROVER", as_index=False)
    .agg(delayed_invoices=("INVOICE_ID", "count"), exposure_usd=("AMOUNT_USD", "sum"))
    .sort_values("delayed_invoices", ascending=False)
)

insights = []
if len(f):
    top = f.sort_values(["RISK_SCORE", "AMOUNT_USD"], ascending=False).iloc[0]
    insights.append(("flag", f"Highest risk in this view: **{top['INVOICE_ID']}** ({top['VENDOR_NAME']}, "
                             f"{fmt_usd(top['AMOUNT_USD'])}, score {top['RISK_SCORE']:.0f}). {top['ROOT_CAUSE']}"))
if len(appr):
    a = appr.iloc[0]
    insights.append(("person_alert", f"**{a['APPROVER']}** is the main bottleneck with {a['delayed_invoices']} "
                                     f"delayed invoices ({fmt_usd(a['exposure_usd'])})."))
if not insights:
    insights.append(("info", "No invoices match the current filters."))
insights_panel(insights)

cols = st.columns(3)
cols[0].metric("Invoices", f"{len(f)}", border=True)
cols[1].metric("Exposure", fmt_usd(f["AMOUNT_USD"].sum()), border=True)
cols[2].metric("Average risk score", f"{f['RISK_SCORE'].mean():.0f}" if len(f) else "-", border=True)

with st.container(border=True):
    st.subheader(":material/receipt_long: Invoice book")
    st.dataframe(
        f.sort_values(["RISK_SCORE", "AMOUNT_USD"], ascending=False)[
            ["INVOICE_ID", "VENDOR_NAME", "VENDOR_RISK_TIER", "AMOUNT_USD", "STATUS", "APPROVER", "DAYS_PENDING",
             "MATCH_STATUS", "DUE_IN_DAYS", "RISK_SCORE", "RISK_LEVEL", "ROOT_CAUSE", "RECOMMENDED_ACTION"]
        ],
        hide_index=True,
        column_config={
            "INVOICE_ID": "Invoice",
            "VENDOR_NAME": "Vendor",
            "VENDOR_RISK_TIER": "Vendor tier",
            "AMOUNT_USD": st.column_config.NumberColumn("Amount", format="$%,.0f"),
            "STATUS": "Status",
            "APPROVER": "Approver",
            "DAYS_PENDING": "Days pending",
            "MATCH_STATUS": "PO match",
            "DUE_IN_DAYS": "Due in (days)",
            "RISK_SCORE": st.column_config.ProgressColumn("Risk score", min_value=0, max_value=145, format="%d"),
            "RISK_LEVEL": "Risk level",
            "ROOT_CAUSE": "Root cause",
            "RECOMMENDED_ACTION": "Recommended action",
        },
    )

with st.container(border=True):
    st.subheader(":material/hourglass_top: Approval delays by approver")
    st.dataframe(
        appr, hide_index=True,
        column_config={
            "APPROVER": "Approver",
            "delayed_invoices": "Delayed invoices",
            "exposure_usd": st.column_config.NumberColumn("Exposure", format="$%,.0f"),
        },
    )
