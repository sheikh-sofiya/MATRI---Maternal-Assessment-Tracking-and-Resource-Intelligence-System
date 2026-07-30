from __future__ import annotations
import streamlit as st

DEFAULTS = {
    'authenticated': False,
    'user': None,
    'language': 'en',
    'active_page': 0,
    'selected_patient_id': None,
    'notification_panel': False,
    'chat_history': [],
    'assessment_instructions_seen': False,
    'show_location_dialog': False,
    'show_assistant_dialog': False,
}

def initialize_session():
    for key, value in DEFAULTS.items():
        if key not in st.session_state:
            st.session_state[key] = value.copy() if isinstance(value, list) else value


def login_user(user: dict) -> None:
    """Persist an authenticated user in Streamlit session state."""
    preferred = user.get("preferred_language") if isinstance(user, dict) else None
    current_lang = st.session_state.get("language", "en")
    st.session_state.authenticated = True
    st.session_state.user = dict(user)
    st.session_state.language = preferred if preferred in {"en", "hi"} else current_lang
    st.session_state.active_page = 0
    st.session_state.selected_patient_id = None
    st.session_state.notification_panel = False
    st.session_state.chat_history = []
    st.session_state.assessment_instructions_seen = False
    st.session_state.show_location_dialog = True
    st.session_state.show_assistant_dialog = False

def logout():
    lang = st.session_state.get('language','en')
    for key in list(st.session_state.keys()):
        del st.session_state[key]
    initialize_session()
    st.session_state.language = lang
