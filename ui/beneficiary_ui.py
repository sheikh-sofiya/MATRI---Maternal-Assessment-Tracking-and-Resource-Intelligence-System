from __future__ import annotations

import html
import json
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from localization.translations import tr
from services import database_service as db
from services.scheme_service import applications_for_patient, friendly_eligibility, scheme_info
from services.assessment_service import patient_confirm_treatment, patient_snapshot, run_combined_assessment, simulate_watch_reading
from services.chatbot_service import answer, suggested_questions
from services.clinical_service import disease_screening_summary, patient_resources, translate_food_name
from services.hospital_service import assigned_hospital, directions_url, google_maps_url, nearest_suitable_hospital
from ui.components import app_header, metric_card, risk_badge, section_heading, speech_button, vital_card
from ui.chart_helpers import build_bp_trend, build_vital_trend, build_single_metric_trend, build_risk_trend
from utils.formatters import display_value, format_date, format_dt, parse_datetime_series, percentage
from utils.validators import safe_filename

PROJECT = Path(__file__).resolve().parents[1]


def render(user: dict) -> None:
    lang = st.session_state.language
    pages = [tr("my_health_dashboard", lang), tr("guidance_history", lang)]
    st.markdown("<div class='nav-radio'>", unsafe_allow_html=True)
    page = st.radio("Page", pages, index=int(st.session_state.get("active_page", 0)), horizontal=True, label_visibility="collapsed", key="beneficiary_nav")
    st.markdown("</div>", unsafe_allow_html=True)
    idx = pages.index(page)
    st.session_state.active_page = idx
    app_header(user, lang, page)
    if idx == 0:
        health_dashboard(user["entity_id"], lang)
    else:
        guidance_history(user["entity_id"], lang)


def _session_location(patient_id: str) -> dict | None:
    return st.session_state.get(f"current_location_beneficiary_{patient_id}")


def health_dashboard(patient_id: str, lang: str) -> None:
    s = patient_snapshot(patient_id)
    p, r, a, lab, anc, assignment = s["patient"], s["reading"], s["assessment"], s["lab"], s["anc"], s["assignment"]
    location = _session_location(patient_id)
    complication = "; ".join(x["condition"] for x in disease_screening_summary(patient_id, "en") if x["level"] in {"High", "Moderate"})
    hospital = nearest_suitable_hospital(patient_id, complication, location.get("latitude") if location else None, location.get("longitude") if location else None) or s["hospital"] or assigned_hospital(patient_id)
    if s["emergency"]:
        _active_case_banner(s, hospital, lang)

    st.markdown(f"### {tr('welcome', lang)}, {html.escape(p['patient_name'])} 👋")
    week = display_value(p.get("gestational_week"), "weeks" if lang == "en" else "सप्ताह", tr("not_recorded", lang))
    st.caption(f"{p['patient_id']} • {p.get('age_years') or '—'} yrs • {week} • {p.get('trimester') or tr('not_recorded',lang)} • {p.get('district') or ''}")
    if anc and anc.get("next_visit_date"):
        next_dt = pd.to_datetime(anc.get("next_visit_date"), errors="coerce")
        today = pd.Timestamp.now().normalize()
        if pd.notna(next_dt):
            days = int((next_dt.normalize() - today).days)
            if days < 0:
                st.error((f"Your ANC visit was due {abs(days)} day(s) ago. Contact your ASHA worker today." if lang=="en" else f"आपकी ANC विज़िट {abs(days)} दिन पहले देय थी। आज ही ASHA कार्यकर्ता से संपर्क करें।"))
            elif days <= 7:
                st.warning((f"Next ANC visit is due in {days} day(s): {format_date(anc.get('next_visit_date'),lang)}" if lang=="en" else f"अगली ANC विज़िट {days} दिन में है: {format_date(anc.get('next_visit_date'),lang)}"))

    c1, c2, c3, c4 = st.columns(4)
    risk = a.get("overall_risk") if a else tr("assessment_pending", lang)
    with c1:
        st.markdown(f"<div class='card soft-pink'><div class='card-title'>{tr('overall_risk',lang)}</div>{risk_badge(risk)}<div class='small-note' style='margin-top:.65rem'>{tr('screening_only',lang)}</div></div>", unsafe_allow_html=True)
    with c2:
        metric_card(tr("next_anc", lang), format_date(anc.get("next_visit_date"), lang) if anc else tr("awaiting_first_visit", lang), anc.get("facility_id", "") if anc else "", "📅", "soft-blue")
    with c3:
        metric_card(tr("assigned_asha", lang), assignment.get("worker_name", "Pending") if assignment else "Pending", assignment.get("worker_phone", "") if assignment else "", "👩‍⚕️", "soft-green")
    with c4:
        metric_card(tr("assigned_doctor", lang), assignment.get("official_name", "Pending") if assignment else "Pending", assignment.get("official_phone", "") if assignment else "", "🩺", "soft-amber")

    left, middle, right = st.columns([1.25, 1.05, .8], gap="large")
    with left:
        section_heading(tr("latest_vitals", lang))
        if r:
            bp = f"{int(r['systolic_bp_mmhg'])}/{int(r['diastolic_bp_mmhg'])}"
            cards = "".join([
                vital_card(tr("heart_rate",lang), str(int(r["heart_rate_bpm"])), "bpm", "❤", tr("normal",lang) if 60 <= r["heart_rate_bpm"] <= 100 else tr("caution",lang)),
                vital_card(tr("spo2",lang), str(int(r["spo2_percent"])), "%", "◉", tr("normal",lang) if r["spo2_percent"] >= 95 else tr("caution",lang)),
                vital_card(tr("blood_pressure",lang), bp, "mmHg", "🩸", tr("normal",lang) if r["systolic_bp_mmhg"] < 140 else tr("caution",lang)),
                vital_card(tr("temperature",lang), f"{r['body_temperature_f']:.1f}", "°F", "🌡", tr("normal",lang) if r["body_temperature_f"] < 100.4 else tr("caution",lang)),
            ])
            st.markdown(f"<div class='vital-grid'>{cards}</div><div class='small-note' style='margin-top:.5rem'>{format_dt(r['recorded_at'],lang)} • {html.escape(r['source'])}</div>", unsafe_allow_html=True)
        else:
            st.markdown(f"<div class='empty-state'>{tr('no_watch',lang)}</div>", unsafe_allow_html=True)
        _assessment_flow(patient_id, lang)
        section_heading("Disease and complication screening" if lang == "en" else "रोग एवं जटिलता स्क्रीनिंग")
        for item in disease_screening_summary(patient_id, lang):
            level = item["level"]
            badge_level = level if level in {"Low","Moderate","High","Critical"} else "Assessment Pending"
            st.markdown(f"<div class='patient-card'><div class='patient-head'><b>{html.escape(item['condition'])}</b>{risk_badge(badge_level if lang=='en' else item.get('level_label',badge_level))}</div><div class='patient-meta' style='margin-top:.4rem'>{html.escape(item['explanation'])}</div><div class='small-note'>{html.escape(item['method'])}</div></div>", unsafe_allow_html=True)

    with middle:
        section_heading(tr("nearest_hospital", lang))
        _hospital_card(p, hospital, location, lang)
        section_heading("Resources and diet" if lang == "en" else "संसाधन एवं आहार")
        resources = patient_resources(patient_id)
        nutrition = s.get("nutrition") or {}
        if resources:
            for res in resources:
                st.markdown(f"<div class='insight-row'><span>{html.escape(str(res['resource_name']))}</span><span><b>{html.escape(str(res.get('quantity') or ''))}</b> <span class='status-chip'>{html.escape(str(res.get('status') or 'Pending'))}</span></span></div>", unsafe_allow_html=True)
        else:
            st.info("No patient-specific resource allocation is recorded yet." if lang == "en" else "अभी कोई रोगी-विशिष्ट संसाधन आवंटन दर्ज नहीं है।")
        foods = [x.strip() for x in str(nutrition.get("recommended_foods") or "").split(";") if x.strip()]
        if foods:
            st.markdown("**" + tr("recommended_foods", lang) + "**")
            st.markdown("".join(f"<span class='food-chip'>🥗 {html.escape(translate_food_name(f,lang))}</span>" for f in foods), unsafe_allow_html=True)
            st.caption(nutrition.get("recommendation_reason") or "")
        else:
            st.info(tr("general_nutrition_only",lang))
        section_heading("Health insights" if lang == "en" else "स्वास्थ्य संकेत")
        insights = [
            (tr("haemoglobin",lang), display_value(lab.get("haemoglobin") if lab else None,"g/dL",tr("test_pending",lang))),
            (tr("blood_sugar",lang), display_value(lab.get("blood_glucose") if lab else None,"mg/dL",tr("test_pending",lang))),
            ("ANC Visit Skip Probability" if lang=="en" else "ANC विज़िट छूटने की संभावना", percentage(a.get("anc_skip_probability") if a else None, tr("assessment_pending",lang))),
            (tr("latest_anc",lang), format_date(anc.get("visit_date"),lang) if anc else tr("awaiting_first_visit",lang)),
        ]
        body = "".join(f"<div class='insight-row'><span>{html.escape(n)}</span><b>{html.escape(v)}</b></div>" for n,v in insights)
        st.markdown(f"<div class='card'>{body}</div>", unsafe_allow_html=True)

    with right:
        _home_assistant(patient_id, lang)
        section_heading(tr("quick_actions", lang))
        if st.button(f"❤ {tr('start_assessment',lang)}", type="primary", use_container_width=True):
            st.session_state.assessment_instructions_seen = True
            st.rerun()
        if st.button(f"📄 {tr('health_records',lang)}", use_container_width=True):
            st.session_state.active_page = 1
            st.rerun()
        if hospital and hospital.get("latitude") is not None:
            origin = location or {"latitude": p.get("latitude"), "longitude": p.get("longitude")}
            if origin.get("latitude") is not None:
                st.link_button(f"🧭 {tr('directions',lang)}", directions_url(origin["latitude"],origin["longitude"],hospital["latitude"],hospital["longitude"]), use_container_width=True)
            else:
                st.link_button(f"🏥 {tr('nearest_hospital',lang)}", google_maps_url(hospital["latitude"],hospital["longitude"]), use_container_width=True)
        if assignment and assignment.get("worker_phone"):
            st.link_button(f"☎ {tr('call_asha',lang)}", f"tel:{assignment['worker_phone']}", use_container_width=True)
        if p.get("emergency_contact"):
            st.link_button("🆘 Emergency contact" if lang=="en" else "🆘 आपातकालीन संपर्क", f"tel:{p['emergency_contact']}", use_container_width=True)


def _home_assistant(patient_id: str, lang: str) -> None:
    st.markdown("<div class='assistant-card'><div class='assistant-icon'>🤖</div><div class='assistant-title'>MATRI Health Assistant</div><div class='small-note'>" + ("Ask about your latest risk, reports, nutrition, ANC visit, schemes or hospital." if lang=="en" else "अपने नवीनतम जोखिम, रिपोर्ट, पोषण, ANC विज़िट, योजना या अस्पताल के बारे में पूछें।") + "</div></div>", unsafe_allow_html=True)
    questions = suggested_questions("beneficiary", lang, patient_id)[:3]
    selected = st.selectbox("Suggested questions" if lang=="en" else "सुझाए गए प्रश्न", [""] + questions, key=f"home_assistant_q_{patient_id}")
    prompt = st.text_input(tr("chat_prompt",lang), key=f"home_assistant_input_{patient_id}")
    if st.button("💬 Ask MATRI" if lang=="en" else "💬 MATRI से पूछें", key=f"home_assistant_submit_{patient_id}", use_container_width=True):
        question = prompt.strip() or selected
        if not question:
            st.warning("Enter or select a question." if lang=="en" else "प्रश्न लिखें या चुनें।")
        else:
            response = answer("beneficiary", patient_id, question, lang)
            st.session_state[f"home_assistant_answer_{patient_id}"] = response
    response = st.session_state.get(f"home_assistant_answer_{patient_id}")
    if response:
        st.markdown(response)
        speech_button(response, lang, key=f"home_speech_{patient_id}")


def _hospital_card(patient: dict, hospital: dict | None, origin: dict | None, lang: str) -> None:
    if not hospital:
        st.info("No verified suitable hospital is available until location and facility data are confirmed." if lang=="en" else "स्थान और सुविधा डेटा की पुष्टि तक कोई सत्यापित उपयुक्त अस्पताल उपलब्ध नहीं है।")
        return
    phone = hospital.get("emergency_contact") or hospital.get("primary_contact")
    services = []
    for flag, label in [("obstetric_services_flag","Obstetric"),("emergency_service_flag","24x7 Emergency"),("blood_bank_flag","Blood bank"),("operation_theatre_flag","C-section/OT"),("icu_or_hdu_flag","ICU/HDU")]:
        if hospital.get(flag): services.append(label)
    st.markdown(f"<div class='facility-card'><div class='facility-title'>🏥 {html.escape(hospital.get('hospital_name',''))}</div><div class='patient-meta'>{html.escape(hospital.get('address') or hospital.get('district') or '')}</div><div style='margin-top:.45rem'><b>{hospital.get('distance_km','—')} km</b> • {hospital.get('estimated_travel_minutes','—')} min</div><div class='small-note'>{html.escape(' • '.join(services) or 'Facility capability not recorded')}</div><div class='small-note'>{tr('verified_project_data',lang)}</div></div>", unsafe_allow_html=True)
    c1,c2 = st.columns(2)
    if phone:
        c1.link_button("☎ Call hospital" if lang=="en" else "☎ अस्पताल को कॉल", f"tel:{str(phone).split(',')[0].replace(' ','')}", use_container_width=True)
    if origin and origin.get("latitude") is not None:
        c2.link_button(tr("directions",lang), directions_url(origin["latitude"],origin["longitude"],hospital["latitude"],hospital["longitude"]), use_container_width=True)
    else:
        c2.link_button(tr("map",lang), google_maps_url(hospital["latitude"],hospital["longitude"]), use_container_width=True)


def _assessment_flow(patient_id: str, lang: str) -> None:
    if not st.session_state.get("assessment_instructions_seen"):
        return
    with st.container(border=True):
        st.markdown("#### " + tr("assessment_instructions",lang))
        instructions_en = ["Sit comfortably with your back supported.","Rest quietly for a few minutes.","Keep the watch fitted correctly and the sensor clean.","Do not speak or move during measurement.","Avoid measuring immediately after exercise, tea, coffee or a heavy meal.","This is a simulated smartwatch reading for academic demonstration and not a medical-device reading."]
        instructions_hi = ["पीठ को सहारा देकर आराम से बैठें।","कुछ मिनट शांत होकर आराम करें।","वॉच सही तरह पहनें और सेंसर साफ रखें।","माप के दौरान बोलें या हिलें नहीं।","व्यायाम, चाय, कॉफी या भारी भोजन के तुरंत बाद माप न लें।","यह शैक्षणिक प्रदर्शन के लिए सिम्युलेटेड स्मार्टवॉच रीडिंग है, चिकित्सा उपकरण की रीडिंग नहीं।"]
        for i,x in enumerate(instructions_hi if lang=="hi" else instructions_en,1): st.write(f"{i}. {x}")
        st.warning(tr("simulation_label",lang))
        symptoms = {
            "severe_headache": st.checkbox("Severe headache" if lang=="en" else "तेज़ सिरदर्द", key=f"sym_head_{patient_id}"),
            "blurred_vision": st.checkbox("Blurred vision" if lang=="en" else "धुंधला दिखना", key=f"sym_blur_{patient_id}"),
            "vaginal_bleeding": st.checkbox("Vaginal bleeding" if lang=="en" else "योनि से रक्तस्राव", key=f"sym_bleed_{patient_id}"),
            "breathlessness": st.checkbox("Severe breathlessness" if lang=="en" else "गंभीर साँस की तकलीफ़", key=f"sym_breath_{patient_id}"),
        }
        c1,c2=st.columns(2)
        if c1.button(tr("cancel",lang), key=f"cancel_assessment_{patient_id}", use_container_width=True):
            st.session_state.assessment_instructions_seen=False; st.rerun()
        if c2.button(tr("continue",lang), type="primary", key=f"run_assessment_{patient_id}", use_container_width=True):
            progress=st.progress(0); status=st.empty()
            stages = ["Preparing assessment","Checking available patient records","Measuring simulated vitals","Combining current and historical data","Running risk and complication screening","Generating nutrition and ANC support","Saving history and checking escalation"]
            for i,stage in enumerate(stages,1): status.write(stage if lang=="en" else "मूल्यांकन प्रक्रिया जारी है"); progress.progress(i/len(stages)); time.sleep(.08)
            reading=simulate_watch_reading(patient_id,symptoms)
            result=run_combined_assessment(patient_id,reading,symptoms,_session_location(patient_id))
            st.session_state.assessment_instructions_seen=False
            st.success(tr("assessment_saved",lang)+f" Risk: {result['overall_risk']}")
            if result.get("required_missing"):
                st.warning(("Missing clinical inputs: " if lang=="en" else "लापता क्लिनिकल इनपुट: ")+", ".join(result["required_missing"]))
            st.rerun()


def _active_case_banner(s: dict, hospital: dict | None, lang: str) -> None:
    e,p=s["emergency"],s["patient"]
    tone="emergency-banner" if (s.get("assessment") or {}).get("overall_risk")=="Critical" else "high-banner"
    st.markdown(f"<div class='{tone}'><h3>🚨 {('Active maternal-health care case' if lang=='en' else 'सक्रिय मातृ स्वास्थ्य देखभाल केस')}</h3><b>{html.escape(e['emergency_id'])}</b> • {html.escape(e['status'])}<br>{('The case remains active until treatment and beneficiary confirmation are complete.' if lang=='en' else 'उपचार और लाभार्थी पुष्टि पूर्ण होने तक केस सक्रिय रहेगा।')}</div>", unsafe_allow_html=True)
    if hospital:
        st.write(("Recommended suitable hospital: " if lang=="en" else "सुझाया गया उपयुक्त अस्पताल: ")+hospital.get("hospital_name",""))
    if e["status"] == "Treatment Completed — Patient Confirmation Pending":
        st.warning("Your ASHA worker marked treatment as completed. Please confirm." if lang=="en" else "आपकी आशा कार्यकर्ता ने उपचार पूर्ण चिह्नित किया है। कृपया पुष्टि करें।")
        c1,c2,c3=st.columns(3)
        if c1.button("Yes, I received treatment" if lang=="en" else "हाँ, उपचार मिला", type="primary", key=f"confirm_yes_{e['emergency_id']}"):
            patient_confirm_treatment(e["emergency_id"],p["patient_id"],"Yes"); st.rerun()
        if c2.button("No, I did not receive it" if lang=="en" else "नहीं, उपचार नहीं मिला", key=f"confirm_no_{e['emergency_id']}"):
            patient_confirm_treatment(e["emergency_id"],p["patient_id"],"No"); st.rerun()
        if c3.button("I need more help" if lang=="en" else "मुझे और सहायता चाहिए", key=f"confirm_help_{e['emergency_id']}"):
            patient_confirm_treatment(e["emergency_id"],p["patient_id"],"Help"); st.rerun()


def guidance_history(patient_id: str, lang: str) -> None:
    tabs = st.tabs([tr("nutrition",lang), tr("health_history",lang), tr("schemes",lang)])
    with tabs[0]: _nutrition_tab(patient_id,lang)
    with tabs[1]: _history_tab(patient_id,lang)
    with tabs[2]: _schemes_tab(patient_id,lang)


def _nutrition_tab(patient_id: str, lang: str) -> None:
    s=patient_snapshot(patient_id); n=s["nutrition"] or {}; p=s["patient"]; lab=s["lab"] or {}
    section_heading("Personalised Nutrition & Resource Guidance" if lang=="en" else "व्यक्तिगत पोषण एवं संसाधन मार्गदर्शन")
    c1,c2,c3=st.columns(3)
    c1.metric(tr("haemoglobin",lang),display_value(lab.get("haemoglobin"),"g/dL",tr("test_pending",lang)))
    c2.metric("Food preference" if lang=="en" else "भोजन पसंद",p.get("food_preference") or tr("not_recorded",lang))
    priority=n.get("nutrition_kit_priority") or "Routine"
    labels={
        "Routine":("Standard nutrition guidance","सामान्य पोषण मार्गदर्शन"),
        "High":("Priority nutrition support","प्राथमिक पोषण सहायता"),
        "Urgent":("Urgent nutrition support","तत्काल पोषण सहायता"),
    }
    label=labels.get(priority,(str(priority),str(priority)))[1 if lang=="hi" else 0]
    c3.metric("Nutrition support level" if lang=="en" else "पोषण सहायता स्तर",label)
    explanations={
        "Routine":("No urgent nutrition-kit need was detected from the latest available records. Continue a balanced pregnancy diet and all doctor-prescribed supplements.","नवीनतम उपलब्ध रिकॉर्ड में तत्काल पोषण-किट की आवश्यकता नहीं मिली। संतुलित गर्भावस्था आहार और डॉक्टर द्वारा बताए गए सप्लीमेंट जारी रखें।"),
        "High":("Latest Hb, BMI or nutrition pattern needs closer food, supplement and ASHA follow-up.","नवीनतम Hb, BMI या पोषण पैटर्न के कारण आहार, सप्लीमेंट और ASHA फॉलो-अप पर अधिक ध्यान आवश्यक है।"),
        "Urgent":("A significant nutrition or anaemia warning needs prompt clinical review and resource action.","महत्वपूर्ण पोषण या एनीमिया चेतावनी के कारण शीघ्र चिकित्सकीय समीक्षा और संसाधन कार्रवाई आवश्यक है।"),
    }
    st.info(explanations.get(priority,explanations["Routine"])[1 if lang=="hi" else 0])
    foods=[x.strip() for x in str(n.get("recommended_foods") or "").split(";") if x.strip()]
    if foods:
        st.markdown("**"+tr("recommended_foods",lang)+"**")
        st.markdown("".join(f"<span class='food-chip'>🥗 {html.escape(translate_food_name(f,lang))}</span>" for f in foods),unsafe_allow_html=True)
    else: st.info(tr("general_nutrition_only",lang))
    if n.get("recommendation_reason"):
        reason=str(n["recommendation_reason"])
        st.success(reason if lang=="en" else "यह सुझाव नवीनतम स्वास्थ्य रिकॉर्ड, गर्भावस्था चरण और दर्ज पोषण आवश्यकता पर आधारित है।")
    st.caption(n.get("safety_note") or ("Food guidance complements clinical care and does not replace prescribed supplements." if lang=="en" else "भोजन मार्गदर्शन चिकित्सकीय देखभाल का पूरक है और निर्धारित सप्लीमेंट का विकल्प नहीं है।"))
    section_heading("Allocated resources" if lang=="en" else "आवंटित संसाधन")
    resources=patient_resources(patient_id)
    if resources: st.dataframe(pd.DataFrame(resources)[["resource_name","quantity","status","allotted_at"]],hide_index=True,use_container_width=True)
    else: st.info("No patient-specific resource is allotted yet." if lang=="en" else "अभी कोई रोगी-विशिष्ट संसाधन आवंटित नहीं है।")


def _history_tab(patient_id: str, lang: str) -> None:
    readings = pd.DataFrame(db.query(
        "SELECT * FROM vital_readings WHERE patient_id=? ORDER BY recorded_at", (patient_id,)
    ))
    labs = pd.DataFrame(db.query(
        "SELECT * FROM lab_reports WHERE patient_id=? ORDER BY report_date", (patient_id,)
    ))
    visits = pd.DataFrame(db.query(
        "SELECT * FROM anc_visits WHERE patient_id=? ORDER BY visit_date", (patient_id,)
    ))
    assessments = pd.DataFrame(db.query(
        "SELECT * FROM model_assessments WHERE patient_id=? ORDER BY assessment_time", (patient_id,)
    ))

    section_heading("Health history and trends" if lang == "en" else "स्वास्थ्य इतिहास एवं रुझान")
    st.caption(
        "Each chart uses one compatible clinical scale. A single record is shown as a latest-value card instead of a misleading flat time-series."
        if lang == "en" else
        "हर चार्ट में समान प्रकार के माप दिखाए गए हैं। केवल एक रिकॉर्ड होने पर भ्रामक सपाट ग्राफ की जगह नवीनतम मान दिखाया जाता है।"
    )

    if readings.empty and labs.empty and visits.empty and assessments.empty:
        st.info(tr("no_data", lang))
        return

    if not readings.empty:
        readings["recorded_at"] = parse_datetime_series(readings["recorded_at"])
        readings = readings.dropna(subset=["recorded_at"]).sort_values("recorded_at")
        if len(readings) >= 2:
            bp = build_bp_trend(readings, "Blood-pressure trend" if lang == "en" else "रक्तचाप रुझान")
            vitals = build_vital_trend(readings, "Watch and clinical vital trends" if lang == "en" else "वॉच एवं चिकित्सकीय वाइटल रुझान")
            if bp is not None:
                st.plotly_chart(bp, use_container_width=True)
            if vitals is not None:
                st.plotly_chart(vitals, use_container_width=True)
        else:
            row = readings.iloc[-1]
            c1, c2, c3, c4 = st.columns(4)
            c1.metric(tr("blood_pressure", lang), f"{row.get('systolic_bp_mmhg','—')}/{row.get('diastolic_bp_mmhg','—')} mmHg")
            c2.metric(tr("heart_rate", lang), f"{row.get('heart_rate_bpm','—')} bpm")
            c3.metric(tr("spo2", lang), f"{row.get('spo2_percent','—')}%")
            c4.metric(tr("temperature", lang), f"{row.get('body_temperature_f','—')} °F")
            st.caption(("Only one vital record is available: " if lang == "en" else "केवल एक वाइटल रिकॉर्ड उपलब्ध है: ") + format_dt(row.get("recorded_at"), lang))

    if not labs.empty:
        labs["report_date"] = parse_datetime_series(labs["report_date"])
        labs = labs.dropna(subset=["report_date"]).sort_values("report_date")
        section_heading("Laboratory trends" if lang == "en" else "प्रयोगशाला रुझान")
        metrics = [
            ("haemoglobin", "Haemoglobin", "g/dL", 11.0),
            ("blood_glucose", "Blood glucose", "mg/dL", None),
            ("platelet_count", "Platelet count", "10³/µL", 150.0),
        ]
        available = [(col, title, unit, ref) for col, title, unit, ref in metrics if col in labs and pd.to_numeric(labs[col], errors="coerce").notna().any()]
        cols = st.columns(min(3, max(1, len(available))))
        for index, (col, title, unit, ref) in enumerate(available):
            clean_count = pd.to_numeric(labs[col], errors="coerce").notna().sum()
            with cols[index % len(cols)]:
                if clean_count >= 2:
                    fig = build_single_metric_trend(
                        labs, "report_date", col,
                        title if lang == "en" else {"Haemoglobin":"हीमोग्लोबिन", "Blood glucose":"रक्त शर्करा", "Platelet count":"प्लेटलेट काउंट"}.get(title, title),
                        unit, ref,
                    )
                    if fig is not None:
                        st.plotly_chart(fig, use_container_width=True)
                else:
                    value = pd.to_numeric(labs[col], errors="coerce").dropna().iloc[-1]
                    st.metric(title, f"{value:.1f} {unit}")
                    st.caption("One verified report is available." if lang == "en" else "एक सत्यापित रिपोर्ट उपलब्ध है।")

    if not assessments.empty:
        assessments["assessment_time"] = parse_datetime_series(assessments["assessment_time"])
        assessments = assessments.dropna(subset=["assessment_time"]).sort_values("assessment_time")
        section_heading("Maternal-risk variation" if lang == "en" else "मातृ जोखिम परिवर्तन")
        if len(assessments) >= 2:
            fig = build_risk_trend(assessments, "Maternal-risk screening over time" if lang == "en" else "समय के साथ मातृ जोखिम स्क्रीनिंग")
            if fig is not None:
                st.plotly_chart(fig, use_container_width=True)
        else:
            last = assessments.iloc[-1]
            st.markdown(
                f"<div class='card'><div class='card-title'>{'Latest risk screening' if lang=='en' else 'नवीनतम जोखिम स्क्रीनिंग'}</div>"
                f"{risk_badge(last.get('overall_risk') or 'Assessment Pending')}"
                f"<div class='small-note' style='margin-top:.6rem'>{format_dt(last.get('assessment_time'), lang)}</div></div>",
                unsafe_allow_html=True,
            )

    section_heading("Chronological care timeline" if lang == "en" else "क्रमानुसार देखभाल समयरेखा")
    timeline: list[tuple[object, str, str]] = []
    for row in visits.to_dict("records"):
        detail = row.get("doctor_observation") or row.get("prescription") or "ANC visit recorded"
        timeline.append((row.get("visit_date"), "ANC Visit", str(detail)))
    for row in readings.to_dict("records"):
        detail = f"BP {row.get('systolic_bp_mmhg')}/{row.get('diastolic_bp_mmhg')} mmHg; SpO₂ {row.get('spo2_percent')}%; HR {row.get('heart_rate_bpm')} bpm"
        timeline.append((row.get("recorded_at"), "Vital reading", detail))
    for row in labs.to_dict("records"):
        detail = f"Hb {row.get('haemoglobin') or '—'} g/dL; glucose {row.get('blood_glucose') or '—'} mg/dL; platelets {row.get('platelet_count') or '—'}"
        timeline.append((row.get("report_date"), "Laboratory report", detail))
    for row in assessments.to_dict("records"):
        timeline.append((row.get("assessment_time"), "Risk assessment", str(row.get("overall_risk") or "Assessment Pending")))
    for when, kind, description in sorted(timeline, key=lambda item: str(item[0]), reverse=True)[:50]:
        st.markdown(
            f"<div class='patient-card'><b>{html.escape(kind)}</b><div class='patient-meta'>{format_dt(when, lang)}</div>"
            f"<div>{html.escape(description)}</div></div>", unsafe_allow_html=True
        )


def _scheme_upload_allowed(app: dict) -> bool:
    eligibility = str(app.get("eligibility_status") or "")
    application = str(app.get("application_status") or "")
    scheme = str(app.get("scheme_name") or "").upper()
    if scheme in {"JSSK", "SUMAN"}:
        return False
    if eligibility in {"Not Eligible", "Not Currently Due"}:
        return False
    if application in {"Not Applicable", "Not Currently Due", "Approved", "Benefit Availed"}:
        return False
    return eligibility in {"Eligible", "Potentially Eligible", "More Information Required"}


def _schemes_tab(patient_id: str, lang: str) -> None:
    rows = applications_for_patient(patient_id, lang)
    if not rows:
        st.info(tr("no_data", lang))
        return

    eligible = [r for r in rows if r.get("eligibility_status") in {"Eligible", "Potentially Eligible", "More Information Required", "Service Entitlement Identified"}]
    progressed = [r for r in rows if str(r.get("application_status") or "") in {"Documents Uploaded", "ASHA Verification Pending", "ASHA Verified", "Submitted", "Approved", "Benefit Availed"}]
    c1, c2 = st.columns(2)
    c1.metric("Eligible or entitled services" if lang == "en" else "पात्र या सेवा अधिकार", len(eligible))
    c2.metric("Applications / benefits in progress" if lang == "en" else "प्रगतिशील आवेदन / लाभ", len(progressed))

    for app in rows:
        info = scheme_info(app["scheme_name"], lang)
        status = friendly_eligibility(app, lang)
        title = f"{info['name']} — {app.get('application_status') or 'Verification Pending'}"
        with st.expander(title):
            st.markdown(
                f"**{'Current status' if lang=='en' else 'वर्तमान स्थिति'}:** {status}  \n"
                f"**{'Benefit / service' if lang=='en' else 'लाभ / सेवा'}:** {info['benefit']}  \n"
                f"**{'Eligibility or service criteria' if lang=='en' else 'पात्रता या सेवा शर्त'}:** {info['criteria']}  \n"
                f"**{'Reason from recorded profile' if lang=='en' else 'दर्ज प्रोफ़ाइल के आधार पर कारण'}:** {app.get('eligibility_reason') or 'Verification required'}  \n"
                f"**{tr('required_documents', lang)}:** {app.get('required_documents') or ('Not required at this stage' if lang=='en' else 'इस चरण में आवश्यक नहीं')}  \n"
                f"**{tr('missing_documents', lang)}:** {app.get('missing_documents') or ('None identified' if lang=='en' else 'कोई पहचान नहीं')}  \n"
                f"**{'Next step' if lang=='en' else 'अगला कदम'}:** {info['next']}  \n"
                f"**{tr('assigned_verifier', lang)}:** {app.get('assigned_verifier') or ('Pending assignment' if lang=='en' else 'निर्धारण लंबित')}"
            )
            st.info(
                "The status is a preliminary eligibility/service screening. Final approval or entitlement confirmation is completed by the authorised government authority or public facility."
                if lang == "en" else
                "यह प्रारंभिक पात्रता/सेवा स्क्रीनिंग है। अंतिम स्वीकृति या सेवा पुष्टि अधिकृत सरकारी प्राधिकरण अथवा स्वास्थ्य सुविधा द्वारा की जाती है।"
            )

            if _scheme_upload_allowed(app):
                uploaded = st.file_uploader(
                    f"{tr('upload_documents', lang)} — {app['scheme_name']}",
                    type=["pdf", "jpg", "jpeg", "png"],
                    key=f"upload_{app['application_id']}",
                )
                if uploaded and st.button(tr("save", lang), key=f"save_doc_{app['application_id']}"):
                    folder = PROJECT / "data" / "uploads" / patient_id / app["scheme_name"]
                    folder.mkdir(parents=True, exist_ok=True)
                    filename = safe_filename(uploaded.name)
                    stored = f"{datetime.now().strftime('%Y%m%d%H%M%S%f')}_{filename}"
                    path = folder / stored
                    path.write_bytes(uploaded.getbuffer())
                    db.execute(
                        "INSERT INTO scheme_documents(application_id,patient_id,document_name,stored_path,mime_type,uploaded_at,verification_status) VALUES(?,?,?,?,?,?,?)",
                        (app["application_id"], patient_id, filename, str(path.relative_to(PROJECT)), uploaded.type, datetime.now().isoformat(timespec="seconds"), "ASHA Verification Pending"),
                    )
                    db.execute(
                        "UPDATE scheme_applications SET application_status='ASHA Verification Pending',updated_at=? WHERE application_id=?",
                        (datetime.now().isoformat(timespec="seconds"), app["application_id"]),
                    )
                    assignment = db.query_one("SELECT worker_id FROM assignments WHERE patient_id=?", (patient_id,)) or {}
                    if assignment.get("worker_id"):
                        from services.notification_service import create_notification
                        create_notification(
                            "field_worker", assignment["worker_id"], patient_id, "Scheme Document",
                            "New scheme document pending verification",
                            f"A document for {app['scheme_name']} was uploaded and requires ASHA review.",
                        )
                    st.success(tr("upload_success", lang))
                    st.rerun()
            else:
                message = (
                    "No document upload is required at this stage. For JSSK/SUMAN, confirm services with the selected public facility; for a not-applicable scheme, update the profile only if official information changes."
                    if lang == "en" else
                    "इस चरण में दस्तावेज़ अपलोड आवश्यक नहीं है। JSSK/SUMAN सेवाओं के लिए चयनित सरकारी सुविधा से पुष्टि करें; अनुपयुक्त योजना के लिए केवल आधिकारिक जानकारी बदलने पर प्रोफ़ाइल अपडेट करें।"
                )
                st.success(message)

            docs = db.query(
                "SELECT document_name,uploaded_at,verification_status,verification_note FROM scheme_documents WHERE application_id=?",
                (app["application_id"],),
            )
            if docs:
                st.dataframe(pd.DataFrame(docs), hide_index=True, use_container_width=True)
            if app.get("official_link"):
                st.link_button(
                    "Open official information" if lang == "en" else "आधिकारिक जानकारी खोलें",
                    app["official_link"],
                )
