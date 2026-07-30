from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

import streamlit as st
import streamlit.components.v1 as components

from localization.translations import tr
from services import database_service as db
from services.notification_service import list_notifications, mark_read, unread_count
from services.hospital_service import google_maps_url
from utils.formatters import format_dt
from utils.session_manager import logout

PROJECT = Path(__file__).resolve().parents[1]
LOGO = PROJECT / "assets" / "matri_logo.png"


def brand_header(language: str = "en") -> None:
    c1, c2, c3 = st.columns([1.35, 6.5, 1.15], vertical_alignment="center")
    with c1:
        if LOGO.exists():
            st.image(str(LOGO), width=185)
        else:
            st.markdown("### MATRI")
    with c2:
        st.markdown(
            f"<div class='brand-title'>{html.escape(tr('app_title', language))}</div>"
            f"<div class='brand-tag'>{html.escape(tr('tagline', language))}</div>",
            unsafe_allow_html=True,
        )
    with c3:
        selected = st.segmented_control(
            "Language",
            options=["English", "हिन्दी"],
            default="English" if language == "en" else "हिन्दी",
            label_visibility="collapsed",
            key="public_language_toggle",
        )
        new_lang = "en" if selected == "English" else "hi"
        if new_lang != language:
            st.session_state.language = new_lang
            st.rerun()


def role_band(role: str, language: str) -> None:
    label = {
        "beneficiary": f"1. {tr('beneficiary', language)} ({tr('pregnant_woman', language)})",
        "field_worker": f"2. {tr('field_worker', language)} ({tr('asha_worker', language)})",
        "health_official": f"3. {tr('health_official', language)} ({tr('doctor_admin', language)})",
    }[role]
    st.markdown(f"<div class='role-band role-{role}'>{html.escape(label)}</div>", unsafe_allow_html=True)


def _location_status(user: dict[str, Any], language: str) -> str:
    saved = st.session_state.get(f"current_location_{user['role']}_{user['entity_id']}")
    if saved:
        return "📍 Location set" if language == "en" else "📍 स्थान सेट"
    return "📍 Set location" if language == "en" else "📍 स्थान सेट करें"


def app_header(user: dict[str, Any], language: str, page_title: str) -> None:
    role = user["role"]
    entity = user["entity_id"]
    count = unread_count(role, entity)
    c1, c2, c3, c4, c5, c6, c7 = st.columns([1.05, 4.2, 1.0, 1.05, 1.0, .72, .95], vertical_alignment="center")
    with c1:
        if LOGO.exists():
            st.image(str(LOGO), width=150)
    with c2:
        role_label = {
            "beneficiary": tr("beneficiary", language),
            "field_worker": tr("field_worker", language),
            "health_official": tr("health_official", language),
        }.get(role, role)
        st.markdown(
            f"<div class='app-title'>{html.escape(page_title)}</div>"
            f"<div class='app-sub'><b>{html.escape(user['full_name'])}</b> • {html.escape(entity)} • {html.escape(role_label)}</div>",
            unsafe_allow_html=True,
        )
    with c3:
        selected = st.segmented_control(
            "Language",
            options=["English", "हिन्दी"],
            default="English" if language == "en" else "हिन्दी",
            label_visibility="collapsed",
            key=f"language_{role}_{entity}",
        )
        new_lang = "en" if selected == "English" else "hi"
        if new_lang != language:
            st.session_state.language = new_lang
            st.rerun()
    with c4:
        if st.button(_location_status(user, language), key=f"location_{role}_{entity}_{page_title}", use_container_width=True):
            st.session_state.show_location_dialog = True
            st.rerun()
    with c5:
        if st.button("🤖 Assistant" if language == "en" else "🤖 सहायक", key=f"assistant_{role}_{entity}_{page_title}", use_container_width=True):
            st.session_state.show_assistant_dialog = True
            st.rerun()
    with c6:
        if st.button(f"🔔 {count}", key=f"bell_{role}_{page_title}", use_container_width=True):
            st.session_state.notification_panel = not st.session_state.get("notification_panel", False)
            st.rerun()
    with c7:
        if st.button(
            "🚪 Logout" if language == "en" else "🚪 लॉग आउट",
            key=f"logout_{role}_{entity}_{page_title}",
            type="secondary",
            help="Logout",
            use_container_width=True,
        ):
            logout()
            st.rerun()
    if st.session_state.get("notification_panel"):
        render_notifications(role, entity, language)


def render_notifications(role: str, entity_id: str, language: str) -> None:
    with st.container(border=True):
        st.markdown(f"#### 🔔 {tr('notifications', language)}")
        rows = list_notifications(role, entity_id, 40)
        if not rows:
            st.info(tr("no_data", language))
            return
        for n in rows:
            patient = db.query_one("SELECT * FROM beneficiaries WHERE patient_id=?", (n.get("patient_id"),)) if n.get("patient_id") else None
            assessment = db.query_one(
                "SELECT * FROM model_assessments WHERE patient_id=? ORDER BY assessment_time DESC LIMIT 1",
                (n.get("patient_id"),),
            ) if n.get("patient_id") else None
            notification_type = str(n.get("notification_type") or "")
            icon = "🚨" if any(x in notification_type for x in ["Critical", "High", "Emergency", "Health Alert"]) else ("📅" if "ANC" in notification_type else ("📄" if "Scheme" in notification_type or "Document" in notification_type else "📌"))
            a, b = st.columns([8, 1])
            with a:
                st.markdown(f"**{icon} {html.escape(str(n['title']))}**")
                st.write(n["message"])
                if patient:
                    summary = [
                        f"{patient['patient_name']} ({patient['patient_id']})",
                        f"{patient.get('age_years') or '—'} yrs",
                        f"{patient.get('gestational_week') or '—'} weeks",
                        f"☎ {patient.get('contact_number') or 'Not recorded'}",
                    ]
                    if assessment:
                        summary.extend([
                            f"Risk: {assessment.get('overall_risk') or 'Pending'}",
                            f"ANC skip probability: {assessment.get('anc_skip_probability'):.0%}" if assessment.get('anc_skip_probability') is not None else "ANC skip probability: Pending",
                        ])
                    st.caption(" • ".join(summary))
                st.caption(format_dt(n.get("created_at"), language))
            with b:
                if not n["is_read"] and st.button("✓", key=f"read_{n['notification_id']}"):
                    mark_read(n["notification_id"])
                    st.rerun()
            if patient:
                c1, c2, c3 = st.columns(3)
                if patient.get("contact_number"):
                    c1.link_button("☎ Call" if language == "en" else "☎ कॉल", f"tel:{patient['contact_number']}", use_container_width=True)
                if patient.get("latitude") is not None and patient.get("longitude") is not None:
                    c2.link_button("📍 Location" if language == "en" else "📍 स्थान", google_maps_url(patient["latitude"], patient["longitude"]), use_container_width=True)
                if c3.button("📋 Open report" if language == "en" else "📋 रिपोर्ट खोलें", key=f"notification_report_{n['notification_id']}", use_container_width=True):
                    st.session_state.selected_patient_id = patient["patient_id"]
                    st.session_state.official_patient_review = patient["patient_id"]
                    st.session_state.notification_panel = False
                    st.rerun()
            st.divider()


def risk_badge(level: str) -> str:
    cls = {
        "Low": "risk-low",
        "Moderate": "risk-moderate",
        "High": "risk-high",
        "Critical": "risk-critical",
        "Assessment Pending": "risk-pending",
        "Insufficient Data": "risk-pending",
        "कम": "risk-low", "मध्यम": "risk-moderate", "उच्च": "risk-high", "गंभीर": "risk-critical", "लंबित": "risk-pending",
    }.get(level, "risk-pending")
    return f"<span class='risk-badge {cls}'>{html.escape(str(level))}</span>"


def metric_card(title: str, value: str, subtitle: str = "", icon: str = "", tone: str = "") -> None:
    st.markdown(
        f"<div class='card {tone}'><div class='card-title'>{icon} {html.escape(title)}</div>"
        f"<div class='big-value'>{html.escape(str(value))}</div><div class='mini-label'>{html.escape(str(subtitle))}</div></div>",
        unsafe_allow_html=True,
    )


def vital_card(name: str, value: str, unit: str, icon: str, status: str = "") -> str:
    chip = f"<div class='status-chip'>{html.escape(status)}</div>" if status else ""
    return (
        f"<div class='vital-card'><div class='vital-icon'>{icon}</div><div class='vital-name'>{html.escape(name)}</div>"
        f"<div class='vital-value'>{html.escape(value)}</div><div class='vital-unit'>{html.escape(unit)}</div>{chip}</div>"
    )


def section_heading(text: str) -> None:
    st.markdown(f"<div class='section-heading'>{html.escape(text)}</div>", unsafe_allow_html=True)


def speech_button(text: str, language: str = "en", key: str = "speech") -> None:
    safe = json.dumps(text)
    lang = "hi-IN" if language == "hi" else "en-IN"
    components.html(
        f"""
        <div style='font-family:Arial;margin:0;padding:0'>
          <button id='{key}' style='border:1px solid #d9cce7;background:#fff;color:#57206f;border-radius:10px;padding:7px 11px;font-weight:700;cursor:pointer'>🔊 {'आवाज़ में सुनें' if language=='hi' else 'Read aloud'}</button>
        </div>
        <script>
          const btn=document.getElementById('{key}');
          btn.onclick=()=>{{ window.speechSynthesis.cancel(); const u=new SpeechSynthesisUtterance({safe});u.lang='{lang}';u.rate=0.95;window.speechSynthesis.speak(u); }};
        </script>
        """,
        height=42,
    )


def patient_card(patient: dict[str, Any], concern: str = "", badge: str = "") -> None:
    st.markdown(
        f"<div class='patient-card'><div class='patient-head'><div><div class='patient-name'>👩 {html.escape(patient['patient_name'])}</div>"
        f"<div class='patient-meta'>ID: {html.escape(patient['patient_id'])} • {patient.get('age_years','—')} yrs • "
        f"{patient.get('gestational_week','—')} weeks • {html.escape(str(patient.get('village','')))}</div></div>"
        f"{risk_badge(badge or patient.get('overall_risk','Assessment Pending'))}</div>"
        f"<div class='patient-meta' style='margin-top:.5rem'>{html.escape(concern or 'Routine follow-up')}</div></div>",
        unsafe_allow_html=True,
    )
