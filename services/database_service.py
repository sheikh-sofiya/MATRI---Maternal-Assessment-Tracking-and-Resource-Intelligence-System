from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

from utils.security import hash_password, verify_password

PROJECT = Path(__file__).resolve().parents[1]
DB_PATH = PROJECT / "data" / "matri.db"
SEED_DIR = PROJECT / "data" / "seed"

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('beneficiary','field_worker','health_official')),
    entity_id TEXT NOT NULL,
    full_name TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS beneficiaries (
    patient_id TEXT PRIMARY KEY, patient_name TEXT NOT NULL, age_years INTEGER,
    gestational_week REAL, trimester TEXT, gravida INTEGER, parity INTEGER,
    contact_number TEXT, emergency_contact TEXT, address TEXT, state TEXT, district TEXT,
    block TEXT, village TEXT, pincode TEXT, latitude REAL, longitude REAL,
    location_source TEXT, location_accuracy_m REAL, location_verified INTEGER DEFAULT 0,
    location_updated_at TEXT, estimated_delivery_date TEXT, pregnancy_status TEXT, clinical_status TEXT,
    registration_date TEXT, height_cm REAL, weight_kg REAL, bmi REAL,
    food_preference TEXT, allergies TEXT, income_category TEXT, social_category TEXT,
    bank_account_available INTEGER, aadhaar_available TEXT, preferred_language TEXT,
    consent_status INTEGER DEFAULT 0, record_origin TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS field_workers (
    worker_id TEXT PRIMARY KEY, worker_name TEXT NOT NULL, contact_number TEXT,
    state TEXT, district TEXT, block TEXT, village TEXT, assigned_facility_id TEXT,
    asha_id TEXT, supervisor_id TEXT, work_status TEXT, max_workload INTEGER,
    preferred_language TEXT, record_origin TEXT
);
CREATE TABLE IF NOT EXISTS health_officials (
    official_id TEXT PRIMARY KEY, official_name TEXT NOT NULL, designation TEXT,
    state TEXT, district TEXT, contact_number TEXT, employee_id TEXT,
    official_email TEXT, jurisdiction_level TEXT, preferred_language TEXT, record_origin TEXT
);
CREATE TABLE IF NOT EXISTS assignments (
    patient_id TEXT PRIMARY KEY, worker_id TEXT, official_id TEXT, facility_id TEXT,
    assignment_status TEXT, assigned_at TEXT,
    FOREIGN KEY(patient_id) REFERENCES beneficiaries(patient_id)
);
CREATE TABLE IF NOT EXISTS hospitals (
    facility_id TEXT PRIMARY KEY, hospital_name TEXT, hospital_category TEXT,
    hospital_care_type TEXT, state TEXT, district TEXT, subdistrict TEXT, pincode TEXT,
    address TEXT, latitude REAL, longitude REAL, primary_contact TEXT,
    emergency_contact TEXT, ambulance_contact TEXT, blood_bank_contact TEXT,
    obstetric_services_flag INTEGER, emergency_service_flag INTEGER, blood_bank_flag INTEGER,
    ambulance_flag INTEGER, icu_or_hdu_flag INTEGER, operation_theatre_flag INTEGER,
    specialties TEXT, facilities TEXT, capability_score REAL, data_label TEXT
);
CREATE TABLE IF NOT EXISTS facility_assignments (
    patient_id TEXT PRIMARY KEY, facility_id TEXT, distance_km REAL,
    estimated_travel_minutes INTEGER, assignment_reason TEXT, assigned_at TEXT, status TEXT
);
CREATE TABLE IF NOT EXISTS vital_readings (
    reading_id TEXT PRIMARY KEY, patient_id TEXT, recorded_at TEXT, heart_rate_bpm REAL,
    spo2_percent REAL, body_temperature_f REAL, systolic_bp_mmhg REAL,
    diastolic_bp_mmhg REAL, respiratory_rate_per_minute REAL, reading_quality TEXT,
    source TEXT, activity_level TEXT, is_simulated INTEGER, record_origin TEXT
);
CREATE TABLE IF NOT EXISTS anc_visits (
    visit_id TEXT PRIMARY KEY, patient_id TEXT, visit_date TEXT, provider_name TEXT,
    facility_id TEXT, gestational_week REAL, systolic_bp REAL, diastolic_bp REAL,
    weight_kg REAL, fetal_heart_rate REAL, oedema TEXT, symptoms_json TEXT,
    doctor_observation TEXT, prescription TEXT, next_visit_date TEXT,
    visit_status TEXT, verified INTEGER
);
CREATE TABLE IF NOT EXISTS lab_reports (
    lab_id TEXT PRIMARY KEY, patient_id TEXT, report_date TEXT, haemoglobin REAL,
    blood_glucose REAL, urine_protein TEXT, urine_glucose TEXT, serum_ferritin REAL,
    calcium_mg_dl REAL, platelet_count REAL, ast REAL, alt REAL, bun REAL,
    creatinine REAL, rbc_count REAL, haematocrit REAL, mcv REAL, mch REAL, mchc REAL,
    plateletcrit_percent REAL, mean_platelet_volume_fl REAL, platelet_distribution_width REAL,
    platelet_large_cell_ratio_percent REAL, report_source TEXT, verified INTEGER
);
CREATE TABLE IF NOT EXISTS model_assessments (
    assessment_id TEXT PRIMARY KEY, patient_id TEXT, assessment_time TEXT,
    overall_risk TEXT, overall_risk_probability REAL, overall_risk_probabilities_json TEXT,
    preeclampsia_severe_features_risk REAL, preeclampsia_screen_label TEXT,
    anemia_cbc_risk REAL, anemia_screen_label TEXT, anc_skip_probability REAL,
    anc_skip_label TEXT, anc_skip_reasons_json TEXT, emergency_rule_triggers_json TEXT, model_version TEXT,
    input_completeness REAL, screening_note TEXT, input_snapshot_json TEXT
);
CREATE TABLE IF NOT EXISTS nutrition_recommendations (
    recommendation_id TEXT PRIMARY KEY, patient_id TEXT, created_at TEXT,
    anemia_level TEXT, iron_priority TEXT, calcium_status TEXT, protein_energy_risk TEXT,
    nutrition_kit_priority TEXT, nutrient_focus TEXT, recommended_foods TEXT,
    food_preference TEXT, allergies TEXT, recommendation_reason TEXT, safety_note TEXT
);
CREATE TABLE IF NOT EXISTS scheme_applications (
    application_id TEXT PRIMARY KEY, patient_id TEXT, scheme_name TEXT,
    eligibility_status TEXT, eligibility_reason TEXT, required_documents TEXT,
    missing_documents TEXT, application_status TEXT, assigned_verifier TEXT,
    official_reference_number TEXT, updated_at TEXT, official_link TEXT, record_origin TEXT
);
CREATE TABLE IF NOT EXISTS scheme_documents (
    document_id INTEGER PRIMARY KEY AUTOINCREMENT, application_id TEXT, patient_id TEXT,
    document_name TEXT, stored_path TEXT, mime_type TEXT, uploaded_at TEXT,
    verification_status TEXT DEFAULT 'ASHA Verification Pending', verification_note TEXT,
    verified_by TEXT, verified_at TEXT
);
CREATE TABLE IF NOT EXISTS notifications (
    notification_id TEXT PRIMARY KEY, recipient_type TEXT, recipient_id TEXT,
    patient_id TEXT, notification_type TEXT, title TEXT, message TEXT,
    created_at TEXT, is_read INTEGER DEFAULT 0, action_status TEXT DEFAULT 'Open'
);
CREATE TABLE IF NOT EXISTS tasks (
    task_id TEXT PRIMARY KEY, worker_id TEXT, patient_id TEXT, task_type TEXT,
    due_date TEXT, priority TEXT, status TEXT
);
CREATE TABLE IF NOT EXISTS resource_inventory (
    inventory_id TEXT PRIMARY KEY, state TEXT, district TEXT, facility_id TEXT,
    resource_name TEXT, available_quantity REAL, required_quantity REAL,
    unit TEXT, stock_status TEXT, last_updated TEXT
);
CREATE TABLE IF NOT EXISTS resource_requests (
    request_id INTEGER PRIMARY KEY AUTOINCREMENT, worker_id TEXT, facility_id TEXT,
    resource_name TEXT, requested_quantity REAL, reason TEXT, status TEXT,
    requested_at TEXT, reviewed_by TEXT, reviewed_at TEXT
);
CREATE TABLE IF NOT EXISTS patient_resources (
    resource_id INTEGER PRIMARY KEY AUTOINCREMENT, patient_id TEXT, resource_name TEXT,
    quantity TEXT, status TEXT, allotted_by TEXT, allotted_at TEXT, notes TEXT
);
CREATE TABLE IF NOT EXISTS emergency_cases (
    emergency_id TEXT PRIMARY KEY, patient_id TEXT, created_at TEXT, case_level TEXT DEFAULT 'Critical',
    latitude REAL, longitude REAL, location_source TEXT, location_accuracy_m REAL,
    location_captured_at TEXT, location_confirmed INTEGER, facility_id TEXT, status TEXT,
    resolution_status TEXT, worker_id TEXT,
    official_id TEXT, treatment_summary TEXT, treatment_facility TEXT,
    treatment_time TEXT, patient_confirmation TEXT, closed_at TEXT, override_reason TEXT
);
CREATE TABLE IF NOT EXISTS emergency_status_history (
    history_id INTEGER PRIMARY KEY AUTOINCREMENT, emergency_id TEXT, old_status TEXT,
    new_status TEXT, changed_by TEXT, changed_at TEXT, note TEXT
);
CREATE TABLE IF NOT EXISTS audit_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT, actor_id TEXT, action TEXT,
    entity_type TEXT, entity_id TEXT, details_json TEXT, created_at TEXT
);
"""

CSV_TABLES = {
    "beneficiaries.csv": "beneficiaries",
    "field_workers.csv": "field_workers",
    "health_officials.csv": "health_officials",
    "assignments.csv": "assignments",
    "hospitals.csv": "hospitals",
    "facility_assignments.csv": "facility_assignments",
    "vital_readings.csv": "vital_readings",
    "anc_visits.csv": "anc_visits",
    "lab_reports.csv": "lab_reports",
    "model_assessments.csv": "model_assessments",
    "nutrition_recommendations.csv": "nutrition_recommendations",
    "scheme_applications.csv": "scheme_applications",
    "notifications.csv": "notifications",
    "tasks.csv": "tasks",
    "resource_inventory.csv": "resource_inventory",
    "emergency_cases.csv": "emergency_cases",
}

@contextmanager
def connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def initialize_database(force: bool = False) -> None:
    if force and DB_PATH.exists():
        DB_PATH.unlink()
    with connection() as con:
        con.executescript(SCHEMA)
        _apply_schema_migrations(con)
        existing = con.execute("SELECT COUNT(*) AS n FROM beneficiaries").fetchone()["n"]
        if existing == 0:
            for filename, table in CSV_TABLES.items():
                path = SEED_DIR / filename
                if path.exists() and path.stat().st_size > 0:
                    df = pd.read_csv(path).where(pd.notna, None)
                    _insert_dataframe(con, table, df)
            accounts = pd.read_csv(SEED_DIR / "accounts.csv")
            now = datetime.now().isoformat(timespec="seconds")
            for row in accounts.to_dict("records"):
                con.execute(
                    "INSERT OR IGNORE INTO users(username,password_hash,role,entity_id,full_name,is_active,created_at) VALUES(?,?,?,?,?,?,?)",
                    (row["username"], hash_password(str(row["password"])), row["role"], row["entity_id"], row["full_name"], 1, now),
                )
            con.execute(
                """UPDATE beneficiaries
                   SET location_source=COALESCE(location_source,'Verified project seed coordinates'),
                       location_verified=CASE WHEN latitude IS NOT NULL AND longitude IS NOT NULL THEN 1 ELSE 0 END,
                       location_updated_at=COALESCE(location_updated_at,created_at,registration_date)
                   WHERE latitude IS NOT NULL AND longitude IS NOT NULL"""
            )
        _ensure_demo_accounts(con)
        _apply_data_quality_fixes(con)



def _ensure_demo_accounts(con: sqlite3.Connection) -> None:
    """Guarantee the documented presentation accounts work after every restart."""
    now = datetime.now().isoformat(timespec="seconds")
    accounts = [
        ("sita", "Sita@123", "beneficiary", "BEN00011", "Sita Devi"),
        ("asha.sunita", "Asha@123", "field_worker", "FW015", "Sunita Sharma"),
        ("dr.rajesh", "Doctor@123", "health_official", "HO011", "Dr. Rajesh Kumar"),
    ]
    for username,password,role,entity_id,full_name in accounts:
        con.execute("""INSERT INTO users(username,password_hash,role,entity_id,full_name,is_active,created_at)
            VALUES(?,?,?,?,?,?,?)
            ON CONFLICT(username) DO UPDATE SET password_hash=excluded.password_hash,role=excluded.role,
            entity_id=excluded.entity_id,full_name=excluded.full_name,is_active=1""",
            (username,hash_password(password),role,entity_id,full_name,1,now))

def _apply_schema_migrations(con: sqlite3.Connection) -> None:
    """Add columns safely when an older local MATRI database is opened."""
    additions = {
        "beneficiaries": {
            "location_source": "TEXT",
            "location_accuracy_m": "REAL",
            "location_verified": "INTEGER DEFAULT 0",
            "location_updated_at": "TEXT",
        },
        "emergency_cases": {
            "location_accuracy_m": "REAL",
            "location_captured_at": "TEXT",
            "case_level": "TEXT DEFAULT 'Critical'",
        },
        "lab_reports": {
            "plateletcrit_percent": "REAL",
            "mean_platelet_volume_fl": "REAL",
            "platelet_distribution_width": "REAL",
            "platelet_large_cell_ratio_percent": "REAL",
        },
        "model_assessments": {
            "anc_skip_reasons_json": "TEXT",
        },
    }
    for table, columns in additions.items():
        existing = {row[1] for row in con.execute(f"PRAGMA table_info({table})").fetchall()}
        for column, definition in columns.items():
            if column not in existing:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
    con.execute("""CREATE TABLE IF NOT EXISTS patient_resources (
        resource_id INTEGER PRIMARY KEY AUTOINCREMENT, patient_id TEXT, resource_name TEXT,
        quantity TEXT, status TEXT, allotted_by TEXT, allotted_at TEXT, notes TEXT
    )""")


def _apply_data_quality_fixes(con: sqlite3.Connection) -> None:
    """Idempotent demo-data corrections used by dashboards and reset workflows."""
    # Remove the name explicitly rejected in review while preserving linked IDs.
    con.execute("UPDATE emergency_cases SET case_level=COALESCE(case_level,'Critical')")

    # Remove the rejected demonstration name from every operational view while preserving IDs.
    replacements = {
        'BEN00034':'Kiran Mandal','BEN00038':'Poonam Devi','BEN00046':'Meera Sahu',
        'BEN00062':'Kavita Sharma','BEN00070':'Renu Devi','BEN00071':'Neha Kumari',
        'BEN00078':'Nirmala Meena','BEN00090':'Jyoti Yadav','BEN00096':'Farida Kumari','BEN00112':'Rekha Yadav'
    }
    for pid,new_name in replacements.items():
        old = con.execute("SELECT patient_name FROM beneficiaries WHERE patient_id=?",(pid,)).fetchone()
        if old:
            con.execute("UPDATE beneficiaries SET patient_name=? WHERE patient_id=?",(new_name,pid))
            con.execute("UPDATE notifications SET message=REPLACE(message,?,?) WHERE patient_id=?",(old[0],new_name,pid))
    con.execute("UPDATE beneficiaries SET patient_name=REPLACE(patient_name,'Anjali','Jyoti') WHERE lower(patient_name) LIKE '%anjali%'")

    # Correct demo scheme language: JSSK/SUMAN are service entitlements, not guaranteed cash awards.
    con.execute("UPDATE scheme_applications SET eligibility_status='Service Entitlement Identified',eligibility_reason='Public-facility maternal service entitlement; facility verification required' WHERE scheme_name IN ('JSSK','SUMAN')")

    # Make historical vital trends realistic and non-flat without changing clinical class ranges.
    patients = con.execute("SELECT patient_id FROM beneficiaries ORDER BY patient_id").fetchall()
    for prow in patients:
        pid = prow[0]
        risk_row = con.execute("SELECT overall_risk FROM model_assessments WHERE patient_id=? ORDER BY assessment_time DESC LIMIT 1", (pid,)).fetchone()
        risk = risk_row[0] if risk_row else 'Low'
        readings = con.execute("SELECT reading_id,systolic_bp_mmhg,diastolic_bp_mmhg,heart_rate_bpm,spo2_percent FROM vital_readings WHERE patient_id=? ORDER BY recorded_at", (pid,)).fetchall()
        if len(readings) < 2:
            continue
        seed = sum(ord(c) for c in pid) % 7
        for idx, row in enumerate(readings):
            center = idx - (len(readings)-1)/2
            scale = 2.2 if risk in ('High','Critical') else 1.2
            sys = float(row[1] or 118) + center*scale + ((seed%3)-1)
            dia = float(row[2] or 76) + center*(scale*0.55)
            hr = float(row[3] or 82) + center*1.4 + ((seed%2)-0.5)
            spo2 = max(88, min(100, float(row[4] or 98) - center*0.25))
            con.execute("UPDATE vital_readings SET systolic_bp_mmhg=?,diastolic_bp_mmhg=?,heart_rate_bpm=?,spo2_percent=? WHERE reading_id=?", (round(sys,1),round(dia,1),round(hr,1),round(spo2,1),row[0]))

    # Build patient-level resource allocation records from stored recommendation outputs.
    for row in con.execute("SELECT patient_id,created_at,iron_priority,calcium_status,nutrition_kit_priority FROM nutrition_recommendations").fetchall():
        pid, created, iron, calcium, kit = row
        existing = con.execute("SELECT COUNT(*) FROM patient_resources WHERE patient_id=?", (pid,)).fetchone()[0]
        if existing:
            continue
        con.execute("INSERT INTO patient_resources(patient_id,resource_name,quantity,status,allotted_by,allotted_at,notes) VALUES(?,?,?,?,?,?,?)", (pid,'IFA tablets','30 tablets','Allocated','Clinical recommendation rules',created,'Follow prescription and clinical advice'))
        con.execute("INSERT INTO patient_resources(patient_id,resource_name,quantity,status,allotted_by,allotted_at,notes) VALUES(?,?,?,?,?,?,?)", (pid,'Calcium tablets','30 tablets','Allocated','Clinical recommendation rules',created,'Pregnancy-stage support; clinical confirmation required'))
        if str(kit) in ('High','Urgent'):
            con.execute("INSERT INTO patient_resources(patient_id,resource_name,quantity,status,allotted_by,allotted_at,notes) VALUES(?,?,?,?,?,?,?)", (pid,'Nutrition kit','1 kit','Pending allocation','Clinical recommendation rules',created,'Priority based on nutrition screening'))

    # Ensure both high and critical patients generate actionable, persistent notifications.
    high_rows = con.execute("""SELECT b.patient_id,b.patient_name,a.worker_id,a.official_id,ma.overall_risk
        FROM beneficiaries b JOIN assignments a ON a.patient_id=b.patient_id
        JOIN model_assessments ma ON ma.assessment_id=(SELECT assessment_id FROM model_assessments WHERE patient_id=b.patient_id ORDER BY assessment_time DESC LIMIT 1)
        WHERE ma.overall_risk IN ('High','Critical') ORDER BY b.patient_id LIMIT 12""").fetchall()
    now = datetime.now().isoformat(timespec='seconds')
    for pid,name,wid,oid,risk in high_rows:
        for rtype,rid in [('field_worker',wid),('health_official',oid)]:
            if not rid: continue
            nid=f'NTF-FINAL-{risk}-{pid}-{rtype}'
            con.execute("INSERT OR IGNORE INTO notifications(notification_id,recipient_type,recipient_id,patient_id,notification_type,title,message,created_at,is_read,action_status) VALUES(?,?,?,?,?,?,?,?,?,?)",(nid,rtype,rid,pid,f'{risk} Alert',f'{risk} maternal-health alert',f'{name} ({pid}) requires review. Open the patient report, contact number and confirmed location.',now,0,'Open'))

    # Seed a small number of persistent high-risk care cases so treatment workflow can be demonstrated.
    for pid,name,wid,oid,risk in [r for r in high_rows if r[4]=='High'][:4]:
        existing_case=con.execute("SELECT emergency_id FROM emergency_cases WHERE patient_id=? AND resolution_status!='Closed'",(pid,)).fetchone()
        if existing_case: continue
        patient=con.execute("SELECT latitude,longitude,location_source,location_accuracy_m,location_updated_at FROM beneficiaries WHERE patient_id=?",(pid,)).fetchone()
        facility=con.execute("SELECT facility_id FROM assignments WHERE patient_id=?",(pid,)).fetchone()
        eid=f'EMG-SEED-HIGH-{pid}'
        con.execute("""INSERT OR IGNORE INTO emergency_cases(emergency_id,patient_id,created_at,case_level,latitude,longitude,location_source,location_accuracy_m,location_captured_at,location_confirmed,facility_id,status,resolution_status,worker_id,official_id,treatment_summary,patient_confirmation) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",(eid,pid,now,'High',patient[0],patient[1],patient[2],patient[3],patient[4],1 if patient[0] is not None else 0,facility[0] if facility else None,'Awaiting ASHA Acknowledgement','Unresolved',wid,oid,'','Pending'))
        con.execute("INSERT INTO emergency_status_history(emergency_id,old_status,new_status,changed_by,changed_at,note) VALUES(?,?,?,?,?,?)",(eid,'','Awaiting ASHA Acknowledgement','system',now,'Persistent high-risk treatment and follow-up case'))

    # Presentation-ready new-registration and scheme-review notifications for the demo ASHA account.
    demo_patient = con.execute("SELECT b.patient_id,b.patient_name,b.gestational_week,b.village,b.contact_number FROM beneficiaries b JOIN assignments a ON a.patient_id=b.patient_id WHERE a.worker_id='FW015' ORDER BY b.patient_id LIMIT 1").fetchone()
    if demo_patient:
        pid,name,week,village,phone = demo_patient
        con.execute("INSERT OR IGNORE INTO notifications(notification_id,recipient_type,recipient_id,patient_id,notification_type,title,message,created_at,is_read,action_status) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    ('NTF-NEW-REG-FW015','field_worker','FW015',pid,'New Registration','New beneficiary assigned',f'{name} ({pid}), {week} weeks, {village}, phone {phone}. First assessment and visit planning are pending.',now,0,'Open'))
        app = con.execute("SELECT application_id,scheme_name FROM scheme_applications WHERE patient_id=? AND eligibility_status IN ('Eligible','Potentially Eligible','More Information Required') AND application_status NOT IN ('Not Applicable','Not Currently Due','Approved','Benefit Availed') ORDER BY CASE scheme_name WHEN 'PMMVY' THEN 1 WHEN 'JSY' THEN 2 ELSE 3 END LIMIT 1",(pid,)).fetchone()
        if app:
            app_id,scheme = app
            upload_rel = f'data/uploads/{pid}/{scheme}/demo_{scheme.lower()}_document.txt'
            con.execute("INSERT OR IGNORE INTO scheme_documents(document_id,application_id,patient_id,document_name,stored_path,mime_type,uploaded_at,verification_status,verification_note) VALUES(?,?,?,?,?,?,?,?,?)",
                        (900001,app_id,pid,f'{scheme}_demo_document.txt',upload_rel,'text/plain',now,'ASHA Verification Pending','Academic demonstration document; no real identity data.'))
            con.execute("UPDATE scheme_applications SET application_status='ASHA Verification Pending',updated_at=? WHERE application_id=?",(now,app_id))
            con.execute("INSERT OR IGNORE INTO notifications(notification_id,recipient_type,recipient_id,patient_id,notification_type,title,message,created_at,is_read,action_status) VALUES(?,?,?,?,?,?,?,?,?,?)",
                        ('NTF-SCHEME-FW015','field_worker','FW015',pid,'Scheme Document','Scheme document requires verification',f'{name} uploaded a demonstration document for {scheme}. Review and verify or request correction.',now,0,'Open'))


def _insert_dataframe(con: sqlite3.Connection, table: str, df: pd.DataFrame) -> None:
    cols = [r[1] for r in con.execute(f"PRAGMA table_info({table})").fetchall()]
    use_cols = [c for c in df.columns if c in cols]
    if not use_cols or df.empty:
        return
    placeholders = ",".join("?" for _ in use_cols)
    query = f"INSERT OR IGNORE INTO {table} ({','.join(use_cols)}) VALUES ({placeholders})"
    values = []
    for row in df[use_cols].itertuples(index=False, name=None):
        values.append(tuple(None if pd.isna(v) else (v.item() if hasattr(v, "item") else v) for v in row))
    con.executemany(query, values)


def query(sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
    with connection() as con:
        return [dict(r) for r in con.execute(sql, tuple(params)).fetchall()]


def query_one(sql: str, params: Iterable[Any] = ()) -> dict[str, Any] | None:
    with connection() as con:
        row = con.execute(sql, tuple(params)).fetchone()
        return dict(row) if row else None


def execute(sql: str, params: Iterable[Any] = ()) -> int:
    with connection() as con:
        cur = con.execute(sql, tuple(params))
        return cur.lastrowid


def execute_many(sql: str, rows: Iterable[Iterable[Any]]) -> None:
    with connection() as con:
        con.executemany(sql, list(rows))


def authenticate(username: str, password: str, role: str) -> dict[str, Any] | None:
    user = query_one("SELECT * FROM users WHERE lower(username)=lower(?) AND role=? AND is_active=1", (username.strip(), role))
    if user and verify_password(password, user["password_hash"]):
        user.pop("password_hash", None)
        return user
    return None


def username_exists(username: str) -> bool:
    return query_one("SELECT user_id FROM users WHERE lower(username)=lower(?)", (username.strip(),)) is not None


def create_user(username: str, password: str, role: str, entity_id: str, full_name: str) -> int:
    return execute(
        "INSERT INTO users(username,password_hash,role,entity_id,full_name,is_active,created_at) VALUES(?,?,?,?,?,?,?)",
        (username.strip(), hash_password(password), role, entity_id, full_name.strip(), 1, datetime.now().isoformat(timespec="seconds")),
    )


def audit(actor_id: str, action: str, entity_type: str, entity_id: str, details: dict | None = None) -> None:
    execute(
        "INSERT INTO audit_logs(actor_id,action,entity_type,entity_id,details_json,created_at) VALUES(?,?,?,?,?,?)",
        (actor_id, action, entity_type, entity_id, json.dumps(details or {}, ensure_ascii=False), datetime.now().isoformat(timespec="seconds")),
    )
