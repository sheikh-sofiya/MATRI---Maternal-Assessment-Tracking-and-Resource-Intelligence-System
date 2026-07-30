from __future__ import annotations

import html
from datetime import datetime

import pandas as pd
import plotly.express as px
import pydeck as pdk
import streamlit as st

from localization.translations import tr
from services import database_service as db
from services.assessment_service import patient_snapshot, update_emergency_status
from services.chatbot_service import answer, suggested_questions
from services.clinical_service import disease_screening_summary, patient_resources
from services.hospital_service import directions_url, google_maps_url
from ui.components import app_header, risk_badge, section_heading, speech_button
from ui.chart_helpers import build_anc_reason_chart, build_resource_shortage_chart, build_scheme_status_chart
from utils.formatters import format_dt, percentage


def render(user: dict) -> None:
    lang=st.session_state.language
    pages=[tr("command_centre",lang),tr("analytics_reports",lang)]
    st.markdown("<div class='nav-radio'>",unsafe_allow_html=True)
    page=st.radio("Page",pages,index=int(st.session_state.get("active_page",0)),horizontal=True,label_visibility="collapsed",key="official_nav")
    st.markdown("</div>",unsafe_allow_html=True)
    idx=pages.index(page); st.session_state.active_page=idx
    app_header(user,lang,page)
    if idx==0: command_centre(user["entity_id"],lang)
    else: analytics_reports(user["entity_id"],lang)


def _official(official_id: str) -> dict:
    return db.query_one("SELECT * FROM health_officials WHERE official_id=?",(official_id,)) or {}


def _scope_sql(o: dict, alias: str="b") -> tuple[str,tuple]:
    if (o.get("jurisdiction_level") or "District").lower()=="state": return f"lower({alias}.state)=lower(?)",(o.get("state"),)
    return f"lower({alias}.state)=lower(?) AND lower({alias}.district)=lower(?)",(o.get("state"),o.get("district"))


def _regional_records(o: dict) -> pd.DataFrame:
    where,params=_scope_sql(o,"b")
    return pd.DataFrame(db.query(f"""SELECT b.*,a.worker_id,a.official_id,a.facility_id,fw.worker_name,h.hospital_name,fa.distance_km,
    ma.overall_risk,ma.overall_risk_probability,ma.anc_skip_probability,ma.anc_skip_label,ma.preeclampsia_severe_features_risk,ma.anemia_cbc_risk,
    lr.haemoglobin,lr.blood_glucose,lr.urine_protein,
    (SELECT COUNT(*) FROM anc_visits av WHERE av.patient_id=b.patient_id) anc_visit_count,
    (SELECT COUNT(*) FROM emergency_cases e WHERE e.patient_id=b.patient_id AND e.resolution_status!='Closed') active_emergency
    FROM beneficiaries b LEFT JOIN assignments a ON a.patient_id=b.patient_id LEFT JOIN field_workers fw ON fw.worker_id=a.worker_id
    LEFT JOIN hospitals h ON h.facility_id=a.facility_id LEFT JOIN facility_assignments fa ON fa.patient_id=b.patient_id
    LEFT JOIN model_assessments ma ON ma.assessment_id=(SELECT assessment_id FROM model_assessments WHERE patient_id=b.patient_id ORDER BY assessment_time DESC LIMIT 1)
    LEFT JOIN lab_reports lr ON lr.lab_id=(SELECT lab_id FROM lab_reports WHERE patient_id=b.patient_id ORDER BY report_date DESC LIMIT 1)
    WHERE {where}""",params))


def command_centre(official_id: str, lang: str) -> None:
    o=_official(official_id); df=_regional_records(o)
    st.markdown(f"### {tr('welcome',lang)}, {html.escape(o.get('official_name',''))} 👨‍⚕️")
    st.caption(f"{o.get('designation','')} • {o.get('jurisdiction_level','')} • {o.get('district','')}, {o.get('state','')}")
    filtered=_filter_bar(df,lang)
    total=len(filtered); high=int(filtered["overall_risk"].isin(["High","Critical"]).sum()) if not filtered.empty else 0; critical=int((filtered.get("active_emergency",pd.Series(dtype=float)).fillna(0)>0).sum()) if not filtered.empty else 0; skip=int((filtered.get("anc_skip_probability",pd.Series(dtype=float)).fillna(0)>=.55).sum()) if not filtered.empty else 0
    cols=st.columns(5)
    for c,(label,val,icon) in zip(cols,[(tr("total_patients",lang),total,"👥"),(tr("high_risk",lang),high,"⚠"),(tr("critical_alerts",lang),critical,"🚨"),("ANC skip >=55%" if lang=="en" else "ANC चूक >=55%",skip,"📅"),("Reports pending" if lang=="en" else "लंबित रिपोर्ट",db.query_one("SELECT COUNT(*) n FROM tasks WHERE status='Pending'",())["n"],"📋")]): c.metric(f"{icon} {label}",val)
    section_heading("Maternal Emergency Facility Readiness" if lang=="en" else "मातृ आपात सुविधा तैयारी")
    _hospital_readiness(o,lang)
    left,right=st.columns([1.35,1],gap="large")
    with left:
        section_heading("Live authorized patient map" if lang=="en" else "अधिकृत लाइव रोगी मानचित्र")
        _patient_map(filtered,official_id,lang)
        section_heading(tr("region_wise_risk",lang))
        _risk_chart(filtered)
    with right:
        section_heading(tr("alerts_notifications",lang))
        _alert_panel(filtered,official_id,lang)
        section_heading("Region-wise resource shortage" if lang=="en" else "क्षेत्रवार संसाधन कमी")
        _resource_shortage_chart(o)


def _filter_bar(df: pd.DataFrame, lang: str) -> pd.DataFrame:
    if df.empty: st.info(tr("no_data",lang)); return df
    c1,c2,c3,c4=st.columns(4)
    district=c1.selectbox("District" if lang=="en" else "जिला",["All"]+sorted(df.district.dropna().unique().tolist()),key="off_dist")
    block=c2.selectbox("Block" if lang=="en" else "ब्लॉक",["All"]+sorted(df.block.dropna().unique().tolist()),key="off_block")
    facility=c3.selectbox("Facility" if lang=="en" else "सुविधा",["All"]+sorted(df.hospital_name.dropna().unique().tolist()),key="off_fac")
    risk=c4.selectbox("Risk" if lang=="en" else "जोखिम",["All","Critical","High","Moderate","Low","Assessment Pending"],key="off_risk")
    out=df.copy()
    if district!="All": out=out[out.district==district]
    if block!="All": out=out[out.block==block]
    if facility!="All": out=out[out.hospital_name==facility]
    if risk!="All": out=out[out.overall_risk.fillna("Assessment Pending")==risk]
    return out


def _hospital_readiness(o: dict, lang: str) -> None:
    where="lower(state)=lower(?)"; params=(o.get("state"),)
    if (o.get("jurisdiction_level") or "District").lower()!="state": where+=" AND lower(district)=lower(?)"; params+=(o.get("district"),)
    rows=pd.DataFrame(db.query(f"SELECT hospital_name,district,obstetric_services_flag,emergency_service_flag,blood_bank_flag,ambulance_flag,icu_or_hdu_flag,operation_theatre_flag,capability_score FROM hospitals WHERE {where} ORDER BY capability_score DESC LIMIT 10",params))
    if rows.empty: st.info("No verified facilities are mapped."); return
    rows["readiness"]=rows.apply(lambda r:"Fully ready" if r[["obstetric_services_flag","emergency_service_flag","blood_bank_flag","operation_theatre_flag"]].sum()>=4 else "Partial readiness" if r["obstetric_services_flag"] and r["emergency_service_flag"] else "Limited readiness",axis=1)
    st.dataframe(rows.rename(columns={"hospital_name":"Facility","obstetric_services_flag":"Obstetric","emergency_service_flag":"Emergency","blood_bank_flag":"Blood bank","ambulance_flag":"Ambulance","icu_or_hdu_flag":"ICU/HDU","operation_theatre_flag":"OT/C-section"}),hide_index=True,use_container_width=True)


def _patient_map(df: pd.DataFrame, official_id: str, lang: str) -> None:
    if df.empty: st.info(tr("no_data",lang)); return
    records=[]
    for row in df.dropna(subset=["latitude","longitude"]).to_dict("records"):
        disease=disease_screening_summary(row["patient_id"],"en"); warnings=", ".join(x["condition"] for x in disease if x["level"] in {"High","Moderate"}) or "No major warning"
        resources=patient_resources(row["patient_id"]); need=", ".join(x["resource_name"] for x in resources if x.get("status")!="Allocated") or "No pending resource"
        row["risk"]=row.get("overall_risk") or "Assessment Pending"; row["anc_skip"]=percentage(row.get("anc_skip_probability")); row["disease"]=warnings; row["resource_need"]=need
        color={"Critical":[174,23,23,230],"High":[220,64,54,215],"Moderate":[227,148,30,205],"Low":[26,141,92,190],"Assessment Pending":[105,105,125,165]}.get(row["risk"],[105,105,125,165]); row["color"]=color; records.append(row)
    if not records: st.info("No verified patient coordinates are available."); return
    map_df=pd.DataFrame(records)
    deck=pdk.Deck(map_style="https://basemaps.cartocdn.com/gl/positron-gl-style/style.json",initial_view_state=pdk.ViewState(latitude=float(map_df.latitude.mean()),longitude=float(map_df.longitude.mean()),zoom=9),layers=[pdk.Layer("ScatterplotLayer",map_df,get_position="[longitude,latitude]",get_radius=430,get_fill_color="color",pickable=True,auto_highlight=True)],tooltip={"html":"<b>{patient_name}</b><br>ID: {patient_id}<br>Phone: {contact_number}<br>Risk: {risk}<br>ANC skip: {anc_skip}<br>Disease screen: {disease}<br>Resource need: {resource_need}"})
    st.pydeck_chart(deck,use_container_width=True)
    st.caption("Authorized patient-level map: tooltip includes name, ID, contact, risk, ANC-skip probability, disease screening and resource need." if lang=="en" else "अधिकृत रोगी-स्तरीय मानचित्र: नाम, आईडी, संपर्क, जोखिम, ANC चूक संभावना, रोग स्क्रीनिंग और संसाधन आवश्यकता दिखाई जाती है।")


def _risk_chart(df: pd.DataFrame) -> None:
    if df.empty:return
    g=df.assign(overall_risk=df.overall_risk.fillna("Assessment Pending")).groupby(["block","overall_risk"]).size().reset_index(name="Patients")
    st.plotly_chart(px.bar(g,x="block",y="Patients",color="overall_risk",barmode="stack",title="Risk distribution by block"),use_container_width=True)


def _resource_shortage_chart(o: dict) -> None:
    where="lower(state)=lower(?)"; params=(o.get("state"),)
    if (o.get("jurisdiction_level") or "District").lower()!="state":
        where+=" AND lower(district)=lower(?)"; params+=(o.get("district"),)
    inv=pd.DataFrame(db.query(f"SELECT facility_id,district,resource_name,available_quantity,required_quantity FROM resource_inventory WHERE {where}",params))
    if inv.empty:
        st.info("No inventory data is available.")
        return
    fig=build_resource_shortage_chart(inv,"Shortage quantity by facility and resource")
    if fig is None:
        st.success("No current resource shortage is recorded.")
    else:
        st.plotly_chart(fig,use_container_width=True)

def _alert_panel(df: pd.DataFrame, official_id: str, lang: str) -> None:
    if df.empty:return
    alerts=df[df.overall_risk.isin(["Critical","High"])|(df.anc_skip_probability.fillna(0)>=.7)|(df.active_emergency.fillna(0)>0)].copy()
    if alerts.empty: st.success("No high-priority alert is pending."); return
    alerts["order"]=alerts.overall_risk.map({"Critical":1,"High":2}).fillna(3); alerts=alerts.sort_values(["order","anc_skip_probability"],ascending=[True,False])
    for row in alerts.head(12).to_dict("records"):
        st.markdown(f"<div class='alert-card'><div class='patient-head'><div><b>🚨 {html.escape(row['patient_name'])} ({row['patient_id']})</b><div class='patient-meta'>{row.get('age_years','—')} yrs • {row.get('gestational_week','—')} weeks • ASHA: {html.escape(str(row.get('worker_name') or 'Pending'))}</div><div class='patient-meta'>☎ {row.get('contact_number') or 'Not recorded'} • ANC skip: {percentage(row.get('anc_skip_probability'))}</div></div>{risk_badge(row.get('overall_risk') or 'Assessment Pending')}</div></div>",unsafe_allow_html=True)
        c1,c2,c3=st.columns(3)
        if row.get("contact_number"): c1.link_button("Call patient",f"tel:{row['contact_number']}",use_container_width=True)
        if row.get("latitude") is not None:
            origin=st.session_state.get(f"current_location_health_official_{official_id}")
            route=directions_url(origin["latitude"],origin["longitude"],row["latitude"],row["longitude"]) if origin else google_maps_url(row["latitude"],row["longitude"])
            c2.link_button("Open route",route,use_container_width=True)
        if c3.button("Review case",key=f"review_{row['patient_id']}",use_container_width=True): st.session_state.official_patient_review=row["patient_id"]
        if st.session_state.get("official_patient_review")==row["patient_id"]:
            with st.expander(f"Case details - {row['patient_name']}",expanded=True): _case_review(row["patient_id"],official_id,lang)


def _case_review(patient_id: str, official_id: str, lang: str) -> None:
    s=patient_snapshot(patient_id); p=s["patient"]; a=s["assessment"] or {}; lab=s["lab"] or {}; anc=s["anc"] or {}; e=s["emergency"]
    c1,c2,c3,c4=st.columns(4)
    c1.metric("Age",p.get("age_years") or "—"); c2.metric("Pregnancy",f"{p.get('gestational_week') or '—'} weeks"); c3.metric("ANC skip probability",percentage(a.get("anc_skip_probability"))); c4.metric("Latest risk",a.get("overall_risk") or "Pending")
    st.write(f"Contact: {p.get('contact_number')} | Emergency contact: {p.get('emergency_contact')} | Latest ANC: {anc.get('visit_date') or 'No record'} | Hb: {lab.get('haemoglobin') or 'Pending'}")
    disease=pd.DataFrame(disease_screening_summary(patient_id,lang)); st.dataframe(disease[["condition","level","explanation","method"]],hide_index=True,use_container_width=True)
    schemes=pd.DataFrame(db.query("SELECT scheme_name,eligibility_status,application_status,missing_documents FROM scheme_applications WHERE patient_id=?",(patient_id,))); resources=patient_resources(patient_id)
    c1,c2=st.columns(2)
    with c1:
        st.markdown("**Schemes**"); st.dataframe(schemes,hide_index=True,use_container_width=True) if not schemes.empty else st.info("No scheme record")
    with c2:
        st.markdown("**Resources**"); st.dataframe(pd.DataFrame(resources),hide_index=True,use_container_width=True) if resources else st.info("No resource record")
    if e:
        st.error(f"Active case {e['emergency_id']} - {e['status']}")
        if st.button("Acknowledge as Health Official",key=f"ack_{e['emergency_id']}"): update_emergency_status(e["emergency_id"],"Health Official Acknowledged",official_id,"Official acknowledged case"); st.rerun()
        reason=st.text_input("Override reason (mandatory only for official closure)",key=f"override_reason_{e['emergency_id']}")
        if st.button("Close with audited override",key=f"close_{e['emergency_id']}"):
            if not reason.strip(): st.error("Mandatory reason required.")
            else: update_emergency_status(e["emergency_id"],"Closed",official_id,"Health-official override",{"override_reason":reason,"resolution_status":"Closed","closed_at":datetime.now().isoformat(timespec="seconds")}); st.rerun()


def analytics_reports(official_id: str, lang: str) -> None:
    tabs=st.tabs(["Analytics" if lang=="en" else "विश्लेषण",tr("resources",lang),tr("schemes",lang),tr("workforce",lang)])
    with tabs[0]: _analytics_tab(official_id,lang)
    with tabs[1]: _resources_tab(official_id,lang)
    with tabs[2]: _schemes_tab(official_id,lang)
    with tabs[3]: _workforce_tab(official_id,lang)


def _analytics_tab(official_id: str, lang: str) -> None:
    o=_official(official_id); df=_regional_records(o)
    if df.empty:
        st.info(tr("no_data",lang)); return
    critical=int((df.active_emergency.fillna(0)>0).sum())
    high=int((df.overall_risk=="High").sum())
    pending_labs=int(df.haemoglobin.isna().sum())
    where_inv="lower(state)=lower(?)"; inv_params=(o.get("state"),)
    if (o.get("jurisdiction_level") or "District").lower()!="state":
        where_inv+=" AND lower(district)=lower(?)"; inv_params+=(o.get("district"),)
    shortage_facilities=db.query_one(f"SELECT COUNT(DISTINCT facility_id) n FROM resource_inventory WHERE {where_inv} AND required_quantity>available_quantity",inv_params)["n"]
    c1,c2,c3,c4=st.columns(4)
    c1.metric("Unresolved critical / high care cases",critical)
    c2.metric("High-risk screening cases",high)
    c3.metric("Awaiting laboratory reports",pending_labs)
    c4.metric("Facilities with shortages",shortage_facilities)

    top1,top2=st.columns(2,gap="large")
    with top1:
        inv=pd.DataFrame(db.query(f"SELECT facility_id,district,resource_name,available_quantity,required_quantity FROM resource_inventory WHERE {where_inv}",inv_params))
        fig=build_resource_shortage_chart(inv,"Region and facility resource scarcity")
        if fig is None: st.success("No resource shortage is recorded.")
        else: st.plotly_chart(fig,use_container_width=True)
    with top2:
        patient_ids=df.patient_id.tolist()
        placeholders=','.join('?' for _ in patient_ids)
        assessments=pd.DataFrame(db.query(f"""SELECT m.patient_id,m.anc_skip_reasons_json
            FROM model_assessments m
            WHERE m.patient_id IN ({placeholders})
              AND m.assessment_time=(SELECT MAX(m2.assessment_time) FROM model_assessments m2 WHERE m2.patient_id=m.patient_id)""",tuple(patient_ids))) if patient_ids else pd.DataFrame()
        reason_values=assessments.get("anc_skip_reasons_json",pd.Series(dtype=object)).tolist() if not assessments.empty else []
        fig=build_anc_reason_chart(reason_values,"Factors contributing to ANC visit-skip probability")
        if fig is None: st.info("No recorded ANC attendance-support factors are available.")
        else: st.plotly_chart(fig,use_container_width=True)

    middle1,middle2=st.columns(2,gap="large")
    with middle1:
        disease_rows=[]
        for patient in df.to_dict("records"):
            for item in disease_screening_summary(patient["patient_id"],"en"):
                if item["level"] in {"High","Moderate"}:
                    disease_rows.append({"District":patient.get("district") or "Unknown","Condition":item["condition"],"Level":item["level"]})
        disease=pd.DataFrame(disease_rows)
        if disease.empty:
            st.info("No elevated disease/complication screening result is recorded.")
        else:
            grouped=disease.groupby(["District","Condition"]).size().reset_index(name="Cases")
            st.plotly_chart(px.bar(grouped,x="District",y="Cases",color="Condition",barmode="stack",title="Disease and complication screening by region"),use_container_width=True)
    with middle2:
        unresolved=pd.DataFrame(db.query("SELECT case_level,status,COUNT(*) Cases FROM emergency_cases WHERE resolution_status!='Closed' GROUP BY case_level,status"))
        if unresolved.empty:
            st.success("No unresolved critical or high-risk care case is recorded.")
        else:
            st.plotly_chart(px.bar(unresolved,x="status",y="Cases",color="case_level",barmode="stack",title="Unresolved critical and high-risk care workflow"),use_container_width=True)

    bottom1,bottom2=st.columns(2,gap="large")
    with bottom1:
        applications=pd.DataFrame(db.query(f"SELECT s.scheme_name,s.application_status FROM scheme_applications s JOIN beneficiaries b ON b.patient_id=s.patient_id WHERE {_scope_sql(o,'b')[0]}",_scope_sql(o,'b')[1]))
        fig=build_scheme_status_chart(applications,"Scheme workflow by scheme")
        if fig is not None: st.plotly_chart(fig,use_container_width=True)
    with bottom2:
        where,params=_scope_sql(o,"b")
        workers=pd.DataFrame(db.query(f"""SELECT fw.worker_name,COUNT(DISTINCT a.patient_id) beneficiaries,
            COUNT(DISTINCT CASE WHEN t.status='Pending' THEN t.task_id END) pending_tasks,
            COUNT(DISTINCT CASE WHEN e.resolution_status!='Closed' THEN e.emergency_id END) unresolved_cases
            FROM field_workers fw
            LEFT JOIN assignments a ON a.worker_id=fw.worker_id
            LEFT JOIN beneficiaries b ON b.patient_id=a.patient_id
            LEFT JOIN tasks t ON t.worker_id=fw.worker_id AND t.patient_id=b.patient_id
            LEFT JOIN emergency_cases e ON e.patient_id=b.patient_id
            WHERE {where} GROUP BY fw.worker_id,fw.worker_name""",params))
        if not workers.empty:
            st.plotly_chart(px.bar(workers,x="worker_name",y=["beneficiaries","pending_tasks","unresolved_cases"],barmode="group",title="ASHA workload and unresolved work"),use_container_width=True)
    st.caption("Screening estimates support prioritisation and do not confirm a clinical diagnosis. Every chart is calculated from persistent database records.")

def _resources_tab(official_id: str, lang: str) -> None:
    o=_official(official_id); where="lower(state)=lower(?)"; params=(o.get("state"),)
    if (o.get("jurisdiction_level") or "District").lower()!="state": where+=" AND lower(district)=lower(?)"; params+=(o.get("district"),)
    inv=pd.DataFrame(db.query(f"SELECT * FROM resource_inventory WHERE {where}",params))
    if not inv.empty:
        inv["shortage"]=(inv.required_quantity-inv.available_quantity).clip(lower=0); st.dataframe(inv,hide_index=True,use_container_width=True)
    requests=pd.DataFrame(db.query("SELECT r.*,fw.worker_name FROM resource_requests r LEFT JOIN field_workers fw ON fw.worker_id=r.worker_id ORDER BY requested_at DESC"))
    for row in requests.head(30).to_dict("records"):
        with st.expander(f"{row['resource_name']} - {row.get('worker_name') or row['worker_id']} - {row['status']}"):
            st.write(row.get("reason")); c1,c2=st.columns(2)
            if row["status"]=="Pending Review" and c1.button("Approve",key=f"approve_{row['request_id']}"): db.execute("UPDATE resource_requests SET status='Approved',reviewed_by=?,reviewed_at=? WHERE request_id=?",(official_id,datetime.now().isoformat(timespec="seconds"),row["request_id"])); st.rerun()
            if row["status"]=="Pending Review" and c2.button("Clarification required",key=f"clarify_{row['request_id']}"): db.execute("UPDATE resource_requests SET status='Clarification Required',reviewed_by=?,reviewed_at=? WHERE request_id=?",(official_id,datetime.now().isoformat(timespec="seconds"),row["request_id"])); st.rerun()


def _schemes_tab(official_id: str, lang: str) -> None:
    o=_official(official_id); where,params=_scope_sql(o,"b")
    data=pd.DataFrame(db.query(f"SELECT s.*,b.patient_name,b.district,b.block FROM scheme_applications s JOIN beneficiaries b ON b.patient_id=s.patient_id WHERE {where} ORDER BY s.updated_at DESC",params))
    if data.empty:
        st.info(tr("no_data",lang)); return
    c1,c2,c3,c4=st.columns(4)
    c1.metric("Service/eligibility identified",int(data.eligibility_status.isin(["Eligible","Potentially Eligible","More Information Required","Service Entitlement Identified"]).sum()))
    c2.metric("Documents under review",int(data.application_status.isin(["Documents Uploaded","ASHA Verification Pending","Corrections Required"]).sum()))
    c3.metric("ASHA verified",int((data.application_status=="ASHA Verified").sum()))
    c4.metric("Approved / benefit availed",int(data.application_status.isin(["Approved","Benefit Availed"]).sum()))
    left,right=st.columns(2,gap="large")
    with left:
        fig=build_scheme_status_chart(data,"Scheme application workflow by scheme")
        if fig is not None: st.plotly_chart(fig,use_container_width=True)
    with right:
        region=data[data.eligibility_status.isin(["Eligible","Potentially Eligible","Service Entitlement Identified"])].groupby(["block","scheme_name"]).size().reset_index(name="Beneficiaries")
        if region.empty:
            st.info("No eligible/service-entitlement distribution is available.")
        else:
            st.plotly_chart(px.bar(region,x="block",y="Beneficiaries",color="scheme_name",barmode="stack",title="Eligible/service beneficiaries by block"),use_container_width=True)
    st.dataframe(data[["patient_name","patient_id","district","block","scheme_name","eligibility_status","application_status","missing_documents","updated_at"]],hide_index=True,use_container_width=True)

def _workforce_tab(official_id: str, lang: str) -> None:
    o=_official(official_id); where,params=_scope_sql(o,"b")
    workers=pd.DataFrame(db.query(f"""SELECT fw.worker_id,fw.worker_name,fw.district,COUNT(DISTINCT a.patient_id) beneficiaries,SUM(CASE WHEN ma.overall_risk IN ('High','Critical') THEN 1 ELSE 0 END) high_risk,SUM(CASE WHEN t.status='Pending' THEN 1 ELSE 0 END) pending_tasks,SUM(CASE WHEN e.resolution_status!='Closed' THEN 1 ELSE 0 END) unresolved_alerts FROM field_workers fw LEFT JOIN assignments a ON a.worker_id=fw.worker_id LEFT JOIN beneficiaries b ON b.patient_id=a.patient_id LEFT JOIN model_assessments ma ON ma.assessment_id=(SELECT assessment_id FROM model_assessments WHERE patient_id=b.patient_id ORDER BY assessment_time DESC LIMIT 1) LEFT JOIN tasks t ON t.worker_id=fw.worker_id AND t.patient_id=b.patient_id LEFT JOIN emergency_cases e ON e.patient_id=b.patient_id WHERE {where} GROUP BY fw.worker_id,fw.worker_name,fw.district""",params))
    if workers.empty: st.info(tr("no_data",lang)); return
    st.plotly_chart(px.bar(workers,x="worker_name",y=["beneficiaries","high_risk","pending_tasks","unresolved_alerts"],barmode="group",title="Workload and unresolved cases"),use_container_width=True); st.dataframe(workers,hide_index=True,use_container_width=True)


def _chatbot_tab(official_id: str, lang: str) -> None:
    qs=suggested_questions("health_official",lang); selected=st.selectbox("Suggested questions",[""]+qs,key="off_q"); prompt=st.text_input(tr("chat_prompt",lang),key="off_chat")
    if st.button("Ask Official Assistant",type="primary"):
        q=prompt or selected
        if q: st.session_state.off_answer=answer("health_official",official_id,q,lang)
    if st.session_state.get("off_answer"): st.markdown(st.session_state.off_answer); speech_button(st.session_state.off_answer,lang,key="off_speech")
