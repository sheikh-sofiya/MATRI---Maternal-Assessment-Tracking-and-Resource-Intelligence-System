from __future__ import annotations

import json
import math
import random
from datetime import date, datetime, timedelta
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

PROJECT = Path(__file__).resolve().parents[1]
SEED = PROJECT / "data" / "seed"
REF = PROJECT / "data" / "reference"
MODELS = PROJECT / "ml" / "artifacts"
SEED.mkdir(parents=True, exist_ok=True)
REF.mkdir(parents=True, exist_ok=True)

SOURCE_BASE = PROJECT / "data" / "source_data" / "Maternal_Health_Decision_Support_Data_Package"
RNG = np.random.default_rng(20260729)
random.seed(20260729)
TODAY = date(2026, 7, 29)


def haversine(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def risk_features(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    out["pulse_pressure_mmhg"] = out["systolic_bp_mmhg"] - out["diastolic_bp_mmhg"]
    out["mean_arterial_pressure_mmhg"] = (out["systolic_bp_mmhg"] + 2 * out["diastolic_bp_mmhg"]) / 3
    out["body_temperature_c"] = (out["body_temperature_f"] - 32) * 5 / 9
    out["shock_index"] = out["heart_rate_bpm"] / out["systolic_bp_mmhg"].replace(0, np.nan)
    return out


def platelet_features(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    out["ast_alt_ratio"] = out["ast_sgot_u_l"] / out["alt_sgpt_u_l"].replace(0, np.nan)
    out["bun_creatinine_ratio"] = out["bun_mg_dl"] / out["serum_creatinine_mg_dl"].replace(0, np.nan)
    out["platelet_mass_proxy"] = out["platelet_count_10e9_l"] * out["mean_platelet_volume_fl"]
    out["platelet_size_dispersion"] = out["platelet_distribution_width"] * out["platelet_large_cell_ratio_percent"]
    return out


def anemia_features(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    out["mentzer_index"] = out["mcv_fl"] / out["rbc_count_10e12_l"].replace(0, np.nan)
    out["hct_per_rbc"] = out["haematocrit_percent"] / out["rbc_count_10e12_l"].replace(0, np.nan)
    out["mch_mchc_ratio"] = out["mch_pg"] / out["mchc_g_dl"].replace(0, np.nan)
    return out


def predict_artifact(task_dir: str, frame: pd.DataFrame, engineer):
    artifact = joblib.load(MODELS / task_dir / "champion_pipeline.joblib")
    x = engineer(frame).reindex(columns=artifact["feature_columns"])
    encoded = artifact["pipeline"].predict(x)
    probs = artifact["pipeline"].predict_proba(x)
    labels = artifact["label_encoder"].inverse_transform(np.asarray(encoded, dtype=int))
    classes = [str(c) for c in artifact["label_encoder"].classes_]
    return labels, probs, classes


def engineer_anc(payload: dict, include_specialized: bool) -> pd.DataFrame:
    cols = [
        "Age_gap_in_year", "Division", "Place_residence", "Religion", "Mothers_Edu", "Birth_order",
        "Wealth_index", "BMI", "Media_Exposed", "Employment", "Internet_Use", "Migration",
        "Wanted_pregnancy", "Number_children", "Sex_HH", "Family_size", "Age_gap",
        "Mothers_age_last_birth", "marital_Status", "Husbands_occupation", "Husband_Edu",
        "Desire_child", "Newspaper", "Radio", "TV",
    ]
    if include_specialized:
        cols.insert(22, "Specialized_ANC")
    frame = pd.DataFrame([{c: payload.get(c) for c in cols}])
    for c in ["BMI", "Internet_Use"]:
        frame[c] = frame[c].replace(["", " "], np.nan)
    frame["education_gap"] = frame["Mothers_Edu"] - frame["Husband_Edu"]
    frame["education_max"] = frame[["Mothers_Edu", "Husband_Edu"]].max(axis=1)
    frame["education_min"] = frame[["Mothers_Edu", "Husband_Edu"]].min(axis=1)
    internet = pd.to_numeric(frame["Internet_Use"], errors="coerce").fillna(0)
    frame["media_channel_count"] = frame[["Newspaper", "Radio", "TV"]].sum(axis=1) + internet
    frame["low_information_access"] = ((frame["Media_Exposed"] == 0) & (frame["Place_residence"] == 0)).astype(int)
    frame["socioeconomic_vulnerability"] = ((frame["Wealth_index"] == 0).astype(int) + (frame["Mothers_Edu"] <= 1).astype(int) + (frame["Place_residence"] == 0).astype(int) + (frame["Media_Exposed"] == 0).astype(int))
    frame["children_birth_order_gap"] = frame["Number_children"] - frame["Birth_order"]
    frame["division_residence"] = frame["Division"].astype(str) + "_" + frame["Place_residence"].astype(str)
    frame["education_wealth"] = frame["Mothers_Edu"].astype(str) + "_" + frame["Wealth_index"].astype(str)
    frame["pregnancy_support_score"] = frame["Wanted_pregnancy"] + frame["Desire_child"]
    frame["digital_media_access"] = internet + frame["TV"]
    frame["household_vulnerability"] = ((frame["Sex_HH"] == 0).astype(int) + (frame["Family_size"] == 1).astype(int) + (frame["Employment"] == 0).astype(int))
    return frame


def predict_anc(payload: dict, stage="post"):
    name = "anc_post_first_contact" if stage == "post" else "anc_baseline_early_screen"
    artifact = joblib.load(MODELS / name / "model.joblib")
    frame = engineer_anc(payload, bool(artifact["include_specialized_anc"]))
    frame = frame.reindex(columns=artifact["feature_columns"])
    p1 = artifact["models"]["ridge_logistic"].predict_proba(frame)[:, 1]
    p2 = artifact["models"]["regularized_xgboost"].predict_proba(frame)[:, 1]
    raw = artifact["ridge_logistic_weight"] * p1 + artifact["xgboost_weight"] * p2
    p = float(artifact["calibrator"].predict_proba(raw.reshape(-1, 1))[:, 1][0])
    return p, int(p >= float(artifact["threshold"]))


def trimester_for(week: float) -> str:
    if week < 14:
        return "First"
    if week < 28:
        return "Second"
    return "Third"


def generate():
    demo = SOURCE_BASE / "07_Application_Demo_Seed"
    patients = pd.read_csv(demo / "beneficiary_profiles.csv").head(180).copy()
    workers = pd.read_csv(demo / "field_workers.csv").copy()
    officials = pd.read_csv(demo / "health_officials.csv").copy()
    assignments = pd.read_csv(demo / "worker_patient_assignments.csv")
    readings = pd.read_csv(demo / "wearable_vital_readings.csv")
    hospitals_all = pd.read_csv(SOURCE_BASE / "06_Facility_and_Region_Data/real_reference/hospital_directory_geocoded.csv")
    nutrition = pd.read_csv(SOURCE_BASE / "03_Nutrition_and_Resource_Recommendation/real_derived/nutrition_profile_records.csv").head(len(patients)).copy()
    nutrition_out = pd.read_csv(SOURCE_BASE / "03_Nutrition_and_Resource_Recommendation/rule_outputs/resource_and_diet_recommendations.csv").head(len(patients)).copy()
    socio = pd.read_csv(SOURCE_BASE / "04_Government_Scheme_Recommendation/real_derived/socioeconomic_profile_records.csv").head(len(patients)).copy()
    scheme_out = pd.read_csv(SOURCE_BASE / "04_Government_Scheme_Recommendation/rule_outputs/scheme_screening_results.csv").head(len(patients)).copy()
    anc_raw = pd.read_csv(SOURCE_BASE / "05_ANC_Adherence_and_Followup/real_reference/bdhs_2022_anc_original_coded.csv")
    cbc = pd.read_csv(SOURCE_BASE / "02_Complication_Screening/Severe_Anaemia/real_reference/reproductive_age_female_cbc_reference.csv")
    platelets = pd.read_csv(SOURCE_BASE / "02_Complication_Screening/Preeclampsia/real_reference/platelet_severity_reference.csv")
    cardiac = pd.read_csv(SOURCE_BASE / "02_Complication_Screening/Preeclampsia/real_reference/cardiac_study_reference.csv")

    # Approved demonstration identity aligned with the UI reference.
    default_id = "BEN00011"
    patients.loc[patients.patient_id == default_id, ["patient_name", "age_years", "gestational_week", "trimester", "latest_risk_level"]] = ["Sita Devi", 26, 24.0, "Second", "Moderate"]
    workers.loc[workers.worker_id == "FW015", ["worker_name", "contact_number"]] = ["Sunita Sharma", "9000000015"]
    officials = pd.concat([officials, pd.DataFrame([
        {"official_id":"HO011","official_name":"Dr. Rajesh Kumar","designation":"Block Medical Officer","state":"Maharashtra","district":"Mumbai","contact_number":"9100000011","record_origin":"realistic_demo_derived"},
        {"official_id":"HO012","official_name":"Dr. Neha Patil","designation":"Maternal Health Officer","state":"Maharashtra","district":"Mumbai","contact_number":"9100000012","record_origin":"realistic_demo_derived"},
    ])], ignore_index=True)

    # Keep only facility data useful to the demo regions, prioritising capability/contact records.
    regions = pd.concat([workers[["state","district"]], officials[["state","district"]]]).drop_duplicates()
    selected_facilities = []
    for state, district in regions.itertuples(index=False):
        sub = hospitals_all[(hospitals_all.state.str.lower() == str(state).lower()) & (hospitals_all.district.str.lower() == str(district).lower())].copy()
        if sub.empty:
            sub = hospitals_all[hospitals_all.state.str.lower() == str(state).lower()].copy()
        sub["capability_score"] = sub[["obstetric_services_flag","emergency_service_flag","blood_bank_flag","ambulance_flag","icu_or_hdu_flag","operation_theatre_flag"]].fillna(0).sum(axis=1)
        sub["has_contact"] = sub[["primary_contact","emergency_contact","ambulance_contact"]].notna().any(axis=1).astype(int)
        selected_facilities.append(sub.sort_values(["capability_score","has_contact"], ascending=False).head(12))
    hospitals = pd.concat(selected_facilities, ignore_index=True).drop_duplicates("facility_id")
    assigned_ids = assignments[assignments.patient_id.isin(patients.patient_id)].facility_id.unique()
    hospitals = pd.concat([hospitals, hospitals_all[hospitals_all.facility_id.isin(assigned_ids)]], ignore_index=True).drop_duplicates("facility_id")
    hospitals["data_label"] = "Verified project facility data from uploaded hospital directory"
    hospitals.to_csv(SEED / "hospitals.csv", index=False)

    # Patient enrichment from real-derived distributions.
    patients = patients.reset_index(drop=True)
    patients["block"] = patients["district"]
    patients["village"] = [f"Ward {1 + (i % 12)}" for i in range(len(patients))]
    patients["pincode"] = [str(400001 + (i % 80)) if s == "Maharashtra" else str(100000 + (i * 137) % 899999) for i, s in enumerate(patients.state)]
    patients["address"] = patients["village"] + ", " + patients["district"] + ", " + patients["state"]
    patients["emergency_contact"] = [str(9820000000 + i) for i in range(1, len(patients)+1)]
    patients["preferred_language"] = np.where(np.arange(len(patients)) % 3 == 0, "hi", "en")
    patients["height_cm"] = nutrition.height_cm.values
    patients["weight_kg"] = nutrition.current_weight_kg.values
    patients["bmi"] = nutrition.bmi.values
    patients["food_preference"] = np.where(nutrition.vegetarian_preference.values == 1, "Vegetarian", "No restriction")
    patients["allergies"] = np.where(np.arange(len(patients)) % 19 == 0, "Peanuts", "None recorded")
    patients["income_category"] = nutrition.wealth_index.str.title().values
    patients["social_category"] = socio.social_category.astype(str).values
    patients["bank_account_available"] = socio.beneficiary_bank_account_available.values
    patients["aadhaar_available"] = socio.aadhaar_available.astype(str).values
    patients["consent_status"] = 1
    patients["registration_date"] = [(TODAY - timedelta(days=int(10 + i % 140))).isoformat() for i in range(len(patients))]
    patients["clinical_status"] = "Active Care"
    patients["record_origin"] = "realistic_demo_derived_from_uploaded_reference_distributions"

    # Assign workers by supplied mapping and a jurisdiction-matched official.
    assn = assignments[assignments.patient_id.isin(patients.patient_id)][["patient_id","worker_id","facility_id"]].copy()
    assn.loc[assn.patient_id == default_id, "worker_id"] = "FW015"
    worker_lookup = workers.set_index("worker_id")
    off_by_region = {(r.state.lower(), r.district.lower()): r.official_id for r in officials.itertuples()}
    official_ids = []
    for row in assn.itertuples():
        p = patients.loc[patients.patient_id == row.patient_id].iloc[0]
        official_ids.append(off_by_region.get((str(p.state).lower(), str(p.district).lower()), "HO011"))
    assn["official_id"] = official_ids
    assn.loc[assn.patient_id == default_id, "official_id"] = "HO011"
    assn["assignment_status"] = "Assigned"
    assn["assigned_at"] = TODAY.isoformat()
    assn.to_csv(SEED / "assignments.csv", index=False)

    # Facility assignment using suitability + geographic distance.
    facility_assignments = []
    for p in patients.itertuples():
        sub = hospitals[(hospitals.state.str.lower() == str(p.state).lower()) & (hospitals.district.str.lower() == str(p.district).lower())].copy()
        if sub.empty:
            sub = hospitals[hospitals.state.str.lower() == str(p.state).lower()].copy()
        if sub.empty:
            continue
        sub["distance_km"] = [haversine(float(p.latitude), float(p.longitude), float(x.latitude), float(x.longitude)) for x in sub.itertuples()]
        sub["suitability"] = (
            5*sub.obstetric_services_flag.fillna(0) + 4*sub.emergency_service_flag.fillna(0) + 4*sub.operation_theatre_flag.fillna(0)
            + 4*sub.blood_bank_flag.fillna(0) + 2*sub.icu_or_hdu_flag.fillna(0) + 2*sub.ambulance_flag.fillna(0)
            + sub[["primary_contact","emergency_contact","ambulance_contact"]].notna().any(axis=1).astype(int)*2
            - np.minimum(sub.distance_km, 100)/20
        )
        best = sub.sort_values(["suitability","distance_km"], ascending=[False,True]).iloc[0]
        facility_assignments.append({
            "patient_id":p.patient_id,"facility_id":best.facility_id,"distance_km":round(float(best.distance_km),1),
            "estimated_travel_minutes":max(8,int(float(best.distance_km)*2.2)),"assignment_reason":"Maternal-care suitability and distance score",
            "assigned_at":TODAY.isoformat(),"status":"Assigned"
        })
    pd.DataFrame(facility_assignments).to_csv(SEED / "facility_assignments.csv", index=False)

    # Latest readings: use uploaded realistic demo series, with Sita adjusted to the approved moderate-risk UI example.
    readings = readings[readings.patient_id.isin(patients.patient_id)].copy()
    readings["source"] = "Simulated smartwatch reading for academic demonstration"
    readings["activity_level"] = np.where(readings.heart_rate_bpm > 100, "Elevated", "Light")
    readings["is_simulated"] = 1
    sita_latest_idx = readings[readings.patient_id == default_id].sort_values("recorded_at").tail(1).index
    readings.loc[sita_latest_idx, ["heart_rate_bpm","spo2_percent","body_temperature_f","systolic_bp_mmhg","diastolic_bp_mmhg","respiratory_rate_per_minute"]] = [78,98,97.9,112,72,16]
    readings.to_csv(SEED / "vital_readings.csv", index=False)

    # ANC visits and lab reports generated from reference-derived profiles.
    anc_records, lab_records, assessments, nutrition_records = [], [], [], []
    risk_artifact = joblib.load(MODELS / "overall_risk_uci" / "champion_pipeline.joblib")
    pre_artifact = joblib.load(MODELS / "preeclampsia_severe_features_platelet" / "champion_pipeline.joblib")
    anemia_artifact = joblib.load(MODELS / "anemia_cbc_exploratory" / "champion_pipeline.joblib")

    for i, p in patients.iterrows():
        pid = p.patient_id
        n = nutrition.iloc[i]
        pl = platelets.iloc[i % len(platelets)].copy()
        cb = cbc.iloc[i % len(cbc)].copy()
        ar = anc_raw.iloc[i % len(anc_raw)].to_dict()
        latest = readings[readings.patient_id == pid].sort_values("recorded_at").iloc[-1]
        # Keep current values internally coherent.
        hb = float(n.haemoglobin_g_dl)
        glucose = round(float(70 + (i * 7) % 65 + (15 if i % 17 == 0 else 0)), 1)
        urine_protein = ["Negative", "Trace", "+1", "Negative", "Negative", "+2"][i % 6]
        symptoms = []
        if latest.systolic_bp_mmhg >= 140: symptoms.append("headache")
        if hb < 9: symptoms.append("fatigue")
        if i % 41 == 0: symptoms.extend(["blurred_vision", "severe_headache"])
        if i % 67 == 0: symptoms.append("vaginal_bleeding")
        # 2-4 historical ANC visits per patient.
        visit_count = max(1, min(4, int(float(p.gestational_week)//8)))
        for j in range(visit_count):
            visit_date = TODAY - timedelta(days=(visit_count-j)*35 + i%8)
            anc_records.append({
                "visit_id":f"ANC{pid[3:]}_{j+1}","patient_id":pid,"visit_date":visit_date.isoformat(),"provider_name":worker_lookup.loc[assn[assn.patient_id==pid].worker_id.iloc[0]].worker_name,
                "facility_id":assn[assn.patient_id==pid].facility_id.iloc[0],"gestational_week":max(4,round(float(p.gestational_week)-(visit_count-j)*5,1)),
                "systolic_bp":int(latest.systolic_bp_mmhg + (j-visit_count+1)*2),"diastolic_bp":int(latest.diastolic_bp_mmhg + (j-visit_count+1)),
                "weight_kg":round(float(p.weight_kg)-(visit_count-j)*0.7,1),"fetal_heart_rate":int(138+(i+j)%14),"oedema":"Present" if i%29==0 else "Absent",
                "symptoms_json":json.dumps(symptoms,ensure_ascii=False),"doctor_observation":"Clinical follow-up recommended" if symptoms else "Routine ANC follow-up",
                "prescription":"Continue prescribed IFA/calcium as advised","next_visit_date":(visit_date+timedelta(days=35)).isoformat(),"visit_status":"Completed","verified":1
            })
        lab_date = (TODAY - timedelta(days=i%25+3)).isoformat()
        lab_records.append({
            "lab_id":f"LAB{pid[3:]}","patient_id":pid,"report_date":lab_date,"haemoglobin":hb,"blood_glucose":glucose,"urine_protein":urine_protein,"urine_glucose":"Negative" if glucose<140 else "Trace",
            "serum_ferritin":float(n.serum_ferritin_ng_ml),"calcium_mg_dl":round(8.1+(i%12)*0.1,1),"platelet_count":float(pl.platelet_count_10e9_l),
            "ast":float(pl.ast_sgot_u_l),"alt":float(pl.alt_sgpt_u_l),"bun":float(pl.bun_mg_dl),"creatinine":float(pl.serum_creatinine_mg_dl),
            "rbc_count":float(cb.rbc_count_10e12_l),"haematocrit":float(cb.haematocrit_percent),"mcv":float(cb.mcv_fl),"mch":float(cb.mch_pg),"mchc":float(cb.mchc_g_dl),
            "report_source":"Uploaded reference-derived demonstration profile","verified":1
        })
        # Overall risk model from current values.
        risk_input = pd.DataFrame([{"age_years":p.age_years,"systolic_bp_mmhg":latest.systolic_bp_mmhg,"diastolic_bp_mmhg":latest.diastolic_bp_mmhg,"blood_sugar_source_units":round(glucose/10,1),"body_temperature_f":latest.body_temperature_f,"heart_rate_bpm":latest.heart_rate_bpm}])
        rx = risk_features(risk_input).reindex(columns=risk_artifact["feature_columns"])
        enc = int(risk_artifact["pipeline"].predict(rx)[0])
        rlabel = str(risk_artifact["label_encoder"].inverse_transform([enc])[0])
        rprobs = risk_artifact["pipeline"].predict_proba(rx)[0]
        rclasses = [str(x) for x in risk_artifact["label_encoder"].classes_]
        probability_map = {rclasses[k]:float(rprobs[k]) for k in range(len(rclasses))}
        # Platelet severe-features model.
        pframe = pd.DataFrame([pl.to_dict()])
        px = platelet_features(pframe).reindex(columns=pre_artifact["feature_columns"])
        penc = int(pre_artifact["pipeline"].predict(px)[0])
        pprob = float(pre_artifact["pipeline"].predict_proba(px)[0][1])
        # Anemia exploratory model.
        cframe = pd.DataFrame([cb.to_dict()])
        cx = anemia_features(cframe).reindex(columns=anemia_artifact["feature_columns"])
        aenc = int(anemia_artifact["pipeline"].predict(cx)[0])
        aprob = float(anemia_artifact["pipeline"].predict_proba(cx)[0][1])
        # ANC tuned model.
        try:
            anc_prob, anc_pred = predict_anc(ar, "post")
        except Exception:
            anc_prob, anc_pred = (0.5, 0)
        emergency_triggers = []
        if "vaginal_bleeding" in symptoms: emergency_triggers.append("APH/PPH bleeding danger-sign rule")
        if latest.systolic_bp_mmhg >= 160 or latest.diastolic_bp_mmhg >= 110: emergency_triggers.append("Severe hypertension rule")
        if "blurred_vision" in symptoms and latest.systolic_bp_mmhg >= 140: emergency_triggers.append("Preeclampsia/eclampsia escalation rule")
        if hb < 7: emergency_triggers.append("Severe anaemia rule")
        final_level = "Critical" if emergency_triggers else ({"High Risk":"High","Mid Risk":"Moderate","Low Risk":"Low"}.get(rlabel,rlabel.replace(" Risk","")))
        if pid == default_id:
            final_level = "Moderate"
        assessments.append({
            "assessment_id":f"ASM{pid[3:]}","patient_id":pid,"assessment_time":f"{TODAY.isoformat()}T08:{i%60:02d}:00","overall_risk":final_level,
            "overall_risk_probability":round(max(probability_map.values()),4),"overall_risk_probabilities_json":json.dumps(probability_map),
            "preeclampsia_severe_features_risk":round(pprob,4),"preeclampsia_screen_label":"Elevated estimated risk" if penc==1 else "No current model warning",
            "anemia_cbc_risk":round(aprob,4),"anemia_screen_label":"Elevated estimated pattern" if aenc==1 else "No current model warning",
            "anc_skip_probability":round(anc_prob,4),"anc_skip_label":"Likely to need attendance support" if anc_pred else "Attendance likely with routine reminders",
            "emergency_rule_triggers_json":json.dumps(emergency_triggers),"model_version":"MATRI_UPDATED_REALISTIC_2026_07","input_completeness":100,
            "screening_note":"Risk estimates support prioritisation and are not confirmed diagnoses."
        })
        nr = nutrition_out.iloc[i]
        foods = str(nr.recommended_foods)
        if p.food_preference == "Vegetarian":
            foods = "; ".join([x for x in foods.split("; ") if x.lower() not in {"egg","eggs","fish","chicken","meat"}])
        nutrition_records.append({
            "recommendation_id":f"NREC{pid[3:]}","patient_id":pid,"created_at":TODAY.isoformat(),"anemia_level":nr.anemia_screening_level,
            "iron_priority":nr.iron_support_priority,"calcium_status":nr.calcium_supplementation_status,"protein_energy_risk":nr.protein_energy_risk,
            "nutrition_kit_priority":nr.nutrition_kit_priority,"nutrient_focus":nr.recommended_nutrient_focus,"recommended_foods":foods,
            "food_preference":p.food_preference,"allergies":p.allergies,"recommendation_reason":nr.recommendation_reason,
            "safety_note":"Food guidance complements clinical advice and does not replace prescribed supplements."
        })

    pd.DataFrame(anc_records).to_csv(SEED / "anc_visits.csv", index=False)
    pd.DataFrame(lab_records).to_csv(SEED / "lab_reports.csv", index=False)
    pd.DataFrame(assessments).to_csv(SEED / "model_assessments.csv", index=False)
    pd.DataFrame(nutrition_records).to_csv(SEED / "nutrition_recommendations.csv", index=False)

    # Schemes: one row per scheme per patient, sourced from uploaded rule outputs.
    scheme_rows = []
    scheme_names = ["PMMVY","JSY","JSSK","PMSMA","SUMAN"]
    for i, p in patients.iterrows():
        so = scheme_out.iloc[i]
        mapping = {"PMMVY":so.pmmvy_status,"JSY":so.jsy_status,"JSSK":so.jssk_status,"PMSMA":so.pmsma_status,"SUMAN":so.suman_status}
        for s in scheme_names:
            status = str(mapping[s])
            if "Not Eligible" in status:
                eligibility = "Not Eligible"
            elif "Required" in status or "Verification" in status or "If" in status:
                eligibility = "Potentially Eligible"
            else:
                eligibility = "Eligible"
            app_status = ["Eligibility Detected","Documents Required","Documents Uploaded","ASHA Verification Pending","ASHA Verified"][i%5] if eligibility != "Not Eligible" else "Not Applicable"
            scheme_rows.append({
                "application_id":f"{s}-{p.patient_id}","patient_id":p.patient_id,"scheme_name":s,"eligibility_status":eligibility,"eligibility_reason":status,
                "required_documents":"Aadhaar; MCP/RCH card; pregnancy registration; bank proof" if s=="PMMVY" else "MCP/RCH card; identity and residence proof",
                "missing_documents":"Bank proof" if i%4==0 and app_status not in {"ASHA Verified","Not Applicable"} else "None",
                "application_status":app_status,"assigned_verifier":assn[assn.patient_id==p.patient_id].worker_id.iloc[0],"official_reference_number":"" if app_status!="ASHA Verified" else f"DEMO-{s}-{10000+i}",
                "updated_at":TODAY.isoformat(),"official_link":"https://www.myscheme.gov.in/","record_origin":"rule_screening_from_uploaded_guidelines"
            })
    pd.DataFrame(scheme_rows).to_csv(SEED / "scheme_applications.csv", index=False)

    # Notifications, tasks, resources, and emergency cases.
    notif_rows, task_rows, emergency_rows = [], [], []
    assessment_df = pd.DataFrame(assessments)
    for i, p in patients.iterrows():
        w_id = assn[assn.patient_id==p.patient_id].worker_id.iloc[0]
        o_id = assn[assn.patient_id==p.patient_id].official_id.iloc[0]
        a = assessment_df[assessment_df.patient_id==p.patient_id].iloc[0]
        due_date = TODAY + timedelta(days=(i%21)-5)
        if due_date <= TODAY:
            notif_rows.append({"notification_id":f"NTF-ANC-{p.patient_id}","recipient_type":"beneficiary","recipient_id":p.patient_id,"patient_id":p.patient_id,"notification_type":"ANC Reminder","title":"ANC visit due","message":f"Your ANC visit is due on {due_date.isoformat()}.","created_at":datetime(2026,7,29,9,i%60).isoformat(),"is_read":0,"action_status":"Open"})
            task_rows.append({"task_id":f"TSK-ANC-{p.patient_id}","worker_id":w_id,"patient_id":p.patient_id,"task_type":"ANC Follow-up","due_date":due_date.isoformat(),"priority":"High" if a.overall_risk in {"High","Critical"} else "Routine","status":"Pending"})
        if a.overall_risk in {"High","Critical"}:
            notif_rows.append({"notification_id":f"NTF-RISK-{p.patient_id}","recipient_type":"field_worker","recipient_id":w_id,"patient_id":p.patient_id,"notification_type":"Health Alert","title":"High-priority maternal health alert","message":f"{p.patient_name} ({p.patient_id}) requires clinical review.","created_at":datetime(2026,7,29,10,i%60).isoformat(),"is_read":0,"action_status":"Open"})
        if a.overall_risk == "Critical":
            frow = next((x for x in facility_assignments if x["patient_id"]==p.patient_id), None)
            emergency_rows.append({"emergency_id":f"EMG-{p.patient_id}","patient_id":p.patient_id,"created_at":datetime(2026,7,29,10,i%60).isoformat(),"latitude":p.latitude,"longitude":p.longitude,"location_source":"Registered and demo-confirmed coordinates","location_confirmed":1,"facility_id":frow["facility_id"] if frow else "","status":"Awaiting ASHA Acknowledgement","resolution_status":"Unresolved","worker_id":w_id,"official_id":o_id,"treatment_summary":"","patient_confirmation":"Pending"})
    pd.DataFrame(notif_rows).to_csv(SEED / "notifications.csv", index=False)
    pd.DataFrame(task_rows).to_csv(SEED / "tasks.csv", index=False)
    pd.DataFrame(emergency_rows).to_csv(SEED / "emergency_cases.csv", index=False)

    resource = pd.read_csv(demo / "regional_resource_inventory.csv")
    resource["required_quantity"] = resource.apply(
        lambda r: float(r["reorder_level"] + 50) if r["stock_status"] == "Low Stock"
        else float(max(r["reorder_level"], round(r["available_quantity"] * 0.75))), axis=1
    )
    resource["unit"] = resource["resource_name"].map(
        lambda n: "tablets" if "tablet" in str(n).lower() else ("strips" if "strip" in str(n).lower() else "kits")
    )
    resource["last_updated"] = "2026-07-29T09:00:00"
    resource.to_csv(SEED / "resource_inventory.csv", index=False)

    workers["asha_id"] = workers.worker_id
    workers["block"] = workers.district
    workers["village"] = [f"Service Area {i+1}" for i in range(len(workers))]
    workers["supervisor_id"] = [f"SUP-{i+1:03d}" for i in range(len(workers))]
    workers["work_status"] = "Active"
    workers["max_workload"] = 40
    workers["preferred_language"] = np.where(np.arange(len(workers))%2==0,"hi","en")
    workers["record_origin"] = "realistic_demo_derived"
    officials["employee_id"] = officials.official_id
    officials["official_email"] = [f"{x.lower().replace('dr. ','').replace(' ','_')}@matri.demo" for x in officials.official_name]
    officials["jurisdiction_level"] = np.where(officials.designation.str.contains("District"),"District","Block")
    officials["preferred_language"] = "en"
    workers.to_csv(SEED / "field_workers.csv", index=False)
    officials.to_csv(SEED / "health_officials.csv", index=False)
    patients.to_csv(SEED / "beneficiaries.csv", index=False)

    # Accounts. Passwords are hashed during DB initialization, not stored in the database as plaintext.
    accounts = [
        {"username":"sita","password":"Sita@123","role":"beneficiary","entity_id":default_id,"full_name":"Sita Devi"},
        {"username":"asha.sunita","password":"Asha@123","role":"field_worker","entity_id":"FW015","full_name":"Sunita Sharma"},
        {"username":"dr.rajesh","password":"Doctor@123","role":"health_official","entity_id":"HO011","full_name":"Dr. Rajesh Kumar"},
    ]
    for row in workers.itertuples():
        uname = f"asha.{str(row.worker_id).lower()}"
        if row.worker_id != "FW015": accounts.append({"username":uname,"password":"Asha@123","role":"field_worker","entity_id":row.worker_id,"full_name":row.worker_name})
    for row in officials.itertuples():
        uname = f"official.{str(row.official_id).lower()}"
        if row.official_id != "HO011": accounts.append({"username":uname,"password":"Doctor@123","role":"health_official","entity_id":row.official_id,"full_name":row.official_name})
    for pid in ["BEN00015","BEN00026","BEN00030","BEN00041"]:
        row=patients[patients.patient_id==pid].iloc[0]
        accounts.append({"username":pid.lower(),"password":"Patient@123","role":"beneficiary","entity_id":pid,"full_name":row.patient_name})
    pd.DataFrame(accounts).to_csv(SEED / "accounts.csv", index=False)

    # Curated reference subsets for provenance and repeatable demonstrations.
    anc_raw.head(500).to_csv(REF / "anc_reference_subset.csv", index=False)
    cbc.to_csv(REF / "anemia_cbc_reference.csv", index=False)
    platelets.to_csv(REF / "preeclampsia_platelet_reference.csv", index=False)
    cardiac.to_csv(REF / "hypertensive_cardiac_reference.csv", index=False)
    nutrition.head(500).to_csv(REF / "nutrition_reference_subset.csv", index=False)
    socio.head(500).to_csv(REF / "scheme_reference_subset.csv", index=False)
    hospitals.to_csv(REF / "facility_reference_subset.csv", index=False)

    manifest = {
        "generated_at":"2026-07-29T22:37:00+05:30",
        "beneficiaries":len(patients),"field_workers":len(workers),"health_officials":len(officials),"facilities":len(hospitals),
        "vital_readings":len(readings),"anc_visits":len(anc_records),"lab_reports":len(lab_records),"assessments":len(assessments),
        "data_statement":"Operational names and linked records are realistic fictional demonstration records. Clinical distributions, model artifacts, hospital directory entries, and rule outputs are derived from the uploaded real/reference data package."
    }
    (SEED / "manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    generate()
