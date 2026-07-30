from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from services import database_service as db
from services.assessment_service import (
    confirm_patient_location,
    patient_confirm_treatment,
    patient_snapshot,
    run_combined_assessment,
    simulate_watch_reading,
    update_emergency_status,
)
from services.auth_service import login, register_beneficiary
from services.chatbot_service import answer
from services.model_service import model_metrics
from services.rule_service import nutrition_and_resources, scheme_screening
from services.clinical_service import disease_screening_summary
from services.scheme_service import scheme_info


class MatriServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory(prefix="matri_test_")
        cls.original_db = db.DB_PATH
        db.DB_PATH = Path(cls.tmp.name) / "matri_test.db"
        db.initialize_database(force=True)

    @classmethod
    def tearDownClass(cls) -> None:
        db.DB_PATH = cls.original_db
        cls.tmp.cleanup()

    def test_01_seed_counts_and_demo_logins(self) -> None:
        self.assertEqual(db.query_one("SELECT COUNT(*) n FROM beneficiaries")["n"], 180)
        self.assertGreaterEqual(db.query_one("SELECT COUNT(*) n FROM hospitals")["n"], 10)
        self.assertIsNotNone(login("sita", "Sita@123", "beneficiary"))
        self.assertIsNotNone(login("asha.sunita", "Asha@123", "field_worker"))
        self.assertIsNotNone(login("dr.rajesh", "Doctor@123", "health_official"))

    def test_02_registration_blank_clinical_state_and_assignment(self) -> None:
        result = register_beneficiary(
            {
                "full_name": "Test Beneficiary",
                "age": 25,
                "username": "test.beneficiary",
                "password": "Test@123",
                "phone": "9876543210",
                "emergency_contact": "9876543211",
                "state": "Maharashtra",
                "district": "Mumbai",
                "block": "Mumbai",
                "village": "Ward Test",
                "pincode": "400001",
                "pregnancy_week": 18,
                "address": "Ward Test, Mumbai",
                "latitude": 19.076,
                "longitude": 72.878,
                "height_cm": 155,
                "weight_kg": 52,
                "food_preference": "Vegetarian",
                "allergies": "None recorded",
                "income_category": "Middle",
                "social_category": "OBC",
                "bank_account_available": True,
                "aadhaar_available": "yes",
                "preferred_language": "en",
                "consent": True,
            }
        )
        pid = result["entity_id"]
        p = db.query_one("SELECT * FROM beneficiaries WHERE patient_id=?", (pid,))
        self.assertEqual(p["clinical_status"], "Awaiting First Assessment")
        self.assertIsNone(db.query_one("SELECT * FROM vital_readings WHERE patient_id=?", (pid,)))
        self.assertIsNone(db.query_one("SELECT * FROM lab_reports WHERE patient_id=?", (pid,)))
        self.assertIsNotNone(result["assignment"].get("worker_id"))
        self.assertIsNotNone(result["assignment"].get("facility_id"))
        self.assertIsNotNone(db.query_one("SELECT * FROM tasks WHERE patient_id=?", (pid,)))

    def test_03_models_and_combined_assessment(self) -> None:
        reading = simulate_watch_reading("BEN00011")
        result = run_combined_assessment("BEN00011", reading, {})
        self.assertIn(result["overall_risk"], {"Low", "Moderate", "High", "Critical", "Assessment Pending", "Insufficient Data"})
        self.assertEqual(result["risk"]["status"], "OK")
        self.assertIn(result["preeclampsia"]["status"], {"OK", "Insufficient Data"})
        self.assertIn(result["anemia"]["status"], {"OK", "Insufficient Data"})
        self.assertTrue(result["nutrition"]["foods"])
        self.assertTrue(any("ANC attendance-support" in m["module"] for m in model_metrics()))

    def test_04_personalized_food_preference_and_allergy(self) -> None:
        result = nutrition_and_resources(
            {
                "haemoglobin": 9.2,
                "bmi": 17.9,
                "serum_ferritin": 10,
                "gestational_week": 24,
                "blood_glucose": 102,
                "food_preference": "Vegetarian",
                "allergies": "milk, groundnuts",
            }
        )
        foods = [f.lower() for f in result["foods"]]
        self.assertNotIn("milk", foods)
        self.assertNotIn("groundnuts", foods)
        self.assertNotIn("eggs", foods)
        self.assertIn("iron", result["focus"])

    def test_05_scheme_rules(self) -> None:
        output = scheme_screening(
            {
                "current_pregnancy_order": 1,
                "public_health_facility_planned": True,
                "institutional_delivery_planned": True,
                "trimester": "Second",
            }
        )
        self.assertEqual(set(output), {"PMMVY", "JSY", "JSSK", "PMSMA", "SUMAN"})
        self.assertIn("Verification", output["PMMVY"]["status"])

    def test_06_persistent_emergency_and_dual_confirmation(self) -> None:
        reading = simulate_watch_reading("BEN00012", {"convulsion": True})
        result = run_combined_assessment("BEN00012", reading, {"convulsion": True})
        self.assertEqual(result["overall_risk"], "Critical")
        emergency = result["emergency_case"]
        self.assertEqual(emergency["resolution_status"], "Unresolved")
        update_emergency_status(emergency["emergency_id"], "ASHA Acknowledged", emergency["worker_id"], "Contact initiated")
        update_emergency_status(
            emergency["emergency_id"],
            "Treatment Completed — Patient Confirmation Pending",
            emergency["worker_id"],
            "Treatment recorded",
            {
                "treatment_facility": "Verified project facility",
                "treatment_summary": "Clinical review completed",
                "treatment_time": "2026-07-29T18:00:00",
            },
        )
        pending = db.query_one("SELECT * FROM emergency_cases WHERE emergency_id=?", (emergency["emergency_id"],))
        self.assertEqual(pending["resolution_status"], "Unresolved")
        self.assertEqual(pending["patient_confirmation"], "Pending")
        patient_confirm_treatment(emergency["emergency_id"], "BEN00012", "Yes")
        closed = db.query_one("SELECT * FROM emergency_cases WHERE emergency_id=?", (emergency["emergency_id"],))
        self.assertEqual(closed["resolution_status"], "Closed")
        self.assertEqual(closed["patient_confirmation"], "Confirmed by Patient")

    def test_07_bilingual_role_aware_chatbot(self) -> None:
        en = answer("beneficiary", "BEN00011", "What do my latest health readings indicate?", "en")
        hi = answer("beneficiary", "BEN00011", "मेरी नवीनतम स्वास्थ्य रीडिंग क्या दर्शाती हैं?", "hi")
        worker = answer("field_worker", "FW015", "Which of my patients are currently critical?", "en")
        official = answer("health_official", "HO011", "How many critical cases are unresolved in my region?", "en")
        self.assertIn("latest", en.lower())
        self.assertTrue(any(ch in hi for ch in "अआइईउएओकखगघचजटतदनपबमयरलवशसह"))
        self.assertTrue(worker)
        self.assertIn("critical", official.lower())

    def test_08_confirmed_location_is_preserved_in_emergency(self) -> None:
        location = confirm_patient_location(
            "BEN00013",
            {
                "latitude": 19.112233,
                "longitude": 72.887766,
                "accuracy": 18,
                "source": "Browser GPS",
                "captured_at": "2026-07-29T22:30:00",
                "confirmed": True,
            },
        )
        reading = simulate_watch_reading("BEN00013", {"convulsion": True})
        result = run_combined_assessment("BEN00013", reading, {"convulsion": True}, location)
        emergency = result["emergency_case"]
        self.assertAlmostEqual(emergency["latitude"], 19.112233, places=6)
        self.assertAlmostEqual(emergency["longitude"], 72.887766, places=6)
        self.assertEqual(emergency["location_source"], "Browser GPS")
        self.assertEqual(emergency["location_confirmed"], 1)
        self.assertEqual(emergency["location_accuracy_m"], 18)


    def test_09_legacy_symptom_list_never_crashes(self) -> None:
        db.execute("UPDATE anc_visits SET symptoms_json=? WHERE visit_id=(SELECT visit_id FROM anc_visits WHERE patient_id=? ORDER BY visit_date DESC LIMIT 1)", ('["Severe headache", "Blurred vision"]', 'BEN00011'))
        result = disease_screening_summary('BEN00011', 'en')
        self.assertGreaterEqual(len(result), 6)
        self.assertTrue(any(x['condition_key'] == 'Eclampsia' for x in result))

    def test_10_operational_names_and_scheme_review_seed(self) -> None:
        self.assertEqual(db.query_one("SELECT COUNT(*) n FROM beneficiaries WHERE lower(patient_name) LIKE '%anjali%'")["n"], 0)
        self.assertGreaterEqual(db.query_one("SELECT COUNT(*) n FROM scheme_documents d JOIN assignments a ON a.patient_id=d.patient_id WHERE a.worker_id='FW015' AND d.verification_status='ASHA Verification Pending'")["n"], 1)
        self.assertGreaterEqual(db.query_one("SELECT COUNT(*) n FROM notifications WHERE recipient_id='FW015' AND notification_type IN ('New Registration','Scheme Document')")["n"], 2)

    def test_11_scheme_metadata_has_benefit_and_criteria(self) -> None:
        for scheme in ['PMMVY','JSY','JSSK','PMSMA','SUMAN']:
            info = scheme_info(scheme, 'en')
            self.assertTrue(info['benefit'])
            self.assertTrue(info['criteria'])
            self.assertTrue(info['next'])


if __name__ == "__main__":
    unittest.main(verbosity=2)
