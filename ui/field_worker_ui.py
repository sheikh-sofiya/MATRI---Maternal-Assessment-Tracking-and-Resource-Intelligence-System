from __future__ import annotations

import html
import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import plotly.express as px
import pydeck as pdk
import streamlit as st

from localization.translations import tr
from services import database_service as db
from services.scheme_service import applications_for_patient, scheme_info
from services.assessment_service import patient_snapshot, update_emergency_status
from services.chatbot_service import answer, suggested_questions
from services.clinical_service import disease_screening_summary, patient_resources, translate_food_name
from services.hospital_service import directions_url, google_maps_url
from services.notification_service import create_notification
from ui.components import app_header, patient_card, risk_badge, section_heading, speech_button
from ui.chart_helpers import build_bp_trend, build_vital_trend, build_single_metric_trend, build_risk_trend
from utils.formatters import format_date, format_dt, parse_datetime_series, percentage

PROJECT = Path(__file__).resolve().parents[1]


def render(user: dict) -> None:
    lang=st.session_state.language
    pages=[tr("my_area_overview",lang),tr("beneficiary_details",lang)]
    st.markdown("<div class='nav-radio'>",unsafe_allow_html=True)
    page=st.radio("Page",pages,index=int(st.session_state.get("active_page",0)),horizontal=True,label_visibility="collapsed",key="worker_nav")
    st.markdown("</div>",unsafe_allow_html=True)
    idx=pages.index(page); st.session_state.active_page=idx
    app_header(user,lang,page)
    if idx==0: area_overview(user["entity_id"],lang)
    else: beneficiary_details(user["entity_id"],lang)


def _worker(worker_id: str) -> dict:
    return db.query_one("SELECT * FROM field_workers WHERE worker_id=?",(worker_id,)) or {}


def _patients(worker_id: str) -> list[dict]:
    return db.query("""SELECT b.*,a.worker_id,a.official_id,a.facility_id,
        ma.overall_risk,ma.anc_skip_probability,ma.anc_skip_label,ma.preeclampsia_screen_label,ma.anemia_screen_label,
        lr.haemoglobin,lr.blood_glucose,lr.urine_protein,
        (SELECT next_visit_date FROM anc_visits av WHERE av.patient_id=b.patient_id ORDER BY visit_date DESC LIMIT 1) next_visit_date,
        (SELECT COUNT(*) FROM emergency_cases e WHERE e.patient_id=b.patient_id AND e.resolution_status!='Closed') active_emergency
        FROM assignments a JOIN beneficiaries b ON b.patient_id=a.patient_id
        LEFT JOIN model_assessments ma ON ma.assessment_id=(SELECT assessment_id FROM model_assessments WHERE patient_id=b.patient_id ORDER BY assessment_time DESC LIMIT 1)
        LEFT JOIN lab_reports lr ON lr.lab_id=(SELECT lab_id FROM lab_reports WHERE patient_id=b.patient_id ORDER BY report_date DESC LIMIT 1)
        WHERE a.worker_id=?
        ORDER BY CASE ma.overall_risk WHEN 'Critical' THEN 1 WHEN 'High' THEN 2 WHEN 'Moderate' THEN 3 WHEN 'Low' THEN 4 ELSE 5 END,b.patient_name""",(worker_id,))


def _route_url(worker_id: str, patient: dict) -> str:
    origin=st.session_state.get(f"current_location_field_worker_{worker_id}")
    if origin and patient.get("latitude") is not None:
        return directions_url(origin["latitude"],origin["longitude"],patient["latitude"],patient["longitude"])
    return google_maps_url(patient["latitude"],patient["longitude"])


def area_overview(worker_id: str, lang: str) -> None:
    w=_worker(worker_id); patients=_patients(worker_id); df=pd.DataFrame(patients)
    st.markdown(f"### {tr('welcome',lang)}, {html.escape(w.get('worker_name',''))} 👋")
    st.caption(f"{w.get('asha_id','')} • {w.get('district','')} • {w.get('assigned_facility_id','')} • {w.get('work_status','')}")
    today=date.today().isoformat()
    total=len(patients); high=sum(p.get("overall_risk") in {"High","Critical"} for p in patients); due=sum(bool(p.get("next_visit_date") and p["next_visit_date"]<=today) for p in patients); missed=sum((p.get("anc_skip_probability") or 0)>=.55 for p in patients); critical=sum(bool(p.get("active_emergency")) for p in patients)
    cols=st.columns(6)
    metrics=[(tr("total_beneficiaries",lang),total,"👥"),(tr("high_risk",lang),high,"⚠"),(tr("critical_alerts",lang),critical,"🚨"),(tr("anc_due",lang),due,"📅"),(tr("missed_anc",lang),missed,"⏳"),(tr("scheme_verification",lang),db.query_one("SELECT COUNT(*) n FROM scheme_documents d JOIN assignments a ON a.patient_id=d.patient_id WHERE a.worker_id=? AND d.verification_status='ASHA Verification Pending'",(worker_id,))["n"],"📄")]
    for c,(label,value,icon) in zip(cols,metrics): c.metric(f"{icon} {label}",value)

    left,right=st.columns([1.05,1.35],gap="large")
    with left:
        section_heading(tr("high_priority_alerts",lang))
        priority=[p for p in patients if p.get("overall_risk") in {"Critical","High"} or (p.get("anc_skip_probability") or 0)>=.7 or (p.get("haemoglobin") is not None and p["haemoglobin"]<9)]
        if not priority: st.success("No high-priority case is pending." if lang=="en" else "कोई उच्च प्राथमिकता केस लंबित नहीं है।")
        for p in priority[:10]:
            disease=disease_screening_summary(p["patient_id"],lang)
            warnings=[x["condition"] for x in disease if x["level"] in {"High","Moderate"}]
            concern=("Active treatment case" if p.get("active_emergency") else ", ".join(warnings[:2]) or "ANC follow-up support")
            st.markdown(f"<div class='alert-card'><div class='patient-head'><div><b>⚠ {html.escape(p['patient_name'])} ({p['patient_id']})</b><div class='patient-meta'>{p.get('age_years','—')} yrs • {p.get('gestational_week','—')} weeks • {html.escape(concern)}</div><div class='patient-meta'>☎ {html.escape(str(p.get('contact_number') or 'Not recorded'))} • ANC skip: {percentage(p.get('anc_skip_probability'))}</div></div>{risk_badge(p.get('overall_risk') or 'Assessment Pending')}</div></div>",unsafe_allow_html=True)
            c1,c2,c3=st.columns(3)
            if c1.button("📋 Open patient" if lang=="en" else "📋 रोगी खोलें",key=f"open_alert_{p['patient_id']}",use_container_width=True): patient_report_dialog(p["patient_id"],worker_id,lang)
            if p.get("contact_number"): c2.link_button("☎ Call" if lang=="en" else "☎ कॉल",f"tel:{p['contact_number']}",use_container_width=True)
            if p.get("latitude") is not None: c3.link_button("🧭 Route" if lang=="en" else "🧭 रास्ता",_route_url(worker_id,p),use_container_width=True)
        section_heading("Pending work plan" if lang=="en" else "लंबित कार्य योजना")
        tasks=db.query("SELECT t.*,b.patient_name,b.contact_number FROM tasks t JOIN beneficiaries b ON b.patient_id=t.patient_id WHERE t.worker_id=? AND t.status='Pending' ORDER BY CASE priority WHEN 'Immediate' THEN 1 WHEN 'High' THEN 2 ELSE 3 END,due_date LIMIT 15",(worker_id,))
        if not tasks:
            st.success("No pending task is assigned." if lang=="en" else "कोई लंबित कार्य निर्धारित नहीं है।")
        for task in tasks:
            due=pd.to_datetime(task.get('due_date'),errors='coerce')
            today_ts=pd.Timestamp.now().normalize()
            if pd.isna(due):
                due_label="Date pending" if lang=="en" else "तिथि लंबित"
                due_class=""
            else:
                delta=int((due.normalize()-today_ts).days)
                if delta<0:
                    due_label=(f"Overdue by {abs(delta)} day(s)" if lang=="en" else f"{abs(delta)} दिन विलंबित")
                    due_class="risk-critical"
                elif delta==0:
                    due_label="Due today" if lang=="en" else "आज देय"
                    due_class="risk-high"
                else:
                    due_label=(f"Upcoming in {delta} day(s)" if lang=="en" else f"{delta} दिन में")
                    due_class="risk-low"
            st.markdown(f"<div class='task-row'><span>☑ <b>{html.escape(task['task_type'])}</b><br><small>{html.escape(task['patient_name'])} • {html.escape(str(task.get('contact_number') or ''))}</small></span><span><b>{format_date(task.get('due_date'),lang)}</b><br><span class='risk-badge {due_class}'>{html.escape(due_label)}</span></span></div>",unsafe_allow_html=True)
    with right:
        section_heading(tr("region_map",lang))
        if not df.empty:
            map_df=df[["latitude","longitude","patient_name","patient_id","contact_number","overall_risk","anc_skip_probability"]].dropna(subset=["latitude","longitude"]).rename(columns={"latitude":"lat","longitude":"lon"})
            if not map_df.empty:
                map_df["risk"]=map_df["overall_risk"].fillna("Assessment Pending")
                map_df["anc_skip"]=map_df["anc_skip_probability"].apply(lambda x: percentage(x))
                color={"Critical":[174,23,23,225],"High":[222,69,61,210],"Moderate":[226,143,30,200],"Low":[27,139,92,190],"Assessment Pending":[100,105,125,160]}
                map_df["color"]=map_df["risk"].map(color).tolist()
                deck=pdk.Deck(map_style="https://basemaps.cartocdn.com/gl/positron-gl-style/style.json",initial_view_state=pdk.ViewState(latitude=float(map_df.lat.mean()),longitude=float(map_df.lon.mean()),zoom=9),layers=[pdk.Layer("ScatterplotLayer",map_df,get_position="[lon,lat]",get_radius=450,get_fill_color="color",pickable=True,auto_highlight=True)],tooltip={"html":"<b>{patient_name}</b><br>ID: {patient_id}<br>Phone: {contact_number}<br>Risk: {risk}<br>ANC skip: {anc_skip}"})
                st.pydeck_chart(deck,use_container_width=True)
                st.caption("All assigned patients with verified coordinates are shown. Click a point for name, ID, phone, risk and ANC-skip probability." if lang=="en" else "सत्यापित निर्देशांक वाले सभी निर्धारित रोगी दिखाए गए हैं। नाम, आईडी, फोन, जोखिम और ANC चूक संभावना के लिए बिंदु चुनें।")
            else: st.info("No verified patient coordinates are available.")


def beneficiary_details(worker_id: str, lang: str) -> None:
    tabs=st.tabs([tr("beneficiaries",lang),"Reports & Resources" if lang=="en" else "रिपोर्ट एवं संसाधन",tr("scheme_verification",lang)])
    with tabs[0]: _beneficiary_list(worker_id,lang)
    with tabs[1]: _reports_resources(worker_id,lang)
    with tabs[2]: _scheme_verification(worker_id,lang)


def _beneficiary_list(worker_id: str, lang: str) -> None:
    patients=_patients(worker_id); df=pd.DataFrame(patients)
    if df.empty: st.info(tr("no_data",lang)); return
    c1,c2,c3,c4=st.columns([2,1,1,1])
    search=c1.text_input(tr("search",lang),placeholder="Name / ID / phone")
    risk=c2.selectbox(tr("filter_risk",lang),["All"]+sorted(df.overall_risk.dropna().unique().tolist()))
    village=c3.selectbox(tr("filter_village",lang),["All"]+sorted(df.village.dropna().unique().tolist()))
    anc_filter=c4.selectbox("ANC skip" if lang=="en" else "ANC चूक",["All","High (>=70%)","Moderate (40-69%)","Low (<40%)"])
    filtered=df.copy()
    if search: filtered=filtered[filtered.apply(lambda row: search.lower() in f"{row.patient_name} {row.patient_id} {row.contact_number}".lower(),axis=1)]
    if risk!="All": filtered=filtered[filtered.overall_risk==risk]
    if village!="All": filtered=filtered[filtered.village==village]
    if anc_filter.startswith("High"): filtered=filtered[filtered.anc_skip_probability.fillna(0)>=.7]
    elif anc_filter.startswith("Moderate"): filtered=filtered[(filtered.anc_skip_probability.fillna(0)>=.4)&(filtered.anc_skip_probability.fillna(0)<.7)]
    elif anc_filter.startswith("Low"): filtered=filtered[filtered.anc_skip_probability.fillna(0)<.4]
    for p in filtered.head(40).to_dict("records"):
        concern="Active care case" if p.get("active_emergency") else (p.get("preeclampsia_screen_label") or p.get("anc_skip_label") or "Routine follow-up")
        patient_card(p,concern,p.get("overall_risk") or "Assessment Pending")
        c1,c2,c3=st.columns(3)
        if c1.button(tr("view_details",lang),key=f"view_patient_{p['patient_id']}",use_container_width=True): patient_report_dialog(p["patient_id"],worker_id,lang)
        if p.get("contact_number"): c2.link_button("Call",f"tel:{p['contact_number']}",use_container_width=True)
        if p.get("latitude") is not None: c3.link_button("Route",_route_url(worker_id,p),use_container_width=True)


@st.dialog("Beneficiary Report",width="large")
def patient_report_dialog(patient_id: str, worker_id: str, lang: str) -> None:
    _patient_detail(patient_id,worker_id,lang)


def _patient_detail(patient_id: str, worker_id: str, lang: str) -> None:
    s=patient_snapshot(patient_id); p=s["patient"]; r=s["reading"] or {}; lab=s["lab"] or {}; a=s["assessment"] or {}; anc=s["anc"] or {}; hosp=s["hospital"]; e=s["emergency"]
    st.markdown(f"### {html.escape(p['patient_name'])} {risk_badge(a.get('overall_risk') or 'Assessment Pending')}",unsafe_allow_html=True)
    st.caption(f"{p['patient_id']} • {p.get('age_years') or '—'} years • {p.get('gestational_week') or '—'} weeks • {p.get('village')}, {p.get('district')} • {p.get('contact_number')}")
    c1,c2,c3,c4=st.columns(4)
    c1.metric(tr("blood_pressure",lang),f"{int(r['systolic_bp_mmhg'])}/{int(r['diastolic_bp_mmhg'])}" if r else tr("not_recorded",lang))
    c2.metric(tr("haemoglobin",lang),f"{lab['haemoglobin']:.1f} g/dL" if lab.get("haemoglobin") is not None else tr("test_pending",lang))
    c3.metric(tr("spo2",lang),f"{int(r['spo2_percent'])}%" if r else tr("not_recorded",lang))
    c4.metric("ANC Visit Skip Probability" if lang=="en" else "ANC विज़िट छूटने की संभावना",percentage(a.get("anc_skip_probability"),tr("assessment_pending",lang)))
    tabs=st.tabs(["Overview" if lang=="en" else "अवलोकन","Reports" if lang=="en" else "रिपोर्ट","Schemes" if lang=="en" else "योजनाएँ","Resources" if lang=="en" else "संसाधन","Record Visit" if lang=="en" else "विज़िट दर्ज करें"])
    with tabs[0]:
        st.markdown(f"**Current condition:** {a.get('overall_risk') or 'Assessment Pending'}  \n**Latest ANC:** {format_date(anc.get('visit_date'),lang) if anc else 'No previous record'}  \n**Prescription:** {anc.get('prescription') or 'Not recorded'}  \n**Emergency contact:** {p.get('emergency_contact') or 'Not recorded'}")
        section_heading("Disease risk and safety screening" if lang=="en" else "रोग जोखिम एवं सुरक्षा स्क्रीनिंग")
        for item in disease_screening_summary(patient_id,lang):
            st.markdown(f"<div class='insight-row'><span><b>{html.escape(item['condition'])}</b><br><small>{html.escape(item['explanation'])}</small></span><span class='status-chip'>{html.escape(item.get('level_label',item['level']))}</span></div>",unsafe_allow_html=True)
        if e:
            st.error(f"Active case {e['emergency_id']} - {e['status']}")
            _emergency_workflow(e,worker_id,lang)
        c1,c2,c3=st.columns(3)
        if p.get("contact_number"): c1.link_button("Call patient",f"tel:{p['contact_number']}",use_container_width=True)
        if p.get("latitude") is not None: c2.link_button("Open route",_route_url(worker_id,p),use_container_width=True)
        if hosp and (hosp.get("emergency_contact") or hosp.get("primary_contact")): c3.link_button("Call hospital",f"tel:{str(hosp.get('emergency_contact') or hosp.get('primary_contact')).split(',')[0].replace(' ','')}",use_container_width=True)
    with tabs[1]:
        readings=pd.DataFrame(db.query("SELECT * FROM vital_readings WHERE patient_id=? ORDER BY recorded_at",(patient_id,)))
        labs=pd.DataFrame(db.query("SELECT * FROM lab_reports WHERE patient_id=? ORDER BY report_date",(patient_id,)))
        visits=pd.DataFrame(db.query("SELECT * FROM anc_visits WHERE patient_id=? ORDER BY visit_date DESC",(patient_id,)))
        assessments=pd.DataFrame(db.query("SELECT * FROM model_assessments WHERE patient_id=? ORDER BY assessment_time",(patient_id,)))
        if not readings.empty:
            readings["recorded_at"]=parse_datetime_series(readings["recorded_at"]); readings=readings.dropna(subset=["recorded_at"])
            if len(readings)>=2:
                bp=build_bp_trend(readings,"Blood-pressure history")
                vit=build_vital_trend(readings,"Heart rate, oxygen and temperature history")
                if bp is not None: st.plotly_chart(bp,use_container_width=True)
                if vit is not None: st.plotly_chart(vit,use_container_width=True)
            else:
                st.info("Only one vital record is available; values are shown in the Overview tab.")
        if not labs.empty:
            labs["report_date"]=parse_datetime_series(labs["report_date"]); labs=labs.dropna(subset=["report_date"])
            c1,c2,c3=st.columns(3)
            for holder,col,title,unit,ref in [
                (c1,"haemoglobin","Haemoglobin","g/dL",11.0),
                (c2,"blood_glucose","Blood glucose","mg/dL",None),
                (c3,"platelet_count","Platelet count","10³/µL",150.0),
            ]:
                if col in labs and pd.to_numeric(labs[col],errors="coerce").notna().sum()>=2:
                    fig=build_single_metric_trend(labs,"report_date",col,title,unit,ref)
                    if fig is not None: holder.plotly_chart(fig,use_container_width=True)
            st.dataframe(labs[[c for c in ["report_date","haemoglobin","blood_glucose","urine_protein","platelet_count","report_source","verified"] if c in labs]],hide_index=True,use_container_width=True)
        if not assessments.empty:
            assessments["assessment_time"]=parse_datetime_series(assessments["assessment_time"]); assessments=assessments.dropna(subset=["assessment_time"])
            fig=build_risk_trend(assessments,"Maternal-risk screening history")
            if fig is not None: st.plotly_chart(fig,use_container_width=True)
        if not visits.empty:
            st.dataframe(visits[[c for c in ["visit_date","gestational_week","systolic_bp","diastolic_bp","doctor_observation","prescription","next_visit_date","visit_status"] if c in visits]],hide_index=True,use_container_width=True)
    with tabs[2]:
        schemes=applications_for_patient(patient_id,lang)
        if not schemes: st.info(tr("no_data",lang))
        for app in schemes:
            info=scheme_info(app["scheme_name"],lang)
            st.markdown(f"<div class='patient-card'><b>{html.escape(info['name'])}</b><div class='patient-meta'>{html.escape(str(app.get('eligibility_status') or 'Pending'))} • {html.escape(str(app.get('application_status') or 'Pending'))}</div><div>{html.escape(info['benefit'])}</div><div class='small-note'>{html.escape(info['criteria'])}</div></div>",unsafe_allow_html=True)
    with tabs[3]:
        res=patient_resources(patient_id)
        st.dataframe(pd.DataFrame(res),hide_index=True,use_container_width=True) if res else st.info(tr("no_data",lang))
        n=s.get("nutrition") or {}
        foods=[x.strip() for x in str(n.get("recommended_foods") or "").split(";") if x.strip()]
        if foods:
            st.markdown("**Recommended diet / सुझाया गया आहार**")
            st.markdown("".join(f"<span class='food-chip'>🥗 {html.escape(translate_food_name(x,lang))}</span>" for x in foods),unsafe_allow_html=True)
        else: st.info("Personalised diet is pending latest validated records.")
    with tabs[4]:
        _asha_visit_form(patient_id,worker_id,lang)


def _asha_visit_form(patient_id: str, worker_id: str, lang: str) -> None:
    with st.form(f"asha_visit_{patient_id}"):
        c1,c2,c3=st.columns(3)
        visit_date=c1.date_input("Visit date",value=date.today())
        next_date=c2.date_input("Next ANC date",value=date.today()+timedelta(days=28))
        week=c3.number_input("Gestational week",min_value=1,max_value=42,value=int((db.query_one('SELECT gestational_week FROM beneficiaries WHERE patient_id=?',(patient_id,)) or {}).get('gestational_week') or 24),step=1)
        c4,c5,c6,c7=st.columns(4)
        sys=c4.number_input("Systolic BP",min_value=70,max_value=220,value=118)
        dia=c5.number_input("Diastolic BP",min_value=40,max_value=140,value=76)
        hr=c6.number_input("Heart rate",min_value=40,max_value=180,value=82)
        spo2=c7.number_input("SpO₂",min_value=70,max_value=100,value=98)
        c8,c9,c10=st.columns(3)
        weight=c8.number_input("Weight (kg)",min_value=30.0,max_value=180.0,value=60.0,step=.1)
        hb=c9.number_input("Haemoglobin (g/dL)",min_value=3.0,max_value=20.0,value=10.5,step=.1)
        glucose=c10.number_input("Blood glucose (mg/dL)",min_value=40.0,max_value=500.0,value=105.0,step=1.0)
        urine_protein=st.selectbox("Urine protein",["Negative","Trace","+1","+2","+3"])
        symptoms=st.multiselect("Symptoms",["Severe headache","Blurred vision","Vaginal bleeding","Breathlessness","Swelling","Fever","Convulsions"])
        observation=st.text_area("Doctor/ASHA observation")
        prescription=st.text_area("Prescription or supplement advice")
        referral=st.selectbox("Referral decision",["No referral","PHC review","CHC referral","Emergency hospital referral"])
        submitted=st.form_submit_button("Save ANC visit and reports",type="primary",use_container_width=True)
    if submitted:
        now=datetime.now().isoformat(timespec="seconds")
        visit_id=f"ANC-{patient_id}-{datetime.now().strftime('%Y%m%d%H%M%S%f')}"; lab_id=f"LAB-{patient_id}-{datetime.now().strftime('%Y%m%d%H%M%S%f')}"; reading_id=f"MAN-{patient_id}-{datetime.now().strftime('%Y%m%d%H%M%S%f')}"
        symptom_map={x.lower().replace(' ','_'):True for x in symptoms}
        db.execute("INSERT INTO anc_visits(visit_id,patient_id,visit_date,provider_name,facility_id,gestational_week,systolic_bp,diastolic_bp,weight_kg,symptoms_json,doctor_observation,prescription,next_visit_date,visit_status,verified) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(visit_id,patient_id,visit_date.isoformat(),worker_id,_worker(worker_id).get('assigned_facility_id'),week,sys,dia,weight,json.dumps(symptom_map),observation or referral,prescription,next_date.isoformat(),"Completed",1))
        db.execute("INSERT INTO lab_reports(lab_id,patient_id,report_date,haemoglobin,blood_glucose,urine_protein,report_source,verified) VALUES(?,?,?,?,?,?,?,?)",(lab_id,patient_id,visit_date.isoformat(),hb,glucose,urine_protein,"ASHA/clinical visit entry",1))
        db.execute("INSERT INTO vital_readings(reading_id,patient_id,recorded_at,heart_rate_bpm,spo2_percent,body_temperature_f,systolic_bp_mmhg,diastolic_bp_mmhg,respiratory_rate_per_minute,reading_quality,source,activity_level,is_simulated,record_origin) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(reading_id,patient_id,now,hr,spo2,98.2,sys,dia,16,"Verified manual","ASHA clinical visit","Not recorded",0,"field_worker_entry"))
        db.audit(worker_id,"SAVE_ANC_VISIT","beneficiary",patient_id,{"visit_id":visit_id,"lab_id":lab_id,"referral":referral})
        create_notification("beneficiary",patient_id,patient_id,"Health Record","New ANC report saved",f"Your ASHA worker saved an ANC visit and laboratory report dated {visit_date.isoformat()}.")
        st.success("ANC visit, vitals and laboratory report saved. The beneficiary portal is updated.")
        st.rerun()


def _emergency_workflow(e: dict, worker_id: str, lang: str) -> None:
    allowed=["ASHA Acknowledged","Patient Contacted","Transport Arranged","Referred to Hospital","Reached Hospital","Treatment in Progress"]
    new_status=st.selectbox("Update care-case status",allowed,key=f"status_{e['emergency_id']}")
    note=st.text_input("Status note",key=f"note_{e['emergency_id']}")
    if st.button("Save status",key=f"save_status_{e['emergency_id']}"):
        update_emergency_status(e["emergency_id"],new_status,worker_id,note); st.rerun()
    with st.expander("Mark Treatment Completed"):
        facility=st.text_input("Treatment facility",key=f"tf_{e['emergency_id']}")
        summary=st.text_area("Treatment/action summary",key=f"ts_{e['emergency_id']}")
        if st.button("Treatment Completed - Beneficiary Confirmation Pending",key=f"complete_{e['emergency_id']}"):
            try:
                update_emergency_status(e["emergency_id"],"Treatment Completed — Patient Confirmation Pending",worker_id,"Worker marked treatment complete",{"treatment_facility":facility,"treatment_summary":summary,"treatment_time":datetime.now().isoformat(timespec="seconds")})
                create_notification("beneficiary",e["patient_id"],e["patient_id"],"Treatment Confirmation","Please confirm treatment","Your ASHA worker marked treatment completed. Confirm whether you received treatment.")
                st.success("Waiting for beneficiary confirmation"); st.rerun()
            except ValueError as exc: st.error(str(exc))


def _reports_resources(worker_id: str, lang: str) -> None:
    w=_worker(worker_id)
    inv=pd.DataFrame(db.query("SELECT * FROM resource_inventory WHERE lower(state)=lower(?) AND lower(district)=lower(?)",(w.get("state"),w.get("district"))))
    if not inv.empty:
        inv["shortage_quantity"]=(inv["required_quantity"]-inv["available_quantity"]).clip(lower=0)
        st.plotly_chart(px.bar(inv,x="resource_name",y=["available_quantity","required_quantity"],barmode="group",title="Available versus required resources"),use_container_width=True)
        st.dataframe(inv[["resource_name","available_quantity","required_quantity","shortage_quantity","unit","stock_status"]],hide_index=True,use_container_width=True)
    with st.form("resource_request"):
        resource=st.text_input(tr("resource_required",lang),value="IFA tablets"); quantity=st.number_input("Requested quantity",min_value=1,value=100); reason=st.text_area("Reason",value="Stock required for assigned beneficiaries")
        if st.form_submit_button(tr("raise_request",lang),type="primary"):
            db.execute("INSERT INTO resource_requests(worker_id,facility_id,resource_name,requested_quantity,reason,status,requested_at) VALUES(?,?,?,?,?,?,?)",(worker_id,w.get("assigned_facility_id"),resource,quantity,reason,"Pending Review",datetime.now().isoformat(timespec="seconds"))); st.success(tr("database_saved",lang)); st.rerun()


def _scheme_verification(worker_id: str, lang: str) -> None:
    docs=db.query("""SELECT d.*,s.scheme_name,s.application_status,s.eligibility_status,s.required_documents,s.missing_documents,
        b.patient_name,b.gestational_week,b.contact_number
        FROM scheme_documents d
        JOIN scheme_applications s ON s.application_id=d.application_id
        JOIN beneficiaries b ON b.patient_id=d.patient_id
        JOIN assignments a ON a.patient_id=b.patient_id
        WHERE a.worker_id=? AND d.verification_status IN ('ASHA Verification Pending','Corrections Required')
        ORDER BY CASE d.verification_status WHEN 'ASHA Verification Pending' THEN 1 ELSE 2 END,d.uploaded_at DESC""",(worker_id,))
    if not docs:
        st.info("No scheme document is awaiting review." if lang=="en" else "कोई योजना दस्तावेज़ समीक्षा के लिए लंबित नहीं है।")
        return
    for d in docs:
        with st.expander(f"{d['patient_name']} — {d['scheme_name']} — {d['verification_status']}"):
            st.write(f"Patient: {d['patient_id']} • {d.get('gestational_week') or '—'} weeks • ☎ {d.get('contact_number') or 'Not recorded'} • Uploaded: {format_dt(d['uploaded_at'],lang)}")
            st.write(f"Eligibility: {d.get('eligibility_status') or 'Verification pending'}  ")
            st.write(f"Required documents: {d.get('required_documents') or 'See official scheme rules'}  ")
            st.write(f"Recorded missing documents: {d.get('missing_documents') or 'None identified'}")
            path=PROJECT/d["stored_path"]
            if path.exists():
                st.download_button("Open document for authorized review",path.read_bytes(),file_name=d["document_name"],mime=d["mime_type"],key=f"download_{d['document_id']}")
            else:
                st.warning("The demonstration document file is unavailable; metadata remains available for workflow testing.")
            note=st.text_input("Verification note",key=f"verify_note_{d['document_id']}")
            c1,c2=st.columns(2)
            if c1.button("Verify document",key=f"verify_{d['document_id']}",use_container_width=True):
                db.execute("UPDATE scheme_documents SET verification_status='Verified',verification_note=?,verified_by=?,verified_at=? WHERE document_id=?",(note or "Verified against available demonstration metadata",worker_id,datetime.now().isoformat(timespec="seconds"),d["document_id"]))
                db.execute("UPDATE scheme_applications SET application_status='ASHA Verified',updated_at=? WHERE application_id=?",(datetime.now().isoformat(timespec="seconds"),d["application_id"]))
                create_notification("beneficiary",d["patient_id"],d["patient_id"],"Scheme Verification",f"{d['scheme_name']} documents verified", "Your assigned ASHA worker completed document verification. Official submission/approval remains pending.")
                st.rerun()
            if c2.button("Request clearer upload",key=f"reupload_{d['document_id']}",use_container_width=True):
                db.execute("UPDATE scheme_documents SET verification_status='Corrections Required',verification_note=?,verified_by=?,verified_at=? WHERE document_id=?",(note or "Please upload a clearer or complete document.",worker_id,datetime.now().isoformat(timespec="seconds"),d["document_id"]))
                db.execute("UPDATE scheme_applications SET application_status='Corrections Required',updated_at=? WHERE application_id=?",(datetime.now().isoformat(timespec="seconds"),d["application_id"]))
                create_notification("beneficiary",d["patient_id"],d["patient_id"],"Scheme Correction",f"{d['scheme_name']} document correction required",note or "Please upload a clearer or complete document.")
                st.rerun()

def _chatbot(worker_id: str, lang: str) -> None:
    qs=suggested_questions("field_worker",lang); selected=st.selectbox("Suggested questions",[""]+qs)
    prompt=st.text_input(tr("chat_prompt",lang),key="worker_assistant_input")
    if st.button("Ask ASHA Assistant",type="primary"):
        q=prompt or selected
        if q:
            response=answer("field_worker",worker_id,q,lang); st.session_state.worker_assistant_answer=response
    if st.session_state.get("worker_assistant_answer"):
        st.markdown(st.session_state.worker_assistant_answer); speech_button(st.session_state.worker_assistant_answer,lang,key="worker_speech")
