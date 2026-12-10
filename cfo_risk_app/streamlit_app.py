import streamlit as st

from common import load_viewer_level

st.set_page_config(page_title="Agentic R2R close", page_icon=":material/account_balance:", layout="wide")
st.logo("static/spaulding_ridge_logo_white.svg", size="large", link="https://spauldingridge.com/")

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
    st.caption("Delivered by Spaulding Ridge")
    if "approver_level" not in st.session_state:
        load_viewer_level()
    level = st.session_state.approver_level
    who = st.session_state.viewer_identity or "unknown viewer"
    st.caption(f":material/person: Signed in as **{who}**"
               + (f" · {level.replace('_', ' ').title()} approver" if level else ""))

pages.run()
