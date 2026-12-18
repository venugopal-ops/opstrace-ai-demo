"""
OpsTrace AI - placeholder for pages that are not built yet (Phase 3a).
"""

import streamlit as st

import ui


def make_page(title, step, description):
    """Return a small page function that says what the page will show, and in which step."""
    def page():
        ui.page_header(title)
        st.markdown(
            f'<div class="ot-card"><div class="ot-label">Coming in step {step}</div>'
            f"{description}<br><span style='font-size:.82rem'>Placeholder page: no figures are shown yet.</span></div>",
            unsafe_allow_html=True,
        )
    return page
