from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BEN = (ROOT / "ui/beneficiary_ui.py").read_text(encoding="utf-8")
FW = (ROOT / "ui/field_worker_ui.py").read_text(encoding="utf-8")
HO = (ROOT / "ui/health_official_ui.py").read_text(encoding="utf-8")
COMP = (ROOT / "ui/components.py").read_text(encoding="utf-8")
DIALOG = (ROOT / "ui/global_dialogs.py").read_text(encoding="utf-8")
AUTH = (ROOT / "ui/auth_ui.py").read_text(encoding="utf-8")
CHARTS = (ROOT / "ui/chart_helpers.py").read_text(encoding="utf-8")


class UIContractTests(unittest.TestCase):
    def test_01_beneficiary_uses_safe_datetime_parser(self):
        self.assertIn("parse_datetime_series", BEN)
        self.assertNotIn("pd.to_datetime(readings.recorded_at)", BEN)

    def test_02_history_uses_separate_compatible_charts(self):
        for helper in ["build_bp_trend", "build_vital_trend", "build_single_metric_trend", "build_risk_trend"]:
            self.assertIn(helper, BEN)
        self.assertNotIn("Risk variation (0 pending", BEN)

    def test_03_scheme_upload_has_eligibility_guard(self):
        self.assertIn("def _scheme_upload_allowed", BEN)
        self.assertIn("No document upload is required at this stage", BEN)

    def test_04_jssk_and_suman_uploads_are_disabled(self):
        self.assertIn('if scheme in {"JSSK", "SUMAN"}', BEN)
        self.assertIn("return False", BEN)

    def test_05_home_dashboard_has_self_assessment(self):
        self.assertIn("_assessment_flow", BEN)
        self.assertIn("start_assessment", BEN)

    def test_06_home_dashboard_has_assistant(self):
        self.assertIn("_home_assistant", BEN)
        self.assertIn("MATRI Health Assistant", BEN)

    def test_07_header_has_location_assistant_notifications_logout(self):
        for term in ["Set location", "Assistant", "notification_panel", "Logout"]:
            self.assertIn(term, COMP)

    def test_08_login_requests_location_dialog(self):
        session = (ROOT / "utils/session_manager.py").read_text(encoding="utf-8")
        self.assertIn("show_location_dialog = True", session)
        self.assertIn("Browser GPS", DIALOG)
        self.assertIn("Manual coordinate fallback", DIALOG)

    def test_09_field_worker_has_popup_report(self):
        self.assertIn('@st.dialog("Beneficiary Report"', FW)
        self.assertIn("ANC Visit Skip Probability", FW)
        self.assertIn("Disease risk and safety screening", FW)

    def test_10_field_worker_has_clinical_visit_entry(self):
        self.assertIn("Save ANC visit and reports", FW)
        self.assertIn("INSERT INTO anc_visits", FW)
        self.assertIn("INSERT INTO lab_reports", FW)
        self.assertIn("INSERT INTO vital_readings", FW)

    def test_11_field_worker_tasks_show_overdue_today_upcoming(self):
        for term in ["Overdue by", "Due today", "Upcoming in"]:
            self.assertIn(term, FW)

    def test_12_route_uses_logged_in_worker_origin(self):
        self.assertIn("current_location_field_worker_", FW)
        self.assertIn("directions_url", FW)

    def test_13_official_analytics_uses_recorded_anc_reasons(self):
        self.assertIn("anc_skip_reasons_json", HO)
        self.assertIn("build_anc_reason_chart", HO)
        self.assertNotIn("reason_rows=pd.DataFrame({", HO)

    def test_14_official_scheme_chart_uses_workflow_status(self):
        self.assertIn("build_scheme_status_chart", HO)
        self.assertIn("Eligible/service beneficiaries by block", HO)

    def test_15_official_map_tooltip_has_patient_operational_details(self):
        for term in ["{patient_name}", "{patient_id}", "{contact_number}", "{anc_skip}", "{disease}", "{resource_need}"]:
            self.assertIn(term, HO)

    def test_16_no_duplicate_bottom_navigation(self):
        for text in [BEN, FW, HO]:
            self.assertNotIn("bottom_nav", text)
            self.assertNotIn("bottom navigation", text.lower())

    def test_17_no_demo_login_panel(self):
        self.assertNotIn("Demonstration logins", AUTH)
        self.assertNotIn("Demo credentials", AUTH)

    def test_18_pregnancy_week_input_is_integer(self):
        self.assertIn("min_value=1, max_value=42", AUTH)
        self.assertIn("step=1", AUTH)

    def test_19_logout_has_red_visual_contract(self):
        styles = (ROOT / "ui/styles.py").read_text(encoding="utf-8")
        self.assertIn('button[title="Logout"]', styles)
        self.assertIn("#b42318", styles)

    def test_20_all_ui_python_files_parse(self):
        for path in (ROOT / "ui").glob("*.py"):
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


if __name__ == "__main__":
    unittest.main(verbosity=2)
