from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from train_realistic_pipelines import (
    anc_features,
    anemia_features,
    cardiac_features,
    platelet_features,
    risk_features,
)

ENGINEERS = {
    "overall_risk_uci": risk_features,
    "anc_inadequate_4plus_bdhs": anc_features,
    "hypertensive_pregnancy_cardiac": cardiac_features,
    "preeclampsia_severe_features_platelet": platelet_features,
    "anemia_cbc_exploratory": anemia_features,
}


def predict(task_artifact_dir: str | Path, record: dict[str, Any]) -> dict[str, Any]:
    artifact_path = Path(task_artifact_dir) / "champion_pipeline.joblib"
    artifact = joblib.load(artifact_path)
    task = artifact["task"]
    engineer = ENGINEERS[task]
    frame = engineer(pd.DataFrame([record]))
    missing = [c for c in artifact["feature_columns"] if c not in frame.columns]
    if missing:
        raise ValueError(f"Missing required features after engineering: {missing}")
    X = frame[artifact["feature_columns"]]
    encoded = artifact["pipeline"].predict(X)
    probabilities = artifact["pipeline"].predict_proba(X)[0]
    label = artifact["label_encoder"].inverse_transform(np.asarray(encoded, dtype=int))[0]
    classes = [str(x) for x in artifact["label_encoder"].classes_]
    return {
        "task": task,
        "prediction": str(label),
        "probabilities": {name: float(probabilities[i]) for i, name in enumerate(classes)},
        "screening_only": True,
    }
