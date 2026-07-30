from __future__ import annotations

import streamlit as st

from services.assessment_service import confirm_patient_location
from services.chatbot_service import answer, suggested_questions
from ui.components import speech_button
from ui.location_capture import capture_browser_location, manual_location


def _text(lang: str, en: str, hi: str) -> str:
    return hi if lang == "hi" else en


def _location_key(user: dict) -> str:
    return f"current_location_{user['role']}_{user['entity_id']}"


def saved_current_location(user: dict) -> dict | None:
    return st.session_state.get(_location_key(user))


def _persist_location(user: dict, location: dict) -> None:
    st.session_state[_location_key(user)] = location
    if user["role"] == "beneficiary":
        confirm_patient_location(user["entity_id"], location)


@st.dialog("Current Location / वर्तमान स्थान", width="large")
def location_dialog(user: dict, lang: str) -> None:
    st.markdown(
        "**" + _text(
            lang,
            "Allow location once so MATRI can open accurate directions from you to the patient or suitable hospital.",
            "एक बार स्थान की अनुमति दें ताकि MATRI आपके स्थान से रोगी या उपयुक्त अस्पताल तक सही दिशा खोल सके।",
        ) + "**"
    )
    st.caption(
        _text(
            lang,
            "Browser GPS normally works on localhost or HTTPS. A plain Network URL may be blocked by browser security; verified manual coordinates remain available.",
            "ब्राउज़र GPS सामान्यतः localhost या HTTPS पर काम करता है। साधारण Network URL पर ब्राउज़र सुरक्षा इसे रोक सकती है; सत्यापित मैनुअल निर्देशांक उपलब्ध हैं।",
        )
    )
    candidate_key = f"gps_candidate_{user['role']}_{user['entity_id']}"
    gps = capture_browser_location(candidate_key, lang)
    saved = saved_current_location(user)

    if gps:
        st.success(
            _text(lang, "GPS coordinates are ready. Confirm to use them for routes.", "GPS निर्देशांक तैयार हैं। मार्ग के लिए उपयोग करने की पुष्टि करें।")
        )
        if st.button(_text(lang, "Use this GPS location", "यह GPS स्थान उपयोग करें"), type="primary", use_container_width=True):
            gps["confirmed"] = True
            _persist_location(user, gps)
            st.session_state.show_location_dialog = False
            st.rerun()

    with st.expander(_text(lang, "Manual coordinate fallback", "मैनुअल निर्देशांक विकल्प"), expanded=not bool(gps or saved)):
        c1, c2 = st.columns(2)
        lat = c1.number_input(_text(lang, "Latitude", "अक्षांश"), value=None, format="%.6f", key=f"dlg_lat_{user['role']}_{user['entity_id']}")
        lon = c2.number_input(_text(lang, "Longitude", "देशांतर"), value=None, format="%.6f", key=f"dlg_lon_{user['role']}_{user['entity_id']}")
        confirm = st.checkbox(
            _text(lang, "I confirm these coordinates", "मैं इन निर्देशांकों की पुष्टि करती/करता हूँ"),
            key=f"dlg_confirm_{user['role']}_{user['entity_id']}",
        )
        if st.button(_text(lang, "Save verified coordinates", "सत्यापित निर्देशांक सहेजें"), use_container_width=True):
            location = manual_location(lat, lon, confirm)
            if not location or not confirm:
                st.error(_text(lang, "Enter valid coordinates and tick confirmation.", "सही निर्देशांक भरें और पुष्टि चुनें।"))
            else:
                _persist_location(user, location)
                st.session_state.show_location_dialog = False
                st.rerun()

    if saved:
        accuracy = f" ±{saved['accuracy']:.0f} m" if saved.get("accuracy") is not None else ""
        st.info(
            _text(lang, "Saved route origin: ", "सहेजा गया मार्ग प्रारंभ: ")
            + f"{saved['latitude']:.6f}, {saved['longitude']:.6f}{accuracy}"
        )

    c1, c2 = st.columns(2)
    if c1.button(_text(lang, "Use registered location for now", "अभी पंजीकृत स्थान उपयोग करें"), use_container_width=True):
        if user["role"] == "beneficiary":
            from services import database_service as db

            patient = db.query_one("SELECT latitude,longitude,location_source,location_accuracy_m,location_updated_at FROM beneficiaries WHERE patient_id=?", (user["entity_id"],)) or {}
            if patient.get("latitude") is not None and patient.get("longitude") is not None:
                location = {
                    "latitude": float(patient["latitude"]),
                    "longitude": float(patient["longitude"]),
                    "accuracy": patient.get("location_accuracy_m"),
                    "source": patient.get("location_source") or "Registered location",
                    "captured_at": patient.get("location_updated_at"),
                    "confirmed": bool(patient.get("latitude") is not None),
                }
                _persist_location(user, location)
        st.session_state.show_location_dialog = False
        st.rerun()
    if c2.button(_text(lang, "Close", "बंद करें"), use_container_width=True):
        st.session_state.show_location_dialog = False
        st.rerun()


@st.dialog("MATRI Assistant", width="large")
def assistant_dialog(user: dict, lang: str) -> None:
    role = user["role"]
    entity_id = user["entity_id"]
    title = {
        "beneficiary": _text(lang, "MATRI Health Assistant", "MATRI स्वास्थ्य सहायक"),
        "field_worker": _text(lang, "ASHA Assistant", "ASHA सहायक"),
        "health_official": _text(lang, "Health Official Assistant", "स्वास्थ्य अधिकारी सहायक"),
    }.get(role, "MATRI Assistant")
    st.markdown(f"### 🤖 {title}")
    st.caption(
        _text(
            lang,
            "Answers use only the latest authorised MATRI records for this logged-in role. Predictions are screening estimates, not confirmed diagnoses.",
            "उत्तर केवल इस लॉगिन भूमिका के नवीनतम अधिकृत MATRI रिकॉर्ड का उपयोग करते हैं। भविष्यवाणियाँ स्क्रीनिंग अनुमान हैं, अंतिम निदान नहीं।",
        )
    )
    questions = suggested_questions(role, lang, entity_id if role == "beneficiary" else None)
    selected = st.selectbox(_text(lang, "Suggested questions", "सुझाए गए प्रश्न"), [""] + questions, key=f"global_assistant_q_{role}_{entity_id}")
    prompt = st.text_input(_text(lang, "Ask your question", "अपना प्रश्न पूछें"), key=f"global_assistant_input_{role}_{entity_id}")
    if st.button(_text(lang, "Ask MATRI", "MATRI से पूछें"), type="primary", use_container_width=True):
        question = prompt.strip() or selected
        if not question:
            st.warning(_text(lang, "Enter or select a question.", "प्रश्न लिखें या चुनें।"))
        else:
            response = answer(role, entity_id, question, lang)
            st.session_state[f"global_assistant_answer_{role}_{entity_id}"] = response
    response = st.session_state.get(f"global_assistant_answer_{role}_{entity_id}")
    if response:
        with st.chat_message("assistant"):
            st.markdown(response)
        speech_button(response, lang, key=f"global_speech_{role}_{entity_id}")
    if st.button(_text(lang, "Close assistant", "सहायक बंद करें"), use_container_width=True):
        st.session_state.show_assistant_dialog = False
        st.rerun()


def render_requested_dialogs(user: dict, lang: str) -> None:
    if st.session_state.get("show_location_dialog"):
        location_dialog(user, lang)
    if st.session_state.get("show_assistant_dialog"):
        assistant_dialog(user, lang)
