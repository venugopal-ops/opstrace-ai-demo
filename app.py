"""
OpsTrace AI - Lending Operations Intelligence: app shell (Phase 3a, Navy & Teal)

This file is the frame around every page: page setup, the logo and the
nine-page menu in five groups (docs/DESIGN.md section 8). Each page's content
lives in the views/ folder. No calculations live here, and nothing reads
ANSWER_KEY.md.

Run from the project folder:
    .\\.venv\\Scripts\\python.exe -m streamlit run app.py
Then open http://localhost:8501 in a browser.
"""

import streamlit as st

import ui
from views.coming_soon import make_page

st.set_page_config(page_title="OpsTrace AI - Lending Operations Intelligence", layout="wide")
st.logo("assets/logo.svg", size="large")


def soon(title, step, description, url_path, icon, default=False):
    return st.Page(make_page(title, step, description), title=title, url_path=url_path,
                   icon=icon, default=default)


pages = {
    "Overview": [
        st.Page("views/business_overview.py", title="Business Overview", url_path="business-overview",
                icon=":material/dashboard:", default=True),
    ],
    "Lending origination & funding": [
        st.Page("views/acquisition.py", title="Acquisition & Application", url_path="acquisition",
                icon=":material/filter_alt:"),
        st.Page("views/underwriting.py", title="Underwriting & Decisioning", url_path="underwriting",
                icon=":material/fact_check:"),
        st.Page("views/funding.py", title="Funding", url_path="funding", icon=":material/payments:"),
    ],
    "Customer & portfolio management": [
        st.Page("views/servicing.py", title="Customer Servicing", url_path="servicing",
                icon=":material/support_agent:"),
        st.Page("views/collections.py", title="Collections & Recovery", url_path="collections",
                icon=":material/account_balance:"),
    ],
    "Business improvement": [
        st.Page("views/opportunities.py", title="Business Opportunities", url_path="opportunities",
                icon=":material/trending_up:"),
    ],
    "Quality & intelligence": [
        st.Page("views/quality_insights.py", title="Quality Insights", url_path="quality-insights",
                icon=":material/verified_user:"),
        st.Page("views/ai_investigation.py", title="AI Investigation", url_path="ai-investigation",
                icon=":material/search:"),                        # Step 11: template brief (no AI yet)
    ],
}

navigation = st.navigation(pages, position="sidebar")
ui.apply_styles()
navigation.run()
