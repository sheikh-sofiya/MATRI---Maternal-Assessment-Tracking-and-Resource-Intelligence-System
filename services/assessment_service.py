from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any

import numpy as np

from services import database_service as db
from services.hospital_service import nearest_suitable_hospital
from services.model_service import predict_anemia_pattern, predict_overall_risk, predict_preeclampsia
from services.rule_service import emergency_override, nutrition_and_resources


def patient_snapshot(patient_id: str) -> dict[str, Any]:
    patient = db.query_one("SELECT * FROM beneficiaries WHERE patient_id=?", (patient_id,))
    if not patient:
        raise ValueError("Patient not found")
    reading = db.query_one(
        "SELECT * FROM vital_readings WHERE patient_id=? ORDER BY recorded_at DESC LIMIT 1", (patient_id,)
    )
    anc = db.query_one("SELECT * FROM anc_visits WHERE patient_id=? ORDER BY visit_date DESC LIMIT 1", (patient_id,))
    lab = db.query_one("SELECT * FROM lab_reports WHERE patient_id=? ORDER BY report_date DESC LIMIT 1", (patient_id,))
    assessment = db.query_one(
        "SELECT * FROM model_assessments WHERE patient_id=? ORDER BY assessment_time DESC LIMIT 1", (patient_id,)
    )
    nutrition = db.query_one(
        "SELECT * FROM nutrition_recommendations WHERE patient_id=? ORDER BY created_at DESC LIMIT 1", (patient_id,)
    )
    assignment = db.query_one(
        """SELECT a.*,fw.worker_name,fw.contact_number AS worker_phone,
                  ho.official_name,ho.contact_number AS official_phone
           FROM assignments a
           LEFT JOIN field_workers fw ON fw.worker_id=a.worker_id
           LEFT JOIN health_officials ho ON ho.official_id=a.official_id
           WHERE a.patient_id=?""",
        (patient_id,),
    )
    hospital = db.query_one(
        """SELECT h.*,fa.distance_km,fa.estimated_travel_minutes
           FROM facility_assignments fa JOIN hospitals h ON h.facility_id=fa.facility_id
           WHERE fa.patient_id=?""",
        (patient_id,),
    )
    active_emergency = db.query_one(
        "SELECT * FROM emergency_cases WHERE patient_id=? AND resolution_status!='Closed' ORDER BY created_at DESC LIMIT 1",
        (patient_id,),
    )
    return {
        "patient": patient,
        "reading": reading,
        "anc": anc,
        "lab": lab,
        "assessment": assessment,
        "nutrition": nutrition,
        "assignment": assignment,
        "hospital": hospital,
        "emergency": active_emergency,
    }


def confirm_patient_location(patient_id: str, location: dict[str, Any]) -> dict[str, Any]:
    """Persist a beneficiary-confirmed coordinate without inventing a fallback."""
    try:
        latitude = float(location.get("latitude"))
        longitude = float(location.get("longitude"))
    except (TypeError, ValueError) as exc:
        raise ValueError("A valid latitude and longitude are required") from exc
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ValueError("Location coordinates are outside valid ranges")
    source = str(location.get("source") or "Beneficiary-confirmed location")
    try:
        accuracy = float(location.get("accuracy")) if location.get("accuracy") not in (None, "") else None
    except (TypeError, ValueError):
        accuracy = None
    captured_at = str(location.get("captured_at") or datetime.now().isoformat(timespec="seconds"))
    confirmed = 1 if location.get("confirmed", False) else 0
    db.execute(
        """UPDATE beneficiaries
           SET latitude=?,longitude=?,location_source=?,location_accuracy_m=?,location_verified=?,location_updated_at=?
           WHERE patient_id=?""",
        (latitude, longitude, source, accuracy, confirmed, captured_at, patient_id),
    )
    payload = {
        "latitude": latitude,
        "longitude": longitude,
        "source": source,
        "accuracy": accuracy,
        "captured_at": captured_at,
        "confirmed": bool(confirmed),
    }
    db.audit(patient_id, "CONFIRM_LOCATION", "beneficiary", patient_id, payload)
    return payload


def simulate_watch_reading(patient_id: str, symptoms: dict[str, bool] | None = None) -> dict[str, Any]:
    snapshot = patient_snapshot(patient_id)
    last = snapshot["reading"] or {}
    # Deterministic but changing patient-specific academic simulation.
    stamp = datetime.now().strftime("%Y%m%d%H%M")
    seed = int(hashlib.sha256(f"{patient_id}-{stamp}".encode()).hexdigest()[:8], 16)
    rng = np.random.default_rng(seed)

    def clipped(base: float, sd: float, low: float, high: float, decimals: int = 0) -> float:
        value = float(base) + float(rng.normal(0, sd))
        return round(min(high, max(low, value)), decimals)

    reading = {
        "reading_id": f"VIT-{patient_id}-{datetime.now().strftime('%Y%m%d%H%M%S%f')}",
        "patient_id": patient_id,
        "recorded_at": datetime.now().isoformat(timespec="microseconds"),
        "heart_rate_bpm": clipped(last.get("heart_rate_bpm") or 82, 4, 55, 145),
        "spo2_percent": clipped(last.get("spo2_percent") or 98, 1, 88, 100),
        "body_temperature_f": clipped(last.get("body_temperature_f") or 98.2, 0.25, 96.5, 103.5, 1),
        "systolic_bp_mmhg": clipped(last.get("systolic_bp_mmhg") or 118, 5, 85, 190),
        "diastolic_bp_mmhg": clipped(last.get("diastolic_bp_mmhg") or 76, 3, 50, 125),
        "respiratory_rate_per_minute": clipped(last.get("respiratory_rate_per_minute") or 16, 1.5, 10, 32),
        "reading_quality": "Acceptable",
        "source": "Simulated smartwatch reading for academic demonstration",
        "activity_level": "Light",
        "is_simulated": 1,
        "record_origin": "user_initiated_simulation",
    }
    symptoms = symptoms or {}
    if symptoms.get("severe_headache") or symptoms.get("blurred_vision"):
        reading["systolic_bp_mmhg"] = max(reading["systolic_bp_mmhg"], 150)
        reading["diastolic_bp_mmhg"] = max(reading["diastolic_bp_mmhg"], 96)
    if symptoms.get("breathlessness"):
        reading["spo2_percent"] = min(reading["spo2_percent"], 93)
        reading["respiratory_rate_per_minute"] = max(reading["respiratory_rate_per_minute"], 24)
    db.execute(
        """INSERT INTO vital_readings(
             reading_id,patient_id,recorded_at,heart_rate_bpm,spo2_percent,body_temperature_f,
             systolic_bp_mmhg,diastolic_bp_mmhg,respiratory_rate_per_minute,reading_quality,
             source,activity_level,is_simulated,record_origin)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        tuple(
            reading[key]
            for key in [
                "reading_id",
                "patient_id",
                "recorded_at",
                "heart_rate_bpm",
                "spo2_percent",
                "body_temperature_f",
                "systolic_bp_mmhg",
                "diastolic_bp_mmhg",
                "respiratory_rate_per_minute",
                "reading_quality",
                "source",
                "activity_level",
                "is_simulated",
                "record_origin",
            ]
        ),
    )
    return reading


def _registered_location(patient: dict[str, Any]) -> dict[str, Any] | None:
    if patient.get("latitude") is None or patient.get("longitude") is None:
        return None
    return {
        "latitude": patient.get("latitude"),
        "longitude": patient.get("longitude"),
        "source": patient.get("location_source") or "Registered location",
        "accuracy": patient.get("location_accuracy_m"),
        "captured_at": patient.get("location_updated_at"),
        "confirmed": bool(patient.get("location_verified")),
    }


def run_combined_assessment(
    patient_id: str,
    reading: dict[str, Any],
    symptoms: dict[str, bool] | None = None,
    location: dict[str, Any] | None = None,
) -> dict[str, Any]:
    confirmed_location = confirm_patient_location(patient_id, location) if location and location.get("confirmed") else None
    snapshot = patient_snapshot(patient_id)
    patient = snapshot["patient"]
    lab = snapshot["lab"]
    anc = snapshot["anc"]
    symptoms = symptoms or {}
    effective_location = confirmed_location or _registered_location(patient)
    input_sources = {
        "current_reading": reading,
        "latest_anc": anc,
        "latest_lab": lab,
        "patient_profile": patient,
        "symptoms": symptoms,
        "assessment_location": effective_location,
    }

    required_missing: list[str] = []
    required_values = [
        ("age", patient.get("age_years")),
        ("pregnancy_week", patient.get("gestational_week")),
        ("blood_pressure", reading.get("systolic_bp_mmhg")),
        ("blood_sugar", lab.get("blood_glucose") if lab else None),
        ("haemoglobin", lab.get("haemoglobin") if lab else None),
    ]
    for key, value in required_values:
        if value is None:
            required_missing.append(key)

    risk = predict_overall_risk(
        {
            "age": patient.get("age_years"),
            "gestational_week": patient.get("gestational_week"),
            "trimester": patient.get("trimester"),
            "bmi": patient.get("bmi"),
            "systolic_bp": reading.get("systolic_bp_mmhg"),
            "diastolic_bp": reading.get("diastolic_bp_mmhg"),
            "blood_glucose": lab.get("blood_glucose") if lab else None,
            "haemoglobin": lab.get("haemoglobin") if lab else None,
            "previous_pregnancy_oedema": None,
            "previous_severe_abdominal_pain": None,
            "previous_vaginal_bleeding": None,
            "previous_convulsions": None,
            "previous_hypertension": None,
            "multiple_birth_history": None,
            "previous_caesarean": None,
            "anc_visits_previous_pregnancy": None,
            "missed_anc_contacts_previous_pregnancy": None,
        }
    )
    preeclampsia = predict_preeclampsia(
        {
            "age_years": patient.get("age_years"),
            "parity_count": patient.get("parity"),
            "gestational_age_weeks": patient.get("gestational_week"),
            "ast_sgot_u_l": lab.get("ast") if lab else None,
            "alt_sgpt_u_l": lab.get("alt") if lab else None,
            "bun_mg_dl": lab.get("bun") if lab else None,
            "creatinine_mg_dl": lab.get("creatinine") if lab else None,
            "platelet_count": lab.get("platelet_count") if lab else None,
            "plateletcrit_percent": lab.get("plateletcrit_percent") if lab else None,
            "mean_platelet_volume_fl": lab.get("mean_platelet_volume_fl") if lab else None,
            "platelet_distribution_width": lab.get("platelet_distribution_width") if lab else None,
            "platelet_large_cell_ratio_percent": lab.get("platelet_large_cell_ratio_percent") if lab else None,
        }
    )
    anemia = predict_anemia_pattern(
        {
            "age_years": patient.get("age_years"),
            "rbc_count": lab.get("rbc_count") if lab else None,
            "pcv_hct_percent": lab.get("haematocrit") if lab else None,
            "mcv_fl": lab.get("mcv") if lab else None,
            "mch_pg": lab.get("mch") if lab else None,
            "mchc_g_dl": lab.get("mchc") if lab else None,
        }
    )
    emergency_payload = {
        **symptoms,
        "systolic_bp": reading.get("systolic_bp_mmhg"),
        "diastolic_bp": reading.get("diastolic_bp_mmhg"),
        "spo2": reading.get("spo2_percent"),
        "haemoglobin": lab.get("haemoglobin") if lab else None,
    }
    triggers = emergency_override(emergency_payload)
    final = "Assessment Pending" if required_missing else risk.get("label", "Insufficient Data")
    if triggers:
        final = "Critical"
    elif final == "High" and preeclampsia.get("probability", 0) >= 0.7:
        final = "High"

    nutrition = nutrition_and_resources(
        {
            "haemoglobin": lab.get("haemoglobin") if lab else None,
            "bmi": patient.get("bmi"),
            "serum_ferritin": lab.get("serum_ferritin") if lab else None,
            "gestational_week": patient.get("gestational_week"),
            "blood_glucose": lab.get("blood_glucose") if lab else None,
            "food_preference": patient.get("food_preference"),
            "allergies": patient.get("allergies"),
        }
    )
    now = datetime.now().isoformat(timespec="microseconds")
    assessment_id = f"ASM-{patient_id}-{datetime.now().strftime('%Y%m%d%H%M%S%f')}"
    completeness = round(100 * (1 - len(required_missing) / 5), 1)
    db.execute(
        """INSERT INTO model_assessments(
             assessment_id,patient_id,assessment_time,overall_risk,overall_risk_probability,
             overall_risk_probabilities_json,preeclampsia_severe_features_risk,preeclampsia_screen_label,
             anemia_cbc_risk,anemia_screen_label,anc_skip_probability,anc_skip_label,anc_skip_reasons_json,
             emergency_rule_triggers_json,model_version,input_completeness,screening_note,input_snapshot_json)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            assessment_id,
            patient_id,
            now,
            final,
            risk.get("probability"),
            json.dumps(risk.get("probabilities", {})),
            preeclampsia.get("probability"),
            preeclampsia.get("label"),
            anemia.get("probability"),
            anemia.get("label"),
            snapshot["assessment"].get("anc_skip_probability") if snapshot["assessment"] else None,
            snapshot["assessment"].get("anc_skip_label")
            if snapshot["assessment"]
            else "Preliminary attendance-support estimate",
            snapshot["assessment"].get("anc_skip_reasons_json") if snapshot["assessment"] else json.dumps(["No prior attendance pattern available"]),
            json.dumps(triggers, ensure_ascii=False),
            "FINAL_REAL_DATA_PIPELINES_2026_07",
            completeness,
            "Risk estimates support prioritisation and are not confirmed diagnoses.",
            json.dumps(input_sources, ensure_ascii=False, default=str),
        ),
    )
    recommendation_id = f"NREC-{patient_id}-{datetime.now().strftime('%Y%m%d%H%M%S%f')}"
    db.execute(
        """INSERT INTO nutrition_recommendations(
             recommendation_id,patient_id,created_at,anemia_level,iron_priority,calcium_status,
             protein_energy_risk,nutrition_kit_priority,nutrient_focus,recommended_foods,
             food_preference,allergies,recommendation_reason,safety_note)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            recommendation_id,
            patient_id,
            now,
            nutrition.get("anemia_level", "Not evaluated"),
            nutrition.get("resource_priority", "Not evaluated"),
            "Continue as clinically advised"
            if patient.get("gestational_week") and patient["gestational_week"] >= 14
            else "Not yet due by general rule",
            "High" if "protein" in nutrition.get("focus", []) else "Low",
            nutrition.get("resource_priority", "Routine"),
            "|".join(nutrition.get("focus", [])),
            "; ".join(nutrition.get("foods", [])),
            patient.get("food_preference"),
            patient.get("allergies"),
            nutrition.get("reason", nutrition.get("message", "")),
            nutrition.get("safety_note", ""),
        ),
    )
    db.execute(
        "UPDATE beneficiaries SET clinical_status=? WHERE patient_id=?",
        ("Active Care" if final != "Critical" else "Referred", patient_id),
    )
    result = {
        "assessment_id": assessment_id,
        "overall_risk": final,
        "required_missing": required_missing,
        "risk": risk,
        "preeclampsia": preeclampsia,
        "anemia": anemia,
        "nutrition": nutrition,
        "emergency_triggers": triggers,
        "input_completeness": completeness,
        "location": effective_location,
    }
    if final in {"Critical", "High"}:
        result["emergency_case"] = create_emergency_case(patient_id, triggers, reading, effective_location, case_level=final)
    db.audit(patient_id, "CREATE_ASSESSMENT", "model_assessment", assessment_id, {"risk": final, "triggers": triggers})
    return result


def create_emergency_case(
    patient_id: str,
    triggers: list[str],
    reading: dict[str, Any],
    location: dict[str, Any] | None = None,
    case_level: str = "Critical",
) -> dict[str, Any]:
    existing = db.query_one(
        "SELECT * FROM emergency_cases WHERE patient_id=? AND resolution_status!='Closed' ORDER BY created_at DESC LIMIT 1",
        (patient_id,),
    )
    if existing:
        return existing
    snapshot = patient_snapshot(patient_id)
    patient = snapshot["patient"]
    assignment = snapshot["assignment"] or {}
    location = location or _registered_location(patient)
    latitude = location.get("latitude") if location else None
    longitude = location.get("longitude") if location else None
    hospital = nearest_suitable_hospital(patient_id, ";".join(triggers), latitude, longitude) or snapshot["hospital"]
    emergency_id = f"EMG-{patient_id}-{datetime.now().strftime('%Y%m%d%H%M%S%f')}"
    now = datetime.now().isoformat(timespec="microseconds")
    db.execute(
        """INSERT INTO emergency_cases(
             emergency_id,patient_id,created_at,case_level,latitude,longitude,location_source,location_accuracy_m,
             location_captured_at,location_confirmed,facility_id,status,resolution_status,worker_id,
             official_id,treatment_summary,patient_confirmation)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            emergency_id,
            patient_id,
            now,
            case_level,
            latitude,
            longitude,
            location.get("source") if location else "Location unavailable",
            location.get("accuracy") if location else None,
            location.get("captured_at") if location else None,
            1 if location and location.get("confirmed") else 0,
            hospital.get("facility_id") if hospital else None,
            "Awaiting ASHA Acknowledgement",
            "Unresolved",
            assignment.get("worker_id"),
            assignment.get("official_id"),
            "",
            "Pending",
        ),
    )
    for recipient_type, recipient_id in [
        ("field_worker", assignment.get("worker_id")),
        ("health_official", assignment.get("official_id")),
        ("beneficiary", patient_id),
    ]:
        if recipient_id:
            db.execute(
                """INSERT INTO notifications(
                     notification_id,recipient_type,recipient_id,patient_id,notification_type,title,
                     message,created_at,is_read,action_status)
                   VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (
                    f"NTF-{emergency_id}-{recipient_type}",
                    recipient_type,
                    recipient_id,
                    patient_id,
                    f"{case_level} Alert",
                    f"{case_level} maternal-health alert",
                    f"{case_level} assessment for {patient['patient_name']} ({patient_id}). Open location, report and care actions immediately.",
                    now,
                    0,
                    "Open",
                ),
            )
    db.execute(
        """INSERT INTO emergency_status_history(
             emergency_id,old_status,new_status,changed_by,changed_at,note)
           VALUES(?,?,?,?,?,?)""",
        (emergency_id, "", "Awaiting ASHA Acknowledgement", "system", now, "; ".join(triggers)),
    )
    return db.query_one("SELECT * FROM emergency_cases WHERE emergency_id=?", (emergency_id,))


def update_emergency_status(
    emergency_id: str,
    new_status: str,
    actor_id: str,
    note: str = "",
    treatment: dict | None = None,
) -> None:
    case = db.query_one("SELECT * FROM emergency_cases WHERE emergency_id=?", (emergency_id,))
    if not case:
        raise ValueError("Emergency case not found")
    treatment = treatment or {}
    patient_confirmation = case.get("patient_confirmation")
    resolution = case.get("resolution_status")
    if new_status == "Treatment Completed — Patient Confirmation Pending":
        if not treatment.get("treatment_facility") or not treatment.get("treatment_summary"):
            raise ValueError("Treatment facility and summary are required")
        patient_confirmation = "Pending"
        resolution = "Unresolved"
    if new_status == "Closed" and actor_id != case.get("patient_id") and not treatment.get("override_reason"):
        raise ValueError("A non-beneficiary closure requires an override reason")
    if new_status == "Closed":
        resolution = "Closed"
    db.execute(
        """UPDATE emergency_cases
           SET status=?,resolution_status=?,treatment_summary=?,treatment_facility=?,treatment_time=?,
               patient_confirmation=?,closed_at=?,override_reason=?
           WHERE emergency_id=?""",
        (
            new_status,
            resolution,
            treatment.get("treatment_summary", case.get("treatment_summary")),
            treatment.get("treatment_facility", case.get("treatment_facility")),
            treatment.get("treatment_time", case.get("treatment_time")),
            patient_confirmation,
            datetime.now().isoformat(timespec="seconds") if new_status == "Closed" else case.get("closed_at"),
            treatment.get("override_reason", case.get("override_reason")),
            emergency_id,
        ),
    )
    db.execute(
        """INSERT INTO emergency_status_history(
             emergency_id,old_status,new_status,changed_by,changed_at,note)
           VALUES(?,?,?,?,?,?)""",
        (emergency_id, case["status"], new_status, actor_id, datetime.now().isoformat(timespec="seconds"), note),
    )


def patient_confirm_treatment(emergency_id: str, patient_id: str, response: str) -> None:
    case = db.query_one(
        "SELECT * FROM emergency_cases WHERE emergency_id=? AND patient_id=?", (emergency_id, patient_id)
    )
    if not case:
        raise ValueError("Emergency case not found")
    now = datetime.now().isoformat(timespec="seconds")
    if response == "Yes":
        new_status, resolution, confirmation, closed = "Closed", "Closed", "Confirmed by Patient", now
    elif response == "No":
        new_status, resolution, confirmation, closed = "Reopened", "Unresolved", "Denied by Patient", None
    else:
        new_status, resolution, confirmation, closed = (
            "Patient Needs More Help",
            "Unresolved",
            "More Help Requested",
            None,
        )
    db.execute(
        "UPDATE emergency_cases SET status=?,resolution_status=?,patient_confirmation=?,closed_at=? WHERE emergency_id=?",
        (new_status, resolution, confirmation, closed, emergency_id),
    )
    db.execute(
        """INSERT INTO emergency_status_history(
             emergency_id,old_status,new_status,changed_by,changed_at,note)
           VALUES(?,?,?,?,?,?)""",
        (emergency_id, case["status"], new_status, patient_id, now, confirmation),
    )
    if response in {"No", "Help"} and case.get("official_id"):
        db.execute(
            """INSERT INTO notifications(
                 notification_id,recipient_type,recipient_id,patient_id,notification_type,title,message,
                 created_at,is_read,action_status)
               VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (
                f"NTF-DISPUTE-{emergency_id}-{datetime.now().strftime('%Y%m%d%H%M%S%f')}",
                "health_official",
                case["official_id"],
                patient_id,
                "Emergency Resolution Review",
                "Beneficiary confirmation requires review",
                f"Emergency case {emergency_id}: {confirmation}.",
                now,
                0,
                "Open",
            ),
        )
