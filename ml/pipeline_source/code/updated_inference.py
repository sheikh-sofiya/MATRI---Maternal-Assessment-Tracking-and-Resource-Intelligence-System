from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

ANC_RAW_INPUT_COLUMNS = [
    "Age_gap_in_year",
    "Division",
    "Place_residence",
    "Religion",
    "Mothers_Edu",
    "Birth_order",
    "Wealth_index",
    "BMI",
    "Media_Exposed",
    "Employment",
    "Internet_Use",
    "Migration",
    "Wanted_pregnancy",
    "Number_children",
    "Sex_HH",
    "Family_size",
    "Age_gap",
    "Mothers_age_last_birth",
    "marital_Status",
    "Husbands_occupation",
    "Husband_Edu",
    "Desire_child",
    "Newspaper",
    "Radio",
    "TV",
]


@lru_cache(maxsize=3)
def _load_artifact(name: str) -> dict[str, Any]:
    path = ROOT / "ml_models" / name / "model.joblib"
    if not path.exists():
        raise FileNotFoundError(f"Model artifact not found: {path}")
    return joblib.load(path)


def _engineer_anc_input(payload: dict[str, Any], include_specialized_anc: bool) -> pd.DataFrame:
    required = ANC_RAW_INPUT_COLUMNS.copy()
    if include_specialized_anc:
        required.append("Specialized_ANC")
    missing = [c for c in required if c not in payload]
    if missing:
        raise ValueError(f"Missing ANC input fields: {missing}")

    frame = pd.DataFrame([{column: payload.get(column) for column in required}])
    for column in ["BMI", "Internet_Use"]:
        frame[column] = frame[column].replace(["", " "], np.nan)

    frame["education_gap"] = frame["Mothers_Edu"] - frame["Husband_Edu"]
    frame["education_max"] = frame[["Mothers_Edu", "Husband_Edu"]].max(axis=1)
    frame["education_min"] = frame[["Mothers_Edu", "Husband_Edu"]].min(axis=1)
    internet_numeric = pd.to_numeric(frame["Internet_Use"], errors="coerce").fillna(0)
    frame["media_channel_count"] = frame[["Newspaper", "Radio", "TV"]].sum(axis=1) + internet_numeric
    frame["low_information_access"] = (
        (frame["Media_Exposed"] == 0) & (frame["Place_residence"] == 0)
    ).astype(int)
    frame["socioeconomic_vulnerability"] = (
        (frame["Wealth_index"] == 0).astype(int)
        + (frame["Mothers_Edu"] <= 1).astype(int)
        + (frame["Place_residence"] == 0).astype(int)
        + (frame["Media_Exposed"] == 0).astype(int)
    )
    frame["children_birth_order_gap"] = frame["Number_children"] - frame["Birth_order"]
    frame["division_residence"] = frame["Division"].astype(str) + "_" + frame["Place_residence"].astype(str)
    frame["education_wealth"] = frame["Mothers_Edu"].astype(str) + "_" + frame["Wealth_index"].astype(str)
    frame["pregnancy_support_score"] = frame["Wanted_pregnancy"] + frame["Desire_child"]
    frame["digital_media_access"] = internet_numeric + frame["TV"]
    frame["household_vulnerability"] = (
        (frame["Sex_HH"] == 0).astype(int)
        + (frame["Family_size"] == 1).astype(int)
        + (frame["Employment"] == 0).astype(int)
    )
    return frame


def _predict_anc(payload: dict[str, Any], artifact_name: str) -> dict[str, Any]:
    artifact = _load_artifact(artifact_name)
    include_specialized = bool(artifact["include_specialized_anc"])
    frame = _engineer_anc_input(payload, include_specialized_anc=include_specialized)
    frame = frame.reindex(columns=artifact["feature_columns"])

    logistic_probability = artifact["models"]["ridge_logistic"].predict_proba(frame)[:, 1]
    xgboost_probability = artifact["models"]["regularized_xgboost"].predict_proba(frame)[:, 1]
    raw_probability = (
        artifact["ridge_logistic_weight"] * logistic_probability
        + artifact["xgboost_weight"] * xgboost_probability
    )
    calibrated_probability = artifact["calibrator"].predict_proba(
        raw_probability.reshape(-1, 1)
    )[:, 1]
    probability = float(calibrated_probability[0])
    threshold = float(artifact["threshold"])
    prediction = int(probability >= threshold)
    return {
        "task": artifact["task"],
        "prediction": prediction,
        "prediction_label": (
            "inadequate_4plus_anc_risk" if prediction == 1 else "adequate_4plus_anc_likely"
        ),
        "probability_inadequate_4plus_anc": probability,
        "decision_threshold": threshold,
        "model_stage": "post_first_contact" if include_specialized else "baseline_early_screen",
    }


def predict_anc_baseline(payload: dict[str, Any]) -> dict[str, Any]:
    """Use before Specialized_ANC is known."""
    return _predict_anc(payload, "anc_baseline_early_screen")


def predict_anc_post_first_contact(payload: dict[str, Any]) -> dict[str, Any]:
    """Use only after Specialized_ANC is known from the first ANC contact."""
    return _predict_anc(payload, "anc_post_first_contact")


def predict_hypertensive_cardiac_pattern(payload: dict[str, Any]) -> dict[str, Any]:
    artifact = _load_artifact("hypertensive_cardiac_reduced_leakage")
    missing = [c for c in artifact["feature_columns"] if c not in payload]
    if missing:
        raise ValueError(f"Missing cardiac input fields: {missing}")
    frame = pd.DataFrame([{c: payload[c] for c in artifact["feature_columns"]}])
    probability = float(artifact["pipeline"].predict_proba(frame)[:, 1][0])
    threshold = float(artifact["threshold"])
    prediction = int(probability >= threshold)
    return {
        "task": artifact["task"],
        "prediction": prediction,
        "prediction_label": (
            "hypertensive_cardiac_pattern" if prediction == 1 else "control_like_cardiac_pattern"
        ),
        "probability_hypertensive_pattern": probability,
        "decision_threshold": threshold,
        "important_note": (
            "Supplementary research output only; blood-pressure triage remains a separate rule/clinical workflow."
        ),
    }
