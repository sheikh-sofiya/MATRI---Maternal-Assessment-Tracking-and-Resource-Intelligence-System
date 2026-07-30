from __future__ import annotations

import streamlit as st

st.set_page_config(
    page_title="MATRI - Maternal Assessment & Tracking Resource Intelligence",
    page_icon="🤰",
    layout="wide",
    initial_sidebar_state="collapsed",
)

from services import database_service as db
from ui.auth_ui import render_auth
from ui.beneficiary_ui import render as render_beneficiary
from ui.field_worker_ui import render as render_field_worker
from ui.global_dialogs import render_requested_dialogs
from ui.health_official_ui import render as render_health_official
from ui.styles import apply_styles
from utils.session_manager import initialize_session


def main() -> None:
    apply_styles()
    initialize_session()
    try:
        db.initialize_database()
    except Exception as exc:
        st.error(f"MATRI could not initialize its persistent database safely: {exc}")
        st.stop()

    if not st.session_state.authenticated or not st.session_state.user:
        render_auth()
        return

    user = st.session_state.user
    # Dialogs are requested by the compact header. The first-login location
    # prompt is also opened here so directions can use the user's own origin.
    render_requested_dialogs(user, st.session_state.language)

    if user["role"] == "beneficiary":
        render_beneficiary(user)
    elif user["role"] == "field_worker":
        render_field_worker(user)
    elif user["role"] == "health_official":
        render_health_official(user)
    else:
        st.error("Unsupported role. Please log out and use a valid MATRI account.")


if __name__ == "__main__":
    main()
