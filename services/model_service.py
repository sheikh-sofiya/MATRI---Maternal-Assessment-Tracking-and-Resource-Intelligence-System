from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

PROJECT = Path(__file__).resolve().parents[1]
ARTIFACTS = PROJECT / "ml" / "final_artifacts"
EVALUATION = PROJECT / "ml" / "evaluation" / "final_model_and_rule_evaluation.csv"


@lru_cache(maxsize=16)
def load_joblib(path: str):
    return joblib.load(path)


def _probability_for_positive(probabilities: np.ndarray, classes: list[Any]) -> float:
    for i, cls in enumerate(classes):
        if str(cls).lower() in {"1", "true", "positive", "severe", "anaemia", "anemia"}:
            return float(probabilities[i])
    return float(probabilities[-1])


def predict_overall_risk(payload: dict[str, Any]) -> dict[str, Any]:
    required = ["age", "gestational_week", "systolic_bp", "diastolic_bp", "blood_glucose", "haemoglobin"]
    missing = [c for c in required if payload.get(c) is None]
    if missing:
        return {"status": "Insufficient Data", "missing": missing}
    artifact = load_joblib(str(ARTIFACTS / "overall_risk" / "model.joblib"))
    frame = pd.DataFrame([{
        "age": payload.get("age"),
        "gestational_week": payload.get("gestational_week"),
        "trimester": payload.get("trimester"),
        "bmi": payload.get("bmi"),
        "systolic_bp": payload.get("systolic_bp"),
        "diastolic_bp": payload.get("diastolic_bp"),
        "blood_glucose": payload.get("blood_glucose"),
        "haemoglobin": payload.get("haemoglobin"),
        "previous_pregnancy_oedema": payload.get("previous_pregnancy_oedema"),
        "previous_severe_abdominal_pain": payload.get("previous_severe_abdominal_pain"),
        "previous_vaginal_bleeding": payload.get("previous_vaginal_bleeding"),
        "previous_convulsions": payload.get("previous_convulsions"),
        "previous_hypertension": payload.get("previous_hypertension"),
        "multiple_birth_history": payload.get("multiple_birth_history"),
        "previous_caesarean": payload.get("previous_caesarean"),
        "anc_visits_previous_pregnancy": payload.get("anc_visits_previous_pregnancy"),
        "missed_anc_contacts_previous_pregnancy": payload.get("missed_anc_contacts_previous_pregnancy"),
    }])
    frame["pulse_pressure"] = frame["systolic_bp"] - frame["diastolic_bp"]
    frame["mean_arterial_pressure"] = (frame["systolic_bp"] + 2 * frame["diastolic_bp"]) / 3
    frame["shock_index_proxy"] = frame["age"] / frame["systolic_bp"].replace(0, np.nan)
    frame = frame.reindex(columns=artifact["feature_columns"])
    encoded = artifact["pipeline"].predict(frame)
    probabilities = artifact["pipeline"].predict_proba(frame)[0]
    label = str(artifact["label_encoder"].inverse_transform(np.asarray(encoded, dtype=int))[0])
    classes = [str(c) for c in artifact["label_encoder"].classes_]
    prob_map = {classes[i]: float(probabilities[i]) for i in range(len(classes))}
    return {
        "status": "OK",
        "label": label,
        "probability": float(max(probabilities)),
        "probabilities": prob_map,
        "model": f"{artifact['champion']} trained on {artifact['source_rows']:,} complete-case records",
        "screening_only": True,
    }


def predict_preeclampsia(payload: dict[str, Any]) -> dict[str, Any]:
    mapping = {
        "age_years": payload.get("age_years"),
        "parity_count": payload.get("parity_count"),
        "gestational_age_weeks": payload.get("gestational_age_weeks"),
        "ast_sgot_u_l": payload.get("ast_sgot_u_l"),
        "alt_sgpt_u_l": payload.get("alt_sgpt_u_l"),
        "bun_mg_dl": payload.get("bun_mg_dl"),
        "creatinine_mg_dl": payload.get("creatinine_mg_dl"),
        "platelet_count": payload.get("platelet_count"),
        "plateletcrit_percent": payload.get("plateletcrit_percent"),
        "mean_platelet_volume_fl": payload.get("mean_platelet_volume_fl"),
        "platelet_distribution_width": payload.get("platelet_distribution_width"),
        "platelet_large_cell_ratio_percent": payload.get("platelet_large_cell_ratio_percent"),
    }
    missing = [c for c, value in mapping.items() if value is None]
    if missing:
        return {"status": "Insufficient Data", "missing": missing}
    artifact = load_joblib(str(ARTIFACTS / "preeclampsia_severity" / "model.joblib"))
    frame = pd.DataFrame([mapping])
    frame["ast_alt_ratio"] = frame["ast_sgot_u_l"] / frame["alt_sgpt_u_l"].replace(0, np.nan)
    frame["bun_creatinine_ratio"] = frame["bun_mg_dl"] / frame["creatinine_mg_dl"].replace(0, np.nan)
    frame["platelet_mass_proxy"] = frame["platelet_count"] * frame["mean_platelet_volume_fl"]
    frame = frame.reindex(columns=artifact["feature_columns"])
    pred = int(artifact["pipeline"].predict(frame)[0])
    probs = artifact["pipeline"].predict_proba(frame)[0]
    positive = _probability_for_positive(probs, list(artifact["pipeline"].classes_))
    return {
        "status": "OK",
        "label": "Warning pattern detected — doctor review needed" if pred == 1 else "No severe-feature warning in available records",
        "probability": positive,
        "model": f"{artifact['champion']} platelet/liver/kidney screening model",
        "screening_only": True,
    }


def predict_anemia_pattern(payload: dict[str, Any]) -> dict[str, Any]:
    mapping = {
        "sex": "Female",
        "age_years": payload.get("age_years"),
        "rbc_count": payload.get("rbc_count"),
        "pcv_hct_percent": payload.get("pcv_hct_percent"),
        "mcv_fl": payload.get("mcv_fl"),
        "mch_pg": payload.get("mch_pg"),
        "mchc_g_dl": payload.get("mchc_g_dl"),
    }
    missing = [c for c, value in mapping.items() if value is None]
    if missing:
        return {"status": "Insufficient Data", "missing": missing}
    artifact = load_joblib(str(ARTIFACTS / "anaemia_cbc" / "model.joblib"))
    frame = pd.DataFrame([mapping])
    frame["mentzer_index"] = frame["mcv_fl"] / frame["rbc_count"].replace(0, np.nan)
    frame["hct_per_rbc"] = frame["pcv_hct_percent"] / frame["rbc_count"].replace(0, np.nan)
    frame["mch_mchc_ratio"] = frame["mch_pg"] / frame["mchc_g_dl"].replace(0, np.nan)
    frame = frame.reindex(columns=artifact["feature_columns"])
    pred = int(artifact["pipeline"].predict(frame)[0])
    probs = artifact["pipeline"].predict_proba(frame)[0]
    positive = _probability_for_positive(probs, list(artifact["pipeline"].classes_))
    return {
        "status": "OK",
        "label": "CBC pattern needs anaemia review" if pred == 1 else "No CBC warning pattern detected",
        "probability": positive,
        "model": f"{artifact['champion']} using CBC indices with haemoglobin excluded from prediction",
        "screening_only": True,
    }


def predict_anc_skip(payload: dict[str, Any]) -> dict[str, Any]:
    artifact = load_joblib(str(ARTIFACTS / "anc_attendance_support" / "model.joblib"))
    missing = [c for c in artifact["feature_columns"] if c not in payload]
    if missing:
        return {"status": "Insufficient Data", "missing": missing}
    frame = pd.DataFrame([{c: payload.get(c) for c in artifact["feature_columns"]}])
    for col in ["BMI", "Internet_Use"]:
        if col in frame:
            frame[col] = pd.to_numeric(frame[col].replace(["", " "], np.nan), errors="coerce")
    p_lr = artifact["models"]["regularized_logistic"].predict_proba(frame)[:, 1]
    p_xgb = artifact["models"]["xgboost_tuned"].predict_proba(frame)[:, 1]
    probability = float(artifact["logistic_weight"] * p_lr[0] + artifact["xgboost_weight"] * p_xgb[0])
    predicted = probability >= float(artifact["threshold"])
    return {
        "status": "OK",
        "label": "Higher chance of missing the recommended ANC schedule" if predicted else "Routine ANC reminder support is likely sufficient",
        "probability": probability,
        "threshold": float(artifact["threshold"]),
        "model": "Tuned XGBoost and regularized logistic ensemble",
        "screening_only": True,
    }


def predict_cardiac_pattern(payload: dict[str, Any]) -> dict[str, Any]:
    artifact = load_joblib(str(ARTIFACTS / "hypertensive_cardiac_exploratory" / "model.joblib"))
    missing = [c for c in artifact["feature_columns"] if payload.get(c) is None]
    if missing:
        return {"status": "Insufficient Data", "missing": missing}
    frame = pd.DataFrame([{c: payload.get(c) for c in artifact["feature_columns"]}])
    probability = float(artifact["pipeline"].predict_proba(frame)[:, 1][0])
    return {
        "status": "OK",
        "label": "Hypertensive cardiac pattern estimated" if probability >= .5 else "Control-like cardiac pattern estimated",
        "probability": probability,
        "model": "Regularized logistic regression with feature selection",
        "screening_only": True,
        "note": "Exploratory 100-row study; not used alone for escalation.",
    }


@lru_cache(maxsize=1)
def model_metrics() -> list[dict[str, Any]]:
    if not EVALUATION.exists():
        return []
    frame = pd.read_csv(EVALUATION)
    return frame.where(pd.notna(frame), None).to_dict("records")
