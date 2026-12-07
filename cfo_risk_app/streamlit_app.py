import streamlit as st

st.set_page_config(page_title="Agentic R2R close", page_icon=":material/account_balance:", layout="wide")

pages = st.navigation(
    {
        "Financial close (R2R)": [
            st.Page("app_pages/r2r_close.py", title="Close & reconciliation", icon=":material/balance:", default=True),
            st.Page("app_pages/r2r_copilot.py", title="R2R copilot", icon=":material/smart_toy:"),
            st.Page("app_pages/r2r_efficiency.py", title="Efficiency", icon=":material/speed:"),
        ],
    }
)

with st.sidebar:
    st.markdown("**Agentic R2R close**")
    st.caption("Financial close & reconciliation · powered by Snowflake Cortex agents")
    st.caption(":material/ac_unit: Snowflake native · `CFO_AGENTIC_DM.R2R`")

pages.run()
