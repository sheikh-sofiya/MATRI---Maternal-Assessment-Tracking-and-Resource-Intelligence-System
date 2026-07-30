from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from services import database_service as db


class DatabaseQualityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="maternal_db_quality_")
        cls.original = db.DB_PATH
        db.DB_PATH = Path(cls.tmp.name) / "quality.db"
        db.initialize_database(force=True)

    @classmethod
    def tearDownClass(cls):
        db.DB_PATH = cls.original
        cls.tmp.cleanup()

    def test_01_seed_has_three_role_populations(self):
        self.assertEqual(db.query_one("SELECT COUNT(*) n FROM beneficiaries")["n"], 180)
        self.assertEqual(db.query_one("SELECT COUNT(*) n FROM field_workers")["n"], 15)
        self.assertEqual(db.query_one("SELECT COUNT(*) n FROM health_officials")["n"], 12)

    def test_02_no_rejected_patient_name(self):
        self.assertEqual(db.query_one("SELECT COUNT(*) n FROM beneficiaries WHERE lower(patient_name) LIKE '%anjali%'")["n"], 0)

    def test_03_all_beneficiaries_have_assignment(self):
        self.assertEqual(db.query_one("SELECT COUNT(*) n FROM beneficiaries b LEFT JOIN assignments a ON a.patient_id=b.patient_id WHERE a.patient_id IS NULL")["n"], 0)

    def test_04_all_assignments_reference_workers_and_officials(self):
        self.assertEqual(db.query_one("SELECT COUNT(*) n FROM assignments a LEFT JOIN field_workers w ON w.worker_id=a.worker_id WHERE w.worker_id IS NULL")["n"], 0)
        self.assertEqual(db.query_one("SELECT COUNT(*) n FROM assignments a LEFT JOIN health_officials h ON h.official_id=a.official_id WHERE h.official_id IS NULL")["n"], 0)

    def test_05_each_seed_patient_has_multiple_vital_points(self):
        row = db.query_one("SELECT MIN(n) minimum FROM (SELECT patient_id,COUNT(*) n FROM vital_readings GROUP BY patient_id)")
        self.assertGreaterEqual(row["minimum"], 6)

    def test_06_vital_history_is_not_flat_for_all_patients(self):
        row = db.query_one("SELECT COUNT(*) n FROM (SELECT patient_id FROM vital_readings GROUP BY patient_id HAVING MIN(systolic_bp_mmhg)<>MAX(systolic_bp_mmhg))")
        self.assertGreaterEqual(row["n"], 170)

    def test_07_each_seed_patient_has_multiple_lab_reports(self):
        row = db.query_one("SELECT MIN(n) minimum FROM (SELECT patient_id,COUNT(*) n FROM lab_reports GROUP BY patient_id)")
        self.assertGreaterEqual(row["minimum"], 4)

    def test_08_each_seed_patient_has_multiple_assessments(self):
        row = db.query_one("SELECT MIN(n) minimum FROM (SELECT patient_id,COUNT(*) n FROM model_assessments GROUP BY patient_id)")
        self.assertGreaterEqual(row["minimum"], 4)

    def test_09_anc_reason_json_contains_multiple_real_reasons(self):
        rows = db.query("SELECT anc_skip_reasons_json FROM model_assessments")
        reasons = set()
        for row in rows:
            reasons.update(json.loads(row["anc_skip_reasons_json"] or "[]"))
        self.assertGreaterEqual(len(reasons), 5)
        self.assertNotEqual(reasons, {"ANC Follow-up"})

    def test_10_scheme_service_entitlements_are_not_cash_predictions(self):
        for scheme in ["JSSK", "SUMAN"]:
            rows = db.query("SELECT eligibility_status,application_status FROM scheme_applications WHERE scheme_name=?", (scheme,))
            self.assertTrue(all(r["eligibility_status"] == "Service Entitlement Identified" for r in rows))
            self.assertTrue(all(r["application_status"] == "Confirm Public-Facility Use" for r in rows))

    def test_11_not_applicable_schemes_do_not_have_pending_documents(self):
        row = db.query_one("""SELECT COUNT(*) n FROM scheme_documents d JOIN scheme_applications s ON s.application_id=d.application_id
            WHERE s.application_status IN ('Not Applicable','Not Currently Due') OR s.eligibility_status IN ('Not Eligible','Not Currently Due')""")
        self.assertEqual(row["n"], 0)

    def test_12_demo_scheme_document_is_for_potentially_eligible_case(self):
        rows = db.query("SELECT s.eligibility_status,s.application_status,d.verification_status FROM scheme_documents d JOIN scheme_applications s ON s.application_id=d.application_id")
        self.assertGreaterEqual(len(rows), 1)
        for row in rows:
            self.assertIn(row["eligibility_status"], {"Eligible", "Potentially Eligible", "More Information Required"})
            self.assertEqual(row["verification_status"], "ASHA Verification Pending")

    def test_13_tasks_have_diverse_types_and_due_dates(self):
        self.assertGreaterEqual(db.query_one("SELECT COUNT(DISTINCT task_type) n FROM tasks")["n"], 5)
        self.assertGreater(db.query_one("SELECT COUNT(*) n FROM tasks WHERE due_date<date('now')")["n"], 0)
        self.assertGreater(db.query_one("SELECT COUNT(*) n FROM tasks WHERE due_date>date('now')")["n"], 0)

    def test_14_notifications_cover_required_workflows(self):
        types = {r["notification_type"] for r in db.query("SELECT DISTINCT notification_type FROM notifications")}
        self.assertTrue(any("Alert" in x for x in types))
        self.assertIn("New Registration", types)
        self.assertIn("Scheme Verification", types)
        self.assertIn("ANC Reminder", types)

    def test_15_resource_allocation_origin_is_neutral(self):
        rows = db.query("SELECT DISTINCT allotted_by FROM patient_resources")
        text = " ".join(str(r["allotted_by"]) for r in rows).lower()
        self.assertNotIn("matri", text)

    def test_16_hospital_directory_has_coordinates_and_contacts(self):
        row = db.query_one("SELECT COUNT(*) n FROM hospitals WHERE latitude IS NOT NULL AND longitude IS NOT NULL AND primary_contact IS NOT NULL")
        self.assertGreaterEqual(row["n"], 30)

    def test_17_location_coordinates_are_plausible(self):
        row = db.query_one("SELECT COUNT(*) n FROM beneficiaries WHERE latitude NOT BETWEEN -90 AND 90 OR longitude NOT BETWEEN -180 AND 180")
        self.assertEqual(row["n"], 0)

    def test_18_next_anc_dates_exist(self):
        self.assertGreater(db.query_one("SELECT COUNT(*) n FROM anc_visits WHERE next_visit_date IS NOT NULL")["n"], 100)

    def test_19_sqlite_integrity_check_passes(self):
        with db.connection() as con:
            self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_20_sqlite_foreign_key_check_is_empty(self):
        with db.connection() as con:
            self.assertEqual(con.execute("PRAGMA foreign_key_check").fetchall(), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
