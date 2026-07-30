from __future__ import annotations

import json
import unittest
from pathlib import Path

import joblib
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "model_data"
EVAL = ROOT / "ml" / "evaluation"
ART = ROOT / "ml" / "final_artifacts"


class ModelDataAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary = pd.read_csv(EVAL / "final_model_and_rule_evaluation.csv")

    def test_01_all_expected_data_files_exist(self):
        expected = [
            "01_overall_risk/nfhs5_maternal_risk_complete_cases_8930.csv",
            "02_preeclampsia/platelet_preeclampsia_severity_study_174.csv",
            "03_anaemia/cbc_anaemia_classification_976.csv",
            "04_anc_adherence/bdhs_anc_attendance_3839.csv",
            "05_hypertensive_cardiac/hypertensive_pregnancy_cardiac_study_100.csv",
            "06_eclampsia_rules/eclampsia_warning_screening_149864.csv",
            "07_antepartum_haemorrhage_rules/aph_warning_screening_91495.csv",
            "08_postpartum_haemorrhage_rules/pph_risk_screening_69831.csv",
            "09_nutrition_resource_rules/nutrition_resource_recommendations_27220.csv",
            "10_scheme_eligibility_rules/scheme_eligibility_screening_28408.csv",
            "11_hospital_directory/verified_hospital_directory.csv",
        ]
        for rel in expected:
            self.assertTrue((DATA / rel).exists(), rel)

    def test_02_full_source_row_counts_are_preserved(self):
        expected = {
            "01_overall_risk/nfhs5_maternal_risk_complete_cases_8930.csv": 8930,
            "02_preeclampsia/platelet_preeclampsia_severity_study_174.csv": 174,
            "03_anaemia/cbc_anaemia_classification_976.csv": 976,
            "04_anc_adherence/bdhs_anc_attendance_3839.csv": 3839,
            "05_hypertensive_cardiac/hypertensive_pregnancy_cardiac_study_100.csv": 100,
            "06_eclampsia_rules/eclampsia_warning_screening_149864.csv": 149864,
            "07_antepartum_haemorrhage_rules/aph_warning_screening_91495.csv": 91495,
            "08_postpartum_haemorrhage_rules/pph_risk_screening_69831.csv": 69831,
            "09_nutrition_resource_rules/nutrition_resource_recommendations_27220.csv": 27220,
            "10_scheme_eligibility_rules/scheme_eligibility_screening_28408.csv": 28408,
        }
        for rel, rows in expected.items():
            self.assertEqual(len(pd.read_csv(DATA / rel, low_memory=False)), rows, rel)

    def test_03_dataset_filenames_are_neutral(self):
        for path in DATA.rglob("*"):
            self.assertNotIn("matri", path.name.lower())

    def test_04_dataset_engine_labels_are_neutral(self):
        for rel in [
            "09_nutrition_resource_rules/nutrition_resource_recommendations_27220.csv",
            "10_scheme_eligibility_rules/scheme_eligibility_screening_28408.csv",
        ]:
            frame = pd.read_csv(DATA / rel, low_memory=False)
            text = " ".join(frame.select_dtypes(include="object").astype(str).head(100).values.flatten()).lower()
            self.assertNotIn("matri", text)

    def test_05_overall_risk_target_present(self):
        frame = pd.read_csv(DATA / "01_overall_risk/nfhs5_maternal_risk_complete_cases_8930.csv")
        self.assertIn("maternal_risk_screening_level", frame)
        self.assertGreaterEqual(frame["maternal_risk_screening_level"].nunique(), 3)

    def test_06_preeclampsia_target_present(self):
        frame = pd.read_csv(DATA / "02_preeclampsia/platelet_preeclampsia_severity_study_174.csv")
        self.assertIn("preeclampsia_severe_features_label", frame)
        self.assertEqual(set(frame["preeclampsia_severe_features_label"].dropna().unique()), {0, 1})

    def test_07_anaemia_direct_hb_is_excluded_from_artifact(self):
        artifact = joblib.load(ART / "anaemia_cbc/model.joblib")
        self.assertIn("haemoglobin_g_dl", artifact["excluded_features"])
        self.assertNotIn("haemoglobin_g_dl", artifact["feature_columns"])

    def test_08_anc_leakage_columns_are_excluded(self):
        artifact = joblib.load(ART / "anc_attendance_support/model.joblib")
        for column in ["CASEID", "ANC_skilled", "Skilled_4_ANC", "Skilled_8_ANC", "V001", "V005", "Sampling_Weight"]:
            self.assertIn(column, artifact["leakage_removed"])
            self.assertNotIn(column, artifact["feature_columns"])

    def test_09_anc_uses_grouped_validation_protocol(self):
        artifact = joblib.load(ART / "anc_attendance_support/model.joblib")
        self.assertEqual(artifact["group_column"], "V001")
        self.assertIn("validation", artifact["selection_protocol"].lower())

    def test_10_overall_model_test_is_untouched_during_selection(self):
        meta = json.loads((EVAL / "overall_risk_metadata.json").read_text())
        self.assertIn("untouched test", meta["selection_protocol"].lower())

    def test_11_preeclampsia_validation_comparison_exists(self):
        meta = json.loads((EVAL / "preeclampsia_severity_metadata.json").read_text())
        self.assertGreaterEqual(len(meta["validation_comparison"]), 3)
        self.assertIn("test_metrics", meta)

    def test_12_anaemia_validation_comparison_exists(self):
        meta = json.loads((EVAL / "anaemia_cbc_metadata.json").read_text())
        self.assertGreaterEqual(len(meta["validation_comparison"]), 3)
        self.assertIn("repeated_cv_mean", meta)

    def test_13_anc_threshold_is_selected_before_test(self):
        meta = json.loads((EVAL / "anc_attendance_support_metadata.json").read_text())
        self.assertGreater(meta["threshold"], 0)
        self.assertLess(meta["threshold"], 1)
        self.assertIn("no test-set tuning", meta["selection_protocol"].lower())

    def test_14_all_model_metrics_are_valid_probabilities(self):
        ml = self.summary[self.summary["type"].astype(str).str.startswith("ML")]
        for column in ["accuracy", "balanced_accuracy", "macro_f1"]:
            values = pd.to_numeric(ml[column], errors="coerce").dropna()
            self.assertTrue(((values >= 0) & (values <= 1)).all(), column)

    def test_15_anc_pr_auc_and_recall_are_reported(self):
        row = self.summary[self.summary.module.eq("ANC attendance-support prediction")].iloc[0]
        self.assertGreater(float(row.pr_auc), .70)
        self.assertGreater(float(row.positive_recall), .70)

    def test_16_small_cardiac_study_is_marked_exploratory(self):
        row = self.summary[self.summary.module.str.contains("cardiac", case=False)].iloc[0]
        self.assertEqual(int(row.rows), 100)
        self.assertIn("exploratory", str(row.type).lower())
        artifact = joblib.load(ART / "hypertensive_cardiac_exploratory/model.joblib")
        self.assertIn("not deployed", artifact["notice"].lower())

    def test_17_rule_datasets_have_complete_row_coverage(self):
        rules = self.summary[self.summary.type.eq("Rule-based / hybrid")]
        self.assertEqual(len(rules), 5)
        self.assertTrue((pd.to_numeric(rules.coverage) == 1.0).all())
        self.assertTrue((pd.to_numeric(rules.missing_rows) == 0).all())

    def test_18_rule_results_are_not_labelled_clinical_accuracy(self):
        rules = self.summary[self.summary.type.eq("Rule-based / hybrid")]
        self.assertTrue(rules.notice.str.contains("not clinical accuracy", case=False).all())

    def test_19_model_artifacts_load(self):
        paths = [
            ART / "overall_risk/model.joblib",
            ART / "preeclampsia_severity/model.joblib",
            ART / "anaemia_cbc/model.joblib",
            ART / "anc_attendance_support/model.joblib",
            ART / "hypertensive_cardiac_exploratory/model.joblib",
        ]
        for path in paths:
            self.assertTrue(path.exists())
            self.assertIsInstance(joblib.load(path), dict)

    def test_20_source_files_have_no_all_empty_rows(self):
        for path in DATA.rglob("*.csv"):
            frame = pd.read_csv(path, low_memory=False)
            self.assertEqual(int(frame.isna().all(axis=1).sum()), 0, path.name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
