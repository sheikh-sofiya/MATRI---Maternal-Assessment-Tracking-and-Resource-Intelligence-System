from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "data" / "seed"
MODEL_DATA = ROOT / "model_data"
TODAY = date(2026, 7, 30)
RNG = np.random.default_rng(20260730)


def read(name: str) -> pd.DataFrame:
    return pd.read_csv(SEED / name, low_memory=False)


def save(df: pd.DataFrame, name: str) -> None:
    df.to_csv(SEED / name, index=False)


def risk_step(label: str, delta: int) -> str:
    order = ["Low", "Moderate", "High", "Critical"]
    try:
        idx = order.index(label)
    except ValueError:
        idx = 1
    return order[max(0, min(3, idx + delta))]


def main() -> None:
    beneficiaries = read("beneficiaries.csv")
    # Remove names explicitly rejected and avoid role-like beneficiary names.
    replacements = {
        "Anjali": "Jyoti", "Asha Singh": "Kiran Singh", "Asha Devi": "Meena Devi",
    }
    for old, new in replacements.items():
        beneficiaries["patient_name"] = beneficiaries["patient_name"].str.replace(old, new, case=False, regex=False)
    save(beneficiaries, "beneficiaries.csv")

    readings = read("vital_readings.csv")
    expanded_readings = []
    for i, patient in beneficiaries.iterrows():
        pid = patient.patient_id
        base = readings[readings.patient_id == pid].sort_values("recorded_at").tail(1)
        if base.empty:
            continue
        b = base.iloc[0].copy()
        # Six chronological readings, with genuine variation rather than flat repeated values.
        for j in range(6):
            row = b.copy()
            when = datetime.combine(TODAY - timedelta(days=(5-j)*14), datetime.min.time()).replace(hour=8, minute=(i+j)%60)
            trend = j - 2.5
            severity = 2.0 if (float(b.systolic_bp_mmhg) >= 140) else 1.0
            row["reading_id"] = f"VIT-{pid}-{j+1:02d}"
            row["recorded_at"] = when.isoformat(timespec="seconds")
            row["systolic_bp_mmhg"] = round(float(b.systolic_bp_mmhg) + trend * severity + ((i % 3)-1), 1)
            row["diastolic_bp_mmhg"] = round(float(b.diastolic_bp_mmhg) + trend * severity * .45, 1)
            row["heart_rate_bpm"] = round(float(b.heart_rate_bpm) + trend * .9 + ((i % 2)-.5), 1)
            row["spo2_percent"] = round(max(88, min(100, float(b.spo2_percent) - trend * .18)), 1)
            row["body_temperature_f"] = round(float(b.body_temperature_f) + np.sin(j+i)*.12, 1)
            row["source"] = "Historical wearable-style demonstration reading" if j < 5 else b.get("source", "Simulated smartwatch reading for academic demonstration")
            expanded_readings.append(row)
    save(pd.DataFrame(expanded_readings), "vital_readings.csv")

    labs = read("lab_reports.csv")
    platelet = pd.read_csv(MODEL_DATA / "02_preeclampsia" / "platelet_preeclampsia_severity_study_174.csv")
    expanded_labs = []
    for i, patient in beneficiaries.iterrows():
        pid = patient.patient_id
        base = labs[labs.patient_id == pid].sort_values("report_date").tail(1)
        if base.empty:
            continue
        b = base.iloc[0].copy()
        pr = platelet.iloc[i % len(platelet)]
        for j in range(4):
            row = b.copy()
            when = TODAY - timedelta(days=(3-j)*28)
            row["lab_id"] = f"LAB-{pid}-{j+1:02d}"
            row["report_date"] = when.isoformat()
            # Latest value equals the base; earlier values vary in a medically plausible narrow range.
            offset = (3-j)
            row["haemoglobin"] = round(max(5.5, float(b.haemoglobin) - offset * (.15 if i%2 else -.08)), 1)
            row["blood_glucose"] = round(max(55, float(b.blood_glucose) + (offset-1.5) * ((i%3)-1) * 2.2), 1)
            row["platelet_count"] = round(max(70, float(pr.platelet_count) + (j-1.5)*((i%5)-2)), 1)
            row["ast"] = round(float(pr.ast_sgot_u_l), 2)
            row["alt"] = round(float(pr.alt_sgpt_u_l), 2)
            row["bun"] = round(float(pr.bun_mg_dl), 2)
            row["creatinine"] = round(float(pr.creatinine_mg_dl), 2)
            row["plateletcrit_percent"] = float(pr.plateletcrit_percent)
            row["mean_platelet_volume_fl"] = float(pr.mean_platelet_volume_fl)
            row["platelet_distribution_width"] = float(pr.platelet_distribution_width)
            row["platelet_large_cell_ratio_percent"] = float(pr.platelet_large_cell_ratio_percent)
            row["report_source"] = "Reference-derived demonstration laboratory history"
            expanded_labs.append(row)
    save(pd.DataFrame(expanded_labs), "lab_reports.csv")

    assessments = read("model_assessments.csv")
    expanded_assessments = []
    reasons_catalogue = [
        ["Distance or transport difficulty", "Previous missed ANC contact"],
        ["Financial constraint", "Transport availability"],
        ["Low information access", "Reminder support needed"],
        ["Work or household responsibility"],
        ["Mobility or health-related difficulty"],
    ]
    for i, patient in beneficiaries.iterrows():
        pid = patient.patient_id
        base = assessments[assessments.patient_id == pid].sort_values("assessment_time").tail(1)
        if base.empty:
            continue
        b = base.iloc[0].copy()
        current = str(b.overall_risk)
        pattern = [-1, 0, 0, 1] if i % 4 == 0 else ([1, 0, 0, 0] if i % 4 == 1 else [0, -1, 0, 0])
        for j in range(4):
            row = b.copy()
            when = datetime.combine(TODAY - timedelta(days=(3-j)*28), datetime.min.time()).replace(hour=8, minute=10+(i+j)%45)
            label = risk_step(current, pattern[j]) if j < 3 else current
            row["assessment_id"] = f"ASM-{pid}-{j+1:02d}"
            row["assessment_time"] = when.isoformat(timespec="seconds")
            row["overall_risk"] = label
            row["overall_risk_probability"] = round({"Low":.78,"Moderate":.71,"High":.82,"Critical":.91}.get(label,.6) - (3-j)*.01, 4)
            row["overall_risk_probabilities_json"] = json.dumps({x: (.7 if x==label else .1) for x in ["Low","Moderate","High","Critical"]})
            row["anc_skip_probability"] = round(min(.94,max(.08,float(b.anc_skip_probability or .35)+(j-1.5)*.025)),4)
            row["anc_skip_reasons_json"] = json.dumps(reasons_catalogue[i % len(reasons_catalogue)])
            row["anc_skip_label"] = "Higher chance of missing the recommended ANC schedule" if row["anc_skip_probability"] >= .55 else "Routine reminder support likely sufficient"
            row["preeclampsia_screen_label"] = "Warning pattern detected — doctor review needed" if float(row.get("preeclampsia_severe_features_risk") or 0) >= .5 else "No severe-feature warning in available records"
            row["anemia_screen_label"] = "CBC pattern needs anaemia review" if float(row.get("anemia_cbc_risk") or 0) >= .5 else "No CBC warning pattern detected"
            row["model_version"] = "FINAL_REAL_DATA_PIPELINES_2026_07"
            row["screening_note"] = "Decision-support estimate only; final diagnosis and treatment remain with qualified clinicians."
            expanded_assessments.append(row)
    save(pd.DataFrame(expanded_assessments), "model_assessments.csv")

    # Correct scheme workflow semantics by sampling the full supplied rule dataset.
    scheme_source = pd.read_csv(MODEL_DATA / "10_scheme_eligibility_rules" / "scheme_eligibility_screening_28408.csv", low_memory=False)
    assignments = read("assignments.csv")
    applications = []
    for i, patient in beneficiaries.iterrows():
        source = scheme_source.iloc[i % len(scheme_source)]
        verifier = assignments.loc[assignments.patient_id == patient.patient_id, "worker_id"].iloc[0]
        definitions = {
            "PMMVY": (source.pmmvy_final_status, source.pmmvy_reason, source.pmmvy_missing_documents, source.pmmvy_next_action),
            "JSY": (source.jsy_status, source.jsy_reason, "State rule, identity, MCP/RCH and institutional-delivery verification", source.jsy_next_action),
            "JSSK": (source.jssk_status, source.jssk_condition, "MCP/RCH card and public-facility service record where applicable", source.jssk_next_action),
            "PMSMA": (source.pmsma_status, source.pmsma_reason, "Pregnancy registration / MCP card", source.pmsma_next_action),
            "SUMAN": (source.suman_status, source.suman_condition, "MCP/RCH card or facility registration record", source.suman_next_action),
        }
        for scheme, (raw, reason, required, next_action) in definitions.items():
            raw = str(raw)
            if scheme in {"JSSK", "SUMAN"}:
                eligibility = "Service Entitlement Identified"
                status = "Confirm Public-Facility Use"
                missing = "No upload required for preliminary service information"
            elif "NOT_ELIGIBLE" in raw or "NOT YET" in raw.upper() or "NOT_YET" in raw:
                eligibility = "Not Eligible" if "NOT_ELIGIBLE" in raw else "Not Currently Due"
                status = "Not Applicable"
                missing = "Not applicable until the base eligibility or pregnancy-stage condition is met"
            elif "ELIGIBLE" in raw or "REQUIRED" in raw or "VERIFY" in raw:
                eligibility = "Potentially Eligible"
                status = ["Eligibility Detected", "Documents Required", "Documents Uploaded", "ASHA Verification Pending", "ASHA Verified"][i % 5]
                missing = str(required) if status in {"Eligibility Detected", "Documents Required"} else "None"
            else:
                eligibility = "More Information Required"
                status = "Eligibility Detected"
                missing = str(required)
            applications.append({
                "application_id": f"{scheme}-{patient.patient_id}", "patient_id": patient.patient_id,
                "scheme_name": scheme, "eligibility_status": eligibility, "eligibility_reason": str(reason),
                "required_documents": str(required), "missing_documents": missing, "application_status": status,
                "assigned_verifier": verifier, "official_reference_number": "" if status != "ASHA Verified" else f"DEMO-{scheme}-{10000+i}",
                "updated_at": TODAY.isoformat(), "official_link": "https://www.myscheme.gov.in/",
                "record_origin": "Official-guideline-backed rule screening",
            })
    save(pd.DataFrame(applications), "scheme_applications.csv")

    # Diverse actionable work plan, including overdue/today/upcoming status.
    tasks = []
    task_types = ["ANC follow-up", "Home visit", "Transport support check", "Scheme-document review", "Nutrition-resource delivery", "Clinical report collection"]
    latest_assessment = pd.DataFrame(expanded_assessments).sort_values("assessment_time").groupby("patient_id").tail(1).set_index("patient_id")
    task_index = 0
    for i, patient in beneficiaries.iterrows():
        if i % 2:
            continue
        worker_id = assignments.loc[assignments.patient_id == patient.patient_id, "worker_id"].iloc[0]
        risk = latest_assessment.loc[patient.patient_id, "overall_risk"]
        due = TODAY + timedelta(days=(task_index % 9) - 3)
        tasks.append({
            "task_id": f"TASK-{patient.patient_id}", "worker_id": worker_id, "patient_id": patient.patient_id,
            "task_type": task_types[task_index % len(task_types)], "due_date": due.isoformat(),
            "priority": "Immediate" if risk == "Critical" else ("High" if risk == "High" else "Routine"), "status": "Pending",
        })
        task_index += 1
    save(pd.DataFrame(tasks), "tasks.csv")

    # Notifications that demonstrate all mandatory categories without invented completion claims.
    notifications = []
    for i, patient in beneficiaries.iterrows():
        worker_id = assignments.loc[assignments.patient_id == patient.patient_id, "worker_id"].iloc[0]
        official_id = assignments.loc[assignments.patient_id == patient.patient_id, "official_id"].iloc[0]
        risk = latest_assessment.loc[patient.patient_id, "overall_risk"]
        created = datetime.combine(TODAY, datetime.min.time()).replace(hour=9, minute=i%60).isoformat(timespec="seconds")
        if risk in {"High", "Critical"}:
            for role, recipient in [("field_worker", worker_id), ("health_official", official_id)]:
                notifications.append({"notification_id":f"NTF-RISK-{role}-{patient.patient_id}","recipient_type":role,"recipient_id":recipient,"patient_id":patient.patient_id,"notification_type":f"{risk} Alert","title":f"{risk} maternal-health alert","message":f"{patient.patient_name} ({patient.patient_id}) requires prompt review. Open report, contact and confirmed location.","created_at":created,"is_read":0,"action_status":"Open"})
        if i < 15:
            notifications.append({"notification_id":f"NTF-REG-{patient.patient_id}","recipient_type":"field_worker","recipient_id":worker_id,"patient_id":patient.patient_id,"notification_type":"New Registration","title":"New beneficiary assigned","message":f"{patient.patient_name} ({patient.patient_id}) requires first-visit planning and record verification.","created_at":created,"is_read":0,"action_status":"Open"})
        if i % 7 == 0:
            notifications.append({"notification_id":f"NTF-SCHEME-{patient.patient_id}","recipient_type":"field_worker","recipient_id":worker_id,"patient_id":patient.patient_id,"notification_type":"Scheme Verification","title":"Scheme eligibility record needs review","message":f"Review scheme conditions and document status for {patient.patient_name} ({patient.patient_id}).","created_at":created,"is_read":0,"action_status":"Open"})
        if i % 5 == 0:
            notifications.append({"notification_id":f"NTF-ANC-{patient.patient_id}","recipient_type":"beneficiary","recipient_id":patient.patient_id,"patient_id":patient.patient_id,"notification_type":"ANC Reminder","title":"ANC visit reminder","message":"Review the next ANC date shown on your dashboard and contact your ASHA worker if travel support is needed.","created_at":created,"is_read":0,"action_status":"Open"})
    save(pd.DataFrame(notifications), "notifications.csv")

    # Neutral wording inside data exports.
    nutrition = read("nutrition_recommendations.csv")
    nutrition["recommendation_reason"] = nutrition["recommendation_reason"].fillna("Based on latest recorded health and nutrition indicators")
    save(nutrition, "nutrition_recommendations.csv")

    print("Final seed data rebuilt:")
    for file in sorted(SEED.glob("*.csv")):
        try:
            print(file.name, len(pd.read_csv(file, low_memory=False)))
        except Exception:
            pass


if __name__ == "__main__":
    main()
