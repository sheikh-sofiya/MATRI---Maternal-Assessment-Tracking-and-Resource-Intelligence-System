from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import pandas as pd

from train_updated_models import (
    CARDIAC_COMPACT_FEATURES,
    CARDIAC_EXCLUDED_DIRECT_OR_DERIVED_BP_FEATURES,
    engineer_anc_features,
    make_cardiac_pipeline,
    train_final_anc_artifact,
)


def build(anc_csv: Path, cardiac_csv: Path, output_root: Path) -> None:
    anc_raw = pd.read_csv(anc_csv, keep_default_na=False)
    cardiac_raw = pd.read_csv(cardiac_csv)

    baseline = engineer_anc_features(anc_raw, include_specialized_anc=False)
    post_contact = engineer_anc_features(anc_raw, include_specialized_anc=True)

    baseline_artifact, baseline_meta = train_final_anc_artifact(
        baseline, include_specialized_anc=False
    )
    post_artifact, post_meta = train_final_anc_artifact(
        post_contact, include_specialized_anc=True
    )
    cardiac_artifact = {
        "task": "hypertensive_pregnancy_cardiac_reduced_leakage",
        "pipeline": make_cardiac_pipeline(C=0.1, k=8).fit(
            cardiac_raw[CARDIAC_COMPACT_FEATURES],
            cardiac_raw["hypertensive_pregnancy_label"].astype(int),
        ),
        "feature_columns": CARDIAC_COMPACT_FEATURES,
        "threshold": 0.5,
        "positive_class": "hypertensive_pregnancy_research_pattern",
        "excluded_direct_or_derived_bp_features": CARDIAC_EXCLUDED_DIRECT_OR_DERIVED_BP_FEATURES,
        "feature_engineering_version": "CARDIAC_REDUCED_LEAKAGE_V2_2026_07",
    }

    for name, artifact in {
        "anc_baseline_early_screen": baseline_artifact,
        "anc_post_first_contact": post_artifact,
        "hypertensive_cardiac_reduced_leakage": cardiac_artifact,
    }.items():
        directory = output_root / "artifacts" / name
        directory.mkdir(parents=True, exist_ok=True)
        joblib.dump(artifact, directory / "model.joblib")

    report_root = output_root / "reports"
    report_root.mkdir(parents=True, exist_ok=True)
    (report_root / "final_training_configuration.json").write_text(
        json.dumps(
            {
                "anc_baseline_early_screen": baseline_meta,
                "anc_post_first_contact": post_meta,
                "hypertensive_cardiac_reduced_leakage": {
                    "rows": len(cardiac_raw),
                    "algorithm": "Regularized Logistic Regression",
                    "C": 0.1,
                    "SelectKBest_k": 8,
                    "threshold": 0.5,
                    "features": CARDIAC_COMPACT_FEATURES,
                    "excluded_direct_or_derived_bp_features": CARDIAC_EXCLUDED_DIRECT_OR_DERIVED_BP_FEATURES,
                },
            },
            indent=2,
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--anc-csv", type=Path, required=True)
    parser.add_argument("--cardiac-csv", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    build(args.anc_csv, args.cardiac_csv, args.output_root)
    print("Artifacts created successfully.")
