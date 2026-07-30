from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class StaticProjectTests(unittest.TestCase):
    def test_all_python_files_parse(self) -> None:
        files = list(ROOT.rglob("*.py"))
        self.assertGreater(len(files), 15)
        for path in files:
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))

    def test_required_files_exist(self) -> None:
        required = [
            "app.py",
            ".streamlit/config.toml",
            "assets/matri_logo.png",
            "ui/beneficiary_ui.py",
            "ui/field_worker_ui.py",
            "ui/health_official_ui.py",
            "services/model_service.py",
            "services/rule_service.py",
            "services/database_service.py",
            "localization/translations.py",
            "requirements.txt",
        ]
        for rel in required:
            self.assertTrue((ROOT / rel).exists(), rel)

    def test_exact_two_primary_pages_per_role(self) -> None:
        beneficiary = (ROOT / "ui/beneficiary_ui.py").read_text()
        worker = (ROOT / "ui/field_worker_ui.py").read_text()
        official = (ROOT / "ui/health_official_ui.py").read_text()
        self.assertIn('tr("my_health_dashboard"', beneficiary)
        self.assertIn('tr("guidance_history"', beneficiary)
        self.assertIn('tr("my_area_overview"', worker)
        self.assertIn('tr("beneficiary_details"', worker)
        self.assertIn('tr("command_centre"', official)
        self.assertIn('tr("analytics_reports"', official)
        self.assertNotIn('bottom_nav', beneficiary)
        self.assertNotIn('bottom_nav', worker)
        self.assertNotIn('bottom_nav', official)
        self.assertNotIn('ASHA Assistant" if', worker)
        self.assertNotIn('Official Assistant" if', official)

    def test_auth_session_contract(self) -> None:
        session = (ROOT / "utils/session_manager.py").read_text(encoding="utf-8")
        auth = (ROOT / "ui/auth_ui.py").read_text(encoding="utf-8")
        self.assertIn("def login_user", session)
        self.assertIn("from utils.session_manager import login_user", auth)



if __name__ == "__main__":
    unittest.main(verbosity=2)
