from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    brier_score_loss,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import RepeatedStratifiedKFold, StratifiedGroupKFold, StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBClassifier

RANDOM_STATE = 42


ANC_CATEGORICAL_COLUMNS = [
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
    "division_residence",
    "education_wealth",
]

ANC_ALWAYS_EXCLUDED = [
    "CASEID",
    "ANC_skilled",
    "Skilled_4_ANC",
    "Skilled_8_ANC",
    "V001",
    "V005",
    "Sampling_Weight",
]

CARDIAC_COMPACT_FEATURES = [
    "age_years",
    "parity_group",
    "body_surface_area_m2",
    "pulse_rate_bpm",
    "cardiac_index",
    "left_ventricular_mass_index",
    "interventricular_septal_thickness",
    "lv_posterior_wall_thickness",
    "ejection_fraction_percent",
    "fractional_shortening_percent",
    "e_a_ratio",
]

CARDIAC_EXCLUDED_DIRECT_OR_DERIVED_BP_FEATURES = [
    "record_id",
    "diagnosis_label",
    "systolic_bp_mmhg",
    "diastolic_bp_mmhg",
    "mean_arterial_pressure_mmhg",
    "cardiac_work_index",
]


@dataclass
class AncPrepared:
    X: pd.DataFrame
    y: np.ndarray
    groups: np.ndarray
    survey_weights: np.ndarray
    feature_columns: list[str]


def _jsonable(value: Any) -> Any:
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value


def engineer_anc_features(raw: pd.DataFrame, include_specialized_anc: bool) -> AncPrepared:
    required = {
        "Skilled_4_ANC",
        "V001",
        "Sampling_Weight",
        "Mothers_Edu",
        "Husband_Edu",
        "Newspaper",
        "Radio",
        "TV",
        "Internet_Use",
        "Media_Exposed",
        "Place_residence",
        "Wealth_index",
        "Number_children",
        "Birth_order",
        "Division",
        "Wanted_pregnancy",
        "Desire_child",
        "Sex_HH",
        "Family_size",
        "Employment",
        "BMI",
    }
    missing = sorted(required - set(raw.columns))
    if missing:
        raise ValueError(f"ANC data are missing required columns: {missing}")

    frame = raw.copy()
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

    # Positive class means inadequate (<4) skilled ANC attendance.
    y = (1 - pd.to_numeric(frame["Skilled_4_ANC"], errors="raise").astype(int)).to_numpy()
    groups = frame["V001"].to_numpy()
    survey_weights = pd.to_numeric(frame["Sampling_Weight"], errors="coerce").fillna(1.0).to_numpy()

    excluded = ANC_ALWAYS_EXCLUDED.copy()
    if not include_specialized_anc:
        excluded.append("Specialized_ANC")

    X = frame.drop(columns=[c for c in excluded if c in frame.columns]).copy()
    categorical = [c for c in ANC_CATEGORICAL_COLUMNS if c in X.columns]
    if include_specialized_anc and "Specialized_ANC" in X.columns:
        categorical = ["Specialized_ANC", *categorical]
    for column in categorical:
        X[column] = X[column].astype("object")

    return AncPrepared(
        X=X,
        y=y,
        groups=groups,
        survey_weights=survey_weights,
        feature_columns=X.columns.tolist(),
    )


def make_anc_preprocessor(X: pd.DataFrame, include_specialized_anc: bool) -> ColumnTransformer:
    categorical = [c for c in ANC_CATEGORICAL_COLUMNS if c in X.columns]
    if include_specialized_anc and "Specialized_ANC" in X.columns:
        categorical = ["Specialized_ANC", *categorical]
    numeric = [c for c in X.columns if c not in categorical]
    return ColumnTransformer(
        transformers=[
            (
                "numeric",
                Pipeline(
                    [
                        ("imputer", SimpleImputer(strategy="median")),
                        ("scaler", StandardScaler()),
                    ]
                ),
                numeric,
            ),
            (
                "categorical",
                Pipeline(
                    [
                        ("imputer", SimpleImputer(strategy="most_frequent")),
                        (
                            "onehot",
                            OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                        ),
                    ]
                ),
                categorical,
            ),
        ],
        remainder="drop",
    )


def make_anc_models(preprocessor: ColumnTransformer) -> dict[str, Pipeline]:
    return {
        "ridge_logistic": Pipeline(
            [
                ("preprocess", clone(preprocessor)),
                (
                    "model",
                    LogisticRegression(
                        C=0.4,
                        max_iter=5000,
                        solver="liblinear",
                        class_weight="balanced",
                        random_state=RANDOM_STATE,
                    ),
                ),
            ]
        ),
        "regularized_xgboost": Pipeline(
            [
                ("preprocess", clone(preprocessor)),
                (
                    "model",
                    XGBClassifier(
                        n_estimators=300,
                        max_depth=2,
                        learning_rate=0.025,
                        subsample=0.85,
                        colsample_bytree=0.85,
                        min_child_weight=7,
                        reg_lambda=8.0,
                        reg_alpha=0.3,
                        n_jobs=1,
                        random_state=RANDOM_STATE,
                        eval_metric="logloss",
                        tree_method="hist",
                    ),
                ),
            ]
        ),
    }


def fit_anc_models(
    X: pd.DataFrame,
    y: np.ndarray,
    survey_weights: np.ndarray,
    preprocessor: ColumnTransformer,
) -> dict[str, Pipeline]:
    fitted = make_anc_models(preprocessor)
    normalized_weights = survey_weights / max(float(np.mean(survey_weights)), 1e-12)
    for model in fitted.values():
        model.fit(X, y, model__sample_weight=normalized_weights)
    return fitted


def anc_inner_oof(
    X: pd.DataFrame,
    y: np.ndarray,
    groups: np.ndarray,
    survey_weights: np.ndarray,
    preprocessor: ColumnTransformer,
    seed: int,
) -> dict[str, np.ndarray]:
    cv = StratifiedGroupKFold(n_splits=3, shuffle=True, random_state=seed)
    output = {"ridge_logistic": np.zeros(len(y)), "regularized_xgboost": np.zeros(len(y))}
    for train_index, validation_index in cv.split(X, y, groups):
        fitted = fit_anc_models(
            X.iloc[train_index],
            y[train_index],
            survey_weights[train_index],
            preprocessor,
        )
        for name, model in fitted.items():
            output[name][validation_index] = model.predict_proba(X.iloc[validation_index])[:, 1]
    return output


def choose_anc_blend_and_threshold(oof: dict[str, np.ndarray], y: np.ndarray) -> dict[str, Any]:
    best: dict[str, Any] | None = None
    for xgb_weight in np.linspace(0.0, 1.0, 21):
        raw_probability = (
            xgb_weight * oof["regularized_xgboost"]
            + (1.0 - xgb_weight) * oof["ridge_logistic"]
        )
        calibrator = LogisticRegression(C=10.0, solver="lbfgs", max_iter=2000)
        calibrator.fit(raw_probability.reshape(-1, 1), y)
        calibrated = calibrator.predict_proba(raw_probability.reshape(-1, 1))[:, 1]
        pr_auc = average_precision_score(y, calibrated)
        roc_auc = roc_auc_score(y, calibrated)
        for threshold in np.linspace(0.30, 0.75, 91):
            prediction = (calibrated >= threshold).astype(int)
            macro_f1 = f1_score(y, prediction, average="macro", zero_division=0)
            balanced_accuracy = balanced_accuracy_score(y, prediction)
            # Macro-F1 dominates selection; PR-AUC and ROC-AUC retain ranking quality.
            objective = 0.60 * macro_f1 + 0.25 * pr_auc + 0.15 * roc_auc
            candidate = {
                "objective": float(objective),
                "xgboost_weight": float(xgb_weight),
                "ridge_logistic_weight": float(1.0 - xgb_weight),
                "threshold": float(threshold),
                "calibrator": calibrator,
                "macro_f1": float(macro_f1),
                "balanced_accuracy": float(balanced_accuracy),
                "pr_auc": float(pr_auc),
                "roc_auc": float(roc_auc),
            }
            if best is None or candidate["objective"] > best["objective"]:
                best = candidate
    if best is None:
        raise RuntimeError("Unable to select ANC ensemble configuration")
    return best


def binary_metrics(y: np.ndarray, probability: np.ndarray, threshold: float) -> dict[str, Any]:
    prediction = (probability >= threshold).astype(int)
    return {
        "accuracy": float(accuracy_score(y, prediction)),
        "balanced_accuracy": float(balanced_accuracy_score(y, prediction)),
        "macro_f1": float(f1_score(y, prediction, average="macro", zero_division=0)),
        "positive_precision": float(precision_score(y, prediction, zero_division=0)),
        "positive_recall": float(recall_score(y, prediction, zero_division=0)),
        "positive_f1": float(f1_score(y, prediction, zero_division=0)),
        "roc_auc": float(roc_auc_score(y, probability)),
        "pr_auc": float(average_precision_score(y, probability)),
        "brier_score": float(brier_score_loss(y, probability)),
        "confusion_matrix": confusion_matrix(y, prediction, labels=[0, 1]).tolist(),
        "classification_report": classification_report(
            y,
            prediction,
            labels=[0, 1],
            target_names=["adequate_4plus_anc", "inadequate_4plus_anc"],
            output_dict=True,
            zero_division=0,
        ),
    }


def evaluate_anc_nested_group_cv(
    prepared: AncPrepared,
    include_specialized_anc: bool,
) -> tuple[dict[str, Any], pd.DataFrame]:
    X, y, groups, weights = (
        prepared.X,
        prepared.y,
        prepared.groups,
        prepared.survey_weights,
    )
    preprocessor = make_anc_preprocessor(X, include_specialized_anc)
    outer = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE)
    pooled_y: list[int] = []
    pooled_probability: list[float] = []
    pooled_prediction: list[int] = []
    fold_rows: list[dict[str, Any]] = []

    for fold_number, (train_index, test_index) in enumerate(outer.split(X, y, groups), start=1):
        oof = anc_inner_oof(
            X.iloc[train_index],
            y[train_index],
            groups[train_index],
            weights[train_index],
            preprocessor,
            seed=RANDOM_STATE + 100 + fold_number,
        )
        selection = choose_anc_blend_and_threshold(oof, y[train_index])
        fitted = fit_anc_models(
            X.iloc[train_index],
            y[train_index],
            weights[train_index],
            preprocessor,
        )
        raw_test_probability = (
            selection["xgboost_weight"]
            * fitted["regularized_xgboost"].predict_proba(X.iloc[test_index])[:, 1]
            + selection["ridge_logistic_weight"]
            * fitted["ridge_logistic"].predict_proba(X.iloc[test_index])[:, 1]
        )
        calibrated_test_probability = selection["calibrator"].predict_proba(
            raw_test_probability.reshape(-1, 1)
        )[:, 1]
        test_prediction = (calibrated_test_probability >= selection["threshold"]).astype(int)
        fold_metrics = binary_metrics(y[test_index], calibrated_test_probability, selection["threshold"])
        fold_rows.append(
            {
                "fold": fold_number,
                "test_rows": int(len(test_index)),
                "test_clusters": int(pd.Series(groups[test_index]).nunique()),
                "xgboost_weight": selection["xgboost_weight"],
                "ridge_logistic_weight": selection["ridge_logistic_weight"],
                "threshold": selection["threshold"],
                **{k: v for k, v in fold_metrics.items() if not isinstance(v, (dict, list))},
            }
        )
        pooled_y.extend(y[test_index].tolist())
        pooled_probability.extend(calibrated_test_probability.tolist())
        pooled_prediction.extend(test_prediction.tolist())

    pooled_y_array = np.asarray(pooled_y)
    pooled_probability_array = np.asarray(pooled_probability)
    pooled_prediction_array = np.asarray(pooled_prediction)
    pooled = {
        "accuracy": float(accuracy_score(pooled_y_array, pooled_prediction_array)),
        "balanced_accuracy": float(
            balanced_accuracy_score(pooled_y_array, pooled_prediction_array)
        ),
        "macro_f1": float(
            f1_score(pooled_y_array, pooled_prediction_array, average="macro", zero_division=0)
        ),
        "positive_precision": float(
            precision_score(pooled_y_array, pooled_prediction_array, zero_division=0)
        ),
        "positive_recall": float(
            recall_score(pooled_y_array, pooled_prediction_array, zero_division=0)
        ),
        "positive_f1": float(
            f1_score(pooled_y_array, pooled_prediction_array, zero_division=0)
        ),
        "roc_auc": float(roc_auc_score(pooled_y_array, pooled_probability_array)),
        "pr_auc": float(average_precision_score(pooled_y_array, pooled_probability_array)),
        "brier_score": float(brier_score_loss(pooled_y_array, pooled_probability_array)),
        "confusion_matrix": confusion_matrix(
            pooled_y_array, pooled_prediction_array, labels=[0, 1]
        ).tolist(),
        "classification_report": classification_report(
            pooled_y_array,
            pooled_prediction_array,
            labels=[0, 1],
            target_names=["adequate_4plus_anc", "inadequate_4plus_anc"],
            output_dict=True,
            zero_division=0,
        ),
    }
    fold_frame = pd.DataFrame(fold_rows)
    summary = {
        "validation_design": (
            "Five-fold nested StratifiedGroupKFold using BDHS survey cluster V001; "
            "inner grouped out-of-fold predictions select blend and threshold."
        ),
        "pooled_outer_fold_metrics": pooled,
        "outer_fold_mean": {
            column: float(fold_frame[column].mean())
            for column in [
                "accuracy",
                "balanced_accuracy",
                "macro_f1",
                "positive_precision",
                "positive_recall",
                "positive_f1",
                "roc_auc",
                "pr_auc",
                "brier_score",
            ]
        },
        "outer_fold_std": {
            column: float(fold_frame[column].std(ddof=0))
            for column in [
                "accuracy",
                "balanced_accuracy",
                "macro_f1",
                "positive_precision",
                "positive_recall",
                "positive_f1",
                "roc_auc",
                "pr_auc",
                "brier_score",
            ]
        },
    }
    return summary, fold_frame


def train_final_anc_artifact(
    prepared: AncPrepared,
    include_specialized_anc: bool,
) -> tuple[dict[str, Any], dict[str, Any]]:
    preprocessor = make_anc_preprocessor(prepared.X, include_specialized_anc)
    oof = anc_inner_oof(
        prepared.X,
        prepared.y,
        prepared.groups,
        prepared.survey_weights,
        preprocessor,
        seed=999,
    )
    selection = choose_anc_blend_and_threshold(oof, prepared.y)
    fitted = fit_anc_models(
        prepared.X,
        prepared.y,
        prepared.survey_weights,
        preprocessor,
    )
    artifact = {
        "task": (
            "anc_post_first_contact_inadequate_4plus"
            if include_specialized_anc
            else "anc_baseline_inadequate_4plus"
        ),
        "models": fitted,
        "calibrator": selection["calibrator"],
        "xgboost_weight": selection["xgboost_weight"],
        "ridge_logistic_weight": selection["ridge_logistic_weight"],
        "threshold": selection["threshold"],
        "feature_columns": prepared.feature_columns,
        "positive_class": "inadequate_4plus_anc",
        "include_specialized_anc": include_specialized_anc,
        "feature_engineering_version": "ANC_FE_V2_2026_07",
        "target_definition": "1 when Skilled_4_ANC == 0; otherwise 0",
    }
    metadata = {
        "rows": int(len(prepared.X)),
        "features": prepared.feature_columns,
        "final_xgboost_weight": selection["xgboost_weight"],
        "final_ridge_logistic_weight": selection["ridge_logistic_weight"],
        "final_threshold": selection["threshold"],
        "full_data_grouped_oof_macro_f1": selection["macro_f1"],
        "full_data_grouped_oof_balanced_accuracy": selection["balanced_accuracy"],
        "full_data_grouped_oof_pr_auc": selection["pr_auc"],
        "full_data_grouped_oof_roc_auc": selection["roc_auc"],
        "leakage_exclusions": (
            ANC_ALWAYS_EXCLUDED
            if include_specialized_anc
            else [*ANC_ALWAYS_EXCLUDED, "Specialized_ANC"]
        ),
    }
    return artifact, metadata


def make_cardiac_pipeline(C: float = 0.1, k: int = 8) -> Pipeline:
    numeric = [c for c in CARDIAC_COMPACT_FEATURES if c != "parity_group"]
    preprocessor = ColumnTransformer(
        [
            (
                "numeric",
                Pipeline(
                    [
                        ("imputer", SimpleImputer(strategy="median")),
                        ("scaler", StandardScaler()),
                    ]
                ),
                numeric,
            ),
            (
                "categorical",
                OneHotEncoder(
                    handle_unknown="ignore", drop="if_binary", sparse_output=False
                ),
                ["parity_group"],
            ),
        ]
    )
    return Pipeline(
        [
            ("preprocess", preprocessor),
            ("select", SelectKBest(score_func=f_classif, k=k)),
            (
                "model",
                LogisticRegression(
                    C=C,
                    max_iter=3000,
                    solver="liblinear",
                    class_weight="balanced",
                    random_state=RANDOM_STATE,
                ),
            ),
        ]
    )


def evaluate_cardiac_nested_cv(df: pd.DataFrame) -> tuple[dict[str, Any], pd.DataFrame]:
    X = df[CARDIAC_COMPACT_FEATURES].copy()
    y = pd.to_numeric(df["hypertensive_pregnancy_label"], errors="raise").astype(int).to_numpy()
    outer = RepeatedStratifiedKFold(
        n_splits=5, n_repeats=5, random_state=RANDOM_STATE
    )
    Cs = [0.02, 0.05, 0.1, 0.2, 0.5]
    ks = [4, 6, 8]
    pooled_y: list[int] = []
    pooled_probability: list[float] = []
    pooled_prediction: list[int] = []
    rows: list[dict[str, Any]] = []

    for outer_fold, (train_index, test_index) in enumerate(outer.split(X, y), start=1):
        inner = StratifiedKFold(
            n_splits=4, shuffle=True, random_state=RANDOM_STATE + 100 + outer_fold
        )
        best_score = -np.inf
        best_C = 0.1
        best_k = 8
        for C in Cs:
            for k in ks:
                inner_scores: list[float] = []
                for inner_train, inner_validation in inner.split(
                    X.iloc[train_index], y[train_index]
                ):
                    absolute_train = train_index[inner_train]
                    absolute_validation = train_index[inner_validation]
                    candidate = make_cardiac_pipeline(C=C, k=k)
                    candidate.fit(X.iloc[absolute_train], y[absolute_train])
                    probability = candidate.predict_proba(X.iloc[absolute_validation])[:, 1]
                    inner_scores.append(
                        roc_auc_score(y[absolute_validation], probability)
                    )
                score = float(np.mean(inner_scores))
                if score > best_score:
                    best_score, best_C, best_k = score, C, k

        model = make_cardiac_pipeline(C=best_C, k=best_k)
        model.fit(X.iloc[train_index], y[train_index])
        probability = model.predict_proba(X.iloc[test_index])[:, 1]
        prediction = (probability >= 0.5).astype(int)
        metrics = binary_metrics(y[test_index], probability, threshold=0.5)
        rows.append(
            {
                "outer_fold": outer_fold,
                "test_rows": int(len(test_index)),
                "selected_C": best_C,
                "selected_k": best_k,
                "inner_mean_roc_auc": best_score,
                **{k: v for k, v in metrics.items() if not isinstance(v, (dict, list))},
            }
        )
        pooled_y.extend(y[test_index].tolist())
        pooled_probability.extend(probability.tolist())
        pooled_prediction.extend(prediction.tolist())

    pooled_y_array = np.asarray(pooled_y)
    pooled_probability_array = np.asarray(pooled_probability)
    pooled_prediction_array = np.asarray(pooled_prediction)
    fold_frame = pd.DataFrame(rows)
    pooled = {
        "accuracy": float(accuracy_score(pooled_y_array, pooled_prediction_array)),
        "balanced_accuracy": float(
            balanced_accuracy_score(pooled_y_array, pooled_prediction_array)
        ),
        "macro_f1": float(
            f1_score(pooled_y_array, pooled_prediction_array, average="macro", zero_division=0)
        ),
        "positive_precision": float(
            precision_score(pooled_y_array, pooled_prediction_array, zero_division=0)
        ),
        "positive_recall": float(
            recall_score(pooled_y_array, pooled_prediction_array, zero_division=0)
        ),
        "positive_f1": float(
            f1_score(pooled_y_array, pooled_prediction_array, zero_division=0)
        ),
        "roc_auc": float(roc_auc_score(pooled_y_array, pooled_probability_array)),
        "pr_auc": float(average_precision_score(pooled_y_array, pooled_probability_array)),
        "brier_score": float(brier_score_loss(pooled_y_array, pooled_probability_array)),
        "confusion_matrix": confusion_matrix(
            pooled_y_array, pooled_prediction_array, labels=[0, 1]
        ).tolist(),
    }
    summary = {
        "validation_design": (
            "Nested repeated stratified CV: 5 outer folds x 5 repeats; 4-fold inner "
            "selection of regularization C and SelectKBest k."
        ),
        "pooled_outer_predictions_metrics": pooled,
        "outer_fold_mean": {
            column: float(fold_frame[column].mean())
            for column in [
                "accuracy",
                "balanced_accuracy",
                "macro_f1",
                "positive_precision",
                "positive_recall",
                "positive_f1",
                "roc_auc",
                "pr_auc",
                "brier_score",
            ]
        },
        "outer_fold_std": {
            column: float(fold_frame[column].std(ddof=0))
            for column in [
                "accuracy",
                "balanced_accuracy",
                "macro_f1",
                "positive_precision",
                "positive_recall",
                "positive_f1",
                "roc_auc",
                "pr_auc",
                "brier_score",
            ]
        },
    }
    return summary, fold_frame


def run(anc_csv: Path, cardiac_csv: Path, output_root: Path) -> None:
    output_root.mkdir(parents=True, exist_ok=True)
    artifact_root = output_root / "artifacts"
    report_root = output_root / "reports"
    artifact_root.mkdir(exist_ok=True)
    report_root.mkdir(exist_ok=True)

    anc_raw = pd.read_csv(anc_csv, keep_default_na=False)
    cardiac_raw = pd.read_csv(cardiac_csv)

    baseline_prepared = engineer_anc_features(anc_raw, include_specialized_anc=False)
    post_contact_prepared = engineer_anc_features(
        anc_raw, include_specialized_anc=True
    )

    baseline_evaluation, baseline_folds = evaluate_anc_nested_group_cv(
        baseline_prepared, include_specialized_anc=False
    )
    post_contact_evaluation, post_contact_folds = evaluate_anc_nested_group_cv(
        post_contact_prepared, include_specialized_anc=True
    )
    cardiac_evaluation, cardiac_folds = evaluate_cardiac_nested_cv(cardiac_raw)

    baseline_artifact, baseline_training = train_final_anc_artifact(
        baseline_prepared, include_specialized_anc=False
    )
    post_contact_artifact, post_contact_training = train_final_anc_artifact(
        post_contact_prepared, include_specialized_anc=True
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

    directories = {
        "anc_baseline_early_screen": baseline_artifact,
        "anc_post_first_contact": post_contact_artifact,
        "hypertensive_cardiac_reduced_leakage": cardiac_artifact,
    }
    for directory_name, artifact in directories.items():
        directory = artifact_root / directory_name
        directory.mkdir(parents=True, exist_ok=True)
        joblib.dump(artifact, directory / "model.joblib")

    baseline_folds.to_csv(report_root / "anc_baseline_outer_fold_metrics.csv", index=False)
    post_contact_folds.to_csv(
        report_root / "anc_post_first_contact_outer_fold_metrics.csv", index=False
    )
    cardiac_folds.to_csv(report_root / "cardiac_nested_outer_fold_metrics.csv", index=False)

    metadata = {
        "anc_baseline_early_screen": {
            "source": str(anc_csv),
            "intended_use": "Before any ANC provider-contact information is available.",
            "evaluation": baseline_evaluation,
            "final_training": baseline_training,
            "limitation": (
                "Demographic and socioeconomic baseline factors alone have limited predictive "
                "signal. This is a prioritization model, not a certainty of future attendance."
            ),
        },
        "anc_post_first_contact": {
            "source": str(anc_csv),
            "intended_use": (
                "After first ANC contact, when Specialized_ANC is already known. It must not "
                "be used as a pre-contact baseline model."
            ),
            "evaluation": post_contact_evaluation,
            "final_training": post_contact_training,
            "limitation": (
                "Specialized_ANC is target-adjacent but not the final visit count; using it is "
                "valid only after first contact. ANC_skilled and final attendance targets remain excluded."
            ),
        },
        "hypertensive_cardiac_reduced_leakage": {
            "source": str(cardiac_csv),
            "rows": int(len(cardiac_raw)),
            "features": CARDIAC_COMPACT_FEATURES,
            "evaluation": cardiac_evaluation,
            "final_model": {
                "algorithm": "Regularized Logistic Regression",
                "C": 0.1,
                "SelectKBest_k": 8,
                "threshold": 0.5,
            },
            "excluded_direct_or_derived_bp_features": CARDIAC_EXCLUDED_DIRECT_OR_DERIVED_BP_FEATURES,
            "limitation": (
                "Only 100 records. This is a supplementary research pattern classifier. "
                "Blood-pressure triage must remain a separate clinical/rule-based workflow."
            ),
        },
    }
    (report_root / "updated_model_metadata.json").write_text(
        json.dumps(_jsonable(metadata), indent=2), encoding="utf-8"
    )

    comparison_rows = []
    for task_name, task_metadata in metadata.items():
        if task_name.startswith("anc_"):
            metrics = task_metadata["evaluation"]["pooled_outer_fold_metrics"]
        else:
            metrics = task_metadata["evaluation"]["pooled_outer_predictions_metrics"]
        comparison_rows.append(
            {
                "task": task_name,
                "validation": task_metadata["evaluation"]["validation_design"],
                "accuracy": metrics["accuracy"],
                "balanced_accuracy": metrics["balanced_accuracy"],
                "macro_f1": metrics["macro_f1"],
                "positive_precision": metrics["positive_precision"],
                "positive_recall": metrics["positive_recall"],
                "positive_f1": metrics["positive_f1"],
                "roc_auc": metrics["roc_auc"],
                "pr_auc": metrics["pr_auc"],
                "brier_score": metrics["brier_score"],
            }
        )
    pd.DataFrame(comparison_rows).to_csv(
        report_root / "updated_model_comparison.csv", index=False
    )

    leakage_audit = {
        "anc_direct_target_leakage_removed": [
            "ANC_skilled",
            "Skilled_4_ANC",
            "Skilled_8_ANC",
        ],
        "anc_identifier_and_design_fields_not_used_as_features": [
            "CASEID",
            "V001",
            "V005",
            "Sampling_Weight",
        ],
        "anc_group_split_field": "V001 survey cluster",
        "anc_specialized_anc_policy": (
            "Excluded from baseline model; allowed only in post-first-contact model."
        ),
        "cardiac_removed_to_reduce_tautology_and_overfitting": CARDIAC_EXCLUDED_DIRECT_OR_DERIVED_BP_FEATURES,
        "cardiac_model_complexity_control": [
            "Regularized logistic regression",
            "Univariate feature selection inside CV",
            "Nested repeated cross-validation",
            "No random forest/boosting champion on 100-row dataset",
        ],
    }
    (report_root / "leakage_and_overfitting_audit.json").write_text(
        json.dumps(leakage_audit, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--anc-csv", type=Path, required=True)
    parser.add_argument("--cardiac-csv", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    arguments = parser.parse_args()
    run(arguments.anc_csv, arguments.cardiac_csv, arguments.output_root)
