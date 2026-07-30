from __future__ import annotations

import argparse
import json
import math
import time
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import joblib
import numpy as np
import pandas as pd
from catboost import CatBoostClassifier
from lightgbm import LGBMClassifier
from sklearn.base import BaseEstimator, ClassifierMixin, clone
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import ExtraTreesClassifier, HistGradientBoostingClassifier, RandomForestClassifier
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
    log_loss,
    precision_recall_fscore_support,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import RandomizedSearchCV, StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder, OneHotEncoder, StandardScaler, label_binarize
from sklearn.svm import SVC
from sklearn.utils.class_weight import compute_sample_weight
from xgboost import XGBClassifier

warnings.filterwarnings("ignore", category=UserWarning)
RANDOM_STATE = 42




class SklearnCatBoostClassifier(ClassifierMixin, BaseEstimator):
    """Small sklearn-compatible wrapper for CatBoost on newer sklearn releases."""

    def __init__(
        self,
        loss_function: str = "Logloss",
        iterations: int = 250,
        depth: int = 6,
        learning_rate: float = 0.05,
        l2_leaf_reg: float = 5.0,
        random_strength: float = 1.0,
        random_seed: int = RANDOM_STATE,
        verbose: bool = False,
        allow_writing_files: bool = False,
        thread_count: int = 1,
    ):
        self.loss_function = loss_function
        self.iterations = iterations
        self.depth = depth
        self.learning_rate = learning_rate
        self.l2_leaf_reg = l2_leaf_reg
        self.random_strength = random_strength
        self.random_seed = random_seed
        self.verbose = verbose
        self.allow_writing_files = allow_writing_files
        self.thread_count = thread_count

    def fit(self, X, y, sample_weight=None):
        self.model_ = CatBoostClassifier(
            loss_function=self.loss_function,
            iterations=self.iterations,
            depth=self.depth,
            learning_rate=self.learning_rate,
            l2_leaf_reg=self.l2_leaf_reg,
            random_strength=self.random_strength,
            random_seed=self.random_seed,
            verbose=self.verbose,
            allow_writing_files=self.allow_writing_files,
            thread_count=self.thread_count,
        )
        self.model_.fit(X, y, sample_weight=sample_weight)
        self.classes_ = np.asarray(self.model_.classes_)
        self.n_features_in_ = X.shape[1]
        return self

    def predict(self, X):
        return np.asarray(self.model_.predict(X)).reshape(-1).astype(int)

    def predict_proba(self, X):
        return np.asarray(self.model_.predict_proba(X))


@dataclass
class TaskSpec:
    name: str
    relative_path: str
    target: str
    id_or_leakage_columns: list[str]
    engineer: Callable[[pd.DataFrame], pd.DataFrame]
    primary_scoring: str
    positive_label: Any | None = None
    sample_weight_column: str | None = None
    data_class: str = "REAL_REFERENCE"
    limitation: str = ""


def risk_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["pulse_pressure_mmhg"] = out["systolic_bp_mmhg"] - out["diastolic_bp_mmhg"]
    out["mean_arterial_pressure_mmhg"] = (out["systolic_bp_mmhg"] + 2 * out["diastolic_bp_mmhg"]) / 3
    out["body_temperature_c"] = (out["body_temperature_f"] - 32) * 5 / 9
    out["shock_index"] = out["heart_rate_bpm"] / out["systolic_bp_mmhg"].replace(0, np.nan)
    return out


def anc_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    edu_rank = {"No education": 0, "Primary": 1, "Secondary": 2, "Higher": 3}
    out["mother_education_rank"] = out["mother_education"].map(edu_rank)
    out["husband_education_rank"] = out["husband_education"].map(edu_rank)
    out["education_gap"] = out["mother_education_rank"] - out["husband_education_rank"]
    out["rural_low_wealth_interaction"] = (
        (out["residence"] == "Rural") & (out["wealth_category"] == "Poor")
    ).astype(int)
    out["low_information_access"] = (
        (out["media_exposure"] == "No") & (out["residence"] == "Rural")
    ).astype(int)
    return out


def cardiac_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["pulse_pressure_mmhg"] = out["systolic_bp_mmhg"] - out["diastolic_bp_mmhg"]
    out["shock_index"] = out["pulse_rate_bpm"] / out["systolic_bp_mmhg"].replace(0, np.nan)
    out["relative_wall_thickness"] = (
        2 * out["lv_posterior_wall_thickness"] / np.sqrt(out["left_ventricular_mass_index"].clip(lower=1))
    )
    out["diastolic_filling_gap"] = out["mitral_e_wave"] - out["mitral_a_wave"]
    return out


def platelet_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["ast_alt_ratio"] = out["ast_sgot_u_l"] / out["alt_sgpt_u_l"].replace(0, np.nan)
    out["bun_creatinine_ratio"] = out["bun_mg_dl"] / out["serum_creatinine_mg_dl"].replace(0, np.nan)
    out["platelet_mass_proxy"] = out["platelet_count_10e9_l"] * out["mean_platelet_volume_fl"]
    out["platelet_size_dispersion"] = out["platelet_distribution_width"] * out["platelet_large_cell_ratio_percent"]
    return out


def anemia_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["mentzer_index"] = out["mcv_fl"] / out["rbc_count_10e12_l"].replace(0, np.nan)
    out["hct_per_rbc"] = out["haematocrit_percent"] / out["rbc_count_10e12_l"].replace(0, np.nan)
    out["mch_mchc_ratio"] = out["mch_pg"] / out["mchc_g_dl"].replace(0, np.nan)
    return out


def model_candidates(n_classes: int) -> dict[str, tuple[Any, dict[str, list[Any]]]]:
    multiclass = n_classes > 2
    xgb_objective = "multi:softprob" if multiclass else "binary:logistic"
    xgb_metric = "mlogloss" if multiclass else "logloss"
    candidates: dict[str, tuple[Any, dict[str, list[Any]]]] = {
        "LogisticRegression": (
            LogisticRegression(max_iter=5000, solver="lbfgs", random_state=RANDOM_STATE),
            {"model__C": [0.05, 0.1, 0.5, 1.0, 2.0, 5.0]},
        ),
        "SVM_RBF": (
            SVC(probability=True, random_state=RANDOM_STATE),
            {"model__C": [0.5, 1.0, 2.0, 5.0, 10.0], "model__gamma": ["scale", 0.01, 0.05, 0.1]},
        ),
        "RandomForest": (
            RandomForestClassifier(random_state=RANDOM_STATE, n_jobs=1),
            {
                "model__n_estimators": [200, 350, 500],
                "model__max_depth": [5, 8, 12, None],
                "model__min_samples_leaf": [1, 2, 4, 8],
                "model__max_features": ["sqrt", 0.7, 1.0],
            },
        ),
        "ExtraTrees": (
            ExtraTreesClassifier(random_state=RANDOM_STATE, n_jobs=1),
            {
                "model__n_estimators": [200, 350, 500],
                "model__max_depth": [5, 8, 12, None],
                "model__min_samples_leaf": [1, 2, 4, 8],
                "model__max_features": ["sqrt", 0.7, 1.0],
            },
        ),
        "HistGradientBoosting": (
            HistGradientBoostingClassifier(random_state=RANDOM_STATE),
            {
                "model__learning_rate": [0.03, 0.06, 0.1],
                "model__max_iter": [120, 200, 300],
                "model__max_leaf_nodes": [7, 15, 31],
                "model__min_samples_leaf": [10, 20, 30],
                "model__l2_regularization": [0.0, 1.0, 5.0],
            },
        ),
        "XGBoost": (
            XGBClassifier(
                objective=xgb_objective,
                eval_metric=xgb_metric,
                random_state=RANDOM_STATE,
                n_jobs=1,
                tree_method="hist",
            ),
            {
                "model__n_estimators": [120, 220, 350],
                "model__max_depth": [2, 3, 4, 6],
                "model__learning_rate": [0.02, 0.05, 0.1],
                "model__subsample": [0.75, 0.9, 1.0],
                "model__colsample_bytree": [0.75, 0.9, 1.0],
                "model__min_child_weight": [1, 3, 6],
                "model__reg_lambda": [1.0, 3.0, 8.0],
            },
        ),
        "LightGBM": (
            LGBMClassifier(
                objective="multiclass" if multiclass else "binary",
                random_state=RANDOM_STATE,
                n_jobs=1,
                verbosity=-1,
            ),
            {
                "model__n_estimators": [120, 220, 350],
                "model__num_leaves": [7, 15, 31],
                "model__max_depth": [-1, 4, 7, 10],
                "model__learning_rate": [0.02, 0.05, 0.1],
                "model__min_child_samples": [10, 20, 35],
                "model__subsample": [0.8, 1.0],
                "model__colsample_bytree": [0.8, 1.0],
                "model__reg_lambda": [0.0, 2.0, 6.0],
            },
        ),
        "CatBoost": (
            SklearnCatBoostClassifier(
                loss_function="MultiClass" if multiclass else "Logloss",
                random_seed=RANDOM_STATE,
                verbose=False,
                allow_writing_files=False,
                thread_count=1,
            ),
            {
                "model__iterations": [150, 250, 400],
                "model__depth": [3, 4, 6, 8],
                "model__learning_rate": [0.02, 0.05, 0.1],
                "model__l2_leaf_reg": [2, 5, 10],
                "model__random_strength": [0.5, 1.0, 2.0],
            },
        ),
    }
    return candidates


def make_preprocessor(X: pd.DataFrame) -> ColumnTransformer:
    numeric_cols = X.select_dtypes(include=[np.number, "bool"]).columns.tolist()
    categorical_cols = [c for c in X.columns if c not in numeric_cols]
    numeric_pipe = Pipeline(
        [("imputer", SimpleImputer(strategy="median")), ("scaler", StandardScaler())]
    )
    categorical_pipe = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )
    return ColumnTransformer(
        [("num", numeric_pipe, numeric_cols), ("cat", categorical_pipe, categorical_cols)],
        remainder="drop",
    )


def feature_signature(X: pd.DataFrame) -> np.ndarray:
    normalized = X.copy()
    for c in normalized.columns:
        normalized[c] = normalized[c].astype(str).fillna("<NA>")
    return pd.util.hash_pandas_object(normalized, index=False).astype(str).to_numpy()


def evaluate(y_true: np.ndarray, y_pred: np.ndarray, proba: np.ndarray, class_names: list[str]) -> dict[str, Any]:
    n_classes = len(class_names)
    result: dict[str, Any] = {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
        "macro_f1": float(f1_score(y_true, y_pred, average="macro", zero_division=0)),
        "weighted_f1": float(f1_score(y_true, y_pred, average="weighted", zero_division=0)),
        "macro_recall": float(recall_score(y_true, y_pred, average="macro", zero_division=0)),
        "log_loss": float(log_loss(y_true, proba, labels=np.arange(n_classes))),
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=np.arange(n_classes)).tolist(),
        "classification_report": classification_report(
            y_true,
            y_pred,
            labels=np.arange(n_classes),
            target_names=class_names,
            output_dict=True,
            zero_division=0,
        ),
    }
    if n_classes == 2:
        result.update(
            {
                "precision_positive": float(precision_score(y_true, y_pred, zero_division=0)),
                "recall_positive": float(recall_score(y_true, y_pred, zero_division=0)),
                "f1_positive": float(f1_score(y_true, y_pred, zero_division=0)),
                "roc_auc": float(roc_auc_score(y_true, proba[:, 1])),
                "pr_auc": float(average_precision_score(y_true, proba[:, 1])),
                "brier_score": float(brier_score_loss(y_true, proba[:, 1])),
            }
        )
    else:
        y_bin = label_binarize(y_true, classes=np.arange(n_classes))
        result["roc_auc_macro_ovr"] = float(roc_auc_score(y_bin, proba, average="macro", multi_class="ovr"))
        result["pr_auc_macro"] = float(average_precision_score(y_bin, proba, average="macro"))
    return result


def flatten_metrics(task: TaskSpec, model_name: str, cv_score: float, metrics: dict[str, Any], fit_seconds: float, params: dict[str, Any]) -> dict[str, Any]:
    row = {
        "task": task.name,
        "data_class": task.data_class,
        "model": model_name,
        "cv_primary_score": cv_score,
        "fit_seconds": fit_seconds,
        "best_params": json.dumps(params, sort_keys=True),
        "accuracy": metrics.get("accuracy"),
        "balanced_accuracy": metrics.get("balanced_accuracy"),
        "macro_f1": metrics.get("macro_f1"),
        "weighted_f1": metrics.get("weighted_f1"),
        "macro_recall": metrics.get("macro_recall"),
        "roc_auc": metrics.get("roc_auc", metrics.get("roc_auc_macro_ovr")),
        "pr_auc": metrics.get("pr_auc", metrics.get("pr_auc_macro")),
        "precision_positive": metrics.get("precision_positive"),
        "recall_positive": metrics.get("recall_positive"),
        "f1_positive": metrics.get("f1_positive"),
        "log_loss": metrics.get("log_loss"),
        "brier_score": metrics.get("brier_score"),
        "limitation": task.limitation,
    }
    return row


def fit_task(task: TaskSpec, package_root: Path, output_root: Path, n_iter: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    source = package_root / task.relative_path
    df = pd.read_csv(source)
    df = task.engineer(df)
    y_raw = df[task.target]
    drop_cols = set(task.id_or_leakage_columns + [task.target])
    X = df[[c for c in df.columns if c not in drop_cols]].copy()

    label_encoder = LabelEncoder()
    y = label_encoder.fit_transform(y_raw.astype(str) if y_raw.dtype == object else y_raw)
    class_names = [str(c) for c in label_encoder.classes_]
    groups = feature_signature(X)

    outer = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE)
    train_idx, test_idx = next(outer.split(X, y, groups))
    X_train, X_test = X.iloc[train_idx].copy(), X.iloc[test_idx].copy()
    y_train, y_test = y[train_idx], y[test_idx]
    groups_train = groups[train_idx]

    weights = compute_sample_weight(class_weight="balanced", y=y_train)
    if task.sample_weight_column:
        survey_weights = pd.to_numeric(df.iloc[train_idx][task.sample_weight_column], errors="coerce").fillna(1.0).to_numpy()
        survey_weights = survey_weights / np.mean(survey_weights)
        weights = weights * survey_weights

    preprocessor = make_preprocessor(X_train)
    inner = StratifiedGroupKFold(n_splits=3, shuffle=True, random_state=RANDOM_STATE + 1)
    split_iter = list(inner.split(X_train, y_train, groups_train))

    comparisons: list[dict[str, Any]] = []
    fitted: dict[str, Any] = {}
    task_dir = output_root / "artifacts" / task.name
    task_dir.mkdir(parents=True, exist_ok=True)

    candidate_map = model_candidates(len(class_names))
    if task.name == "anc_inadequate_4plus_bdhs":
        candidate_map.pop("SVM_RBF", None)
    for model_name, (estimator, params) in candidate_map.items():
        pipe = Pipeline([("preprocess", clone(preprocessor)), ("model", estimator)])
        total_combinations = int(np.prod([len(v) for v in params.values()]))
        search = RandomizedSearchCV(
            estimator=pipe,
            param_distributions=params,
            n_iter=min(n_iter, total_combinations),
            scoring=task.primary_scoring,
            cv=split_iter,
            refit=True,
            random_state=RANDOM_STATE,
            n_jobs=-1,
            error_score="raise",
            return_train_score=True,
        )
        start = time.perf_counter()
        search.fit(X_train, y_train, model__sample_weight=weights)
        elapsed = time.perf_counter() - start
        pred = search.best_estimator_.predict(X_test)
        proba = search.best_estimator_.predict_proba(X_test)
        metrics = evaluate(y_test, pred, proba, class_names)
        row = flatten_metrics(task, model_name, float(search.best_score_), metrics, elapsed, search.best_params_)
        comparisons.append(row)
        fitted[model_name] = {
            "estimator": search.best_estimator_,
            "cv_score": float(search.best_score_),
            "metrics": metrics,
            "params": search.best_params_,
        }
        print(f"[{task.name}] {model_name}: CV={search.best_score_:.4f}, test macro-F1={metrics['macro_f1']:.4f}", flush=True)

    pd.DataFrame(comparisons).to_csv(task_dir / "model_comparison.csv", index=False)
    champion_name = max(fitted, key=lambda name: fitted[name]["cv_score"])
    champion = fitted[champion_name]
    artifact = {
        "pipeline": champion["estimator"],
        "label_encoder": label_encoder,
        "feature_columns": X.columns.tolist(),
        "target": task.target,
        "task": task.name,
        "data_class": task.data_class,
        "leakage_exclusions": task.id_or_leakage_columns,
    }
    joblib.dump(artifact, task_dir / "champion_pipeline.joblib")

    metadata = {
        "task": task.name,
        "source_file": str(source),
        "data_class": task.data_class,
        "rows": int(len(df)),
        "features": X.columns.tolist(),
        "target": task.target,
        "class_names": class_names,
        "class_distribution": pd.Series(y_raw).value_counts(dropna=False).to_dict(),
        "unique_feature_profiles": int(pd.Series(groups).nunique()),
        "duplicate_profile_rows": int(pd.Series(groups).duplicated(keep=False).sum()),
        "split_strategy": "StratifiedGroupKFold; identical feature profiles kept in one fold",
        "train_rows": int(len(train_idx)),
        "test_rows": int(len(test_idx)),
        "primary_scoring": task.primary_scoring,
        "champion_model": champion_name,
        "champion_cv_score": champion["cv_score"],
        "champion_test_metrics": champion["metrics"],
        "champion_params": champion["params"],
        "leakage_exclusions": task.id_or_leakage_columns,
        "limitation": task.limitation,
    }
    (task_dir / "metadata.json").write_text(json.dumps(metadata, indent=2, default=str), encoding="utf-8")
    return comparisons, metadata


# --------------------------- Rule engines ---------------------------

def nutrition_rule_engine(row: pd.Series) -> dict[str, Any]:
    hb = float(row["haemoglobin_g_dl"])
    bmi = float(row["bmi"])
    ferritin = float(row["serum_ferritin_ng_ml"])
    week = float(row["gestational_week"])
    diversity = int(row["diet_diversity_score_1_to_5"])
    wealth = str(row["wealth_index"]).lower()
    calcium_adherence = float(row["calcium_adherence_ratio"])

    if hb < 7:
        anemia = "Severe"
        iron = "Urgent Clinical Review"
    elif hb < 10:
        anemia = "Moderate"
        iron = "High Priority"
    elif hb < 11:
        anemia = "Mild"
        iron = "Support Required"
    else:
        anemia = "Not Anaemic"
        iron = "Routine Prevention"

    if week < 14:
        calcium = "Not Yet Due"
    elif calcium_adherence > 0.8:
        calcium = "Continue as Scheduled"
    else:
        calcium = "Continue and Improve Adherence"

    if diversity <= 2 or bmi < 18.5:
        protein_risk = "High"
    elif diversity == 3 or bmi < 20:
        protein_risk = "Moderate"
    else:
        protein_risk = "Low"

    affordability_risk = wealth in {"poorest", "poorer"}
    if affordability_risk:
        kit = "High" if (hb < 10 or bmi < 18.5) else "Moderate"
    else:
        kit = "Moderate" if bmi < 20 else "Low"

    referral = int(hb < 7 or bmi < 16)
    focuses: list[str] = []
    reasons: list[str] = []
    if hb < 11 or ferritin < 15:
        focuses.append("iron_folate_vitamin_c")
        reasons.append(f"haemoglobin {hb:.1f} g/dL" if hb < 11 else f"ferritin {ferritin:.1f} ng/mL")
    if protein_risk != "Low":
        focuses.append("protein_energy")
    if calcium == "Continue and Improve Adherence":
        focuses.append("calcium_adherence")
    if not focuses:
        focuses = ["balanced_pregnancy_diet"]
        reasons.append("routine balanced pregnancy nutrition")
    return {
        "anemia_screening_level": anemia,
        "iron_support_priority": iron,
        "calcium_supplementation_status": calcium,
        "protein_energy_risk": protein_risk,
        "nutrition_kit_priority": kit,
        "clinical_referral_required": referral,
        "recommended_nutrient_focus": "|".join(focuses),
        "recommendation_reason": "; ".join(reasons),
        "rule_version": "NUTRITION_RULES_2026_01",
    }


def scheme_rule_engine(row: pd.Series) -> dict[str, Any]:
    order = int(row["current_pregnancy_order"])
    if order == 1:
        pmmvy = "Potentially Eligible - Verification Required"
    elif order == 2:
        pmmvy = "Second Child Branch - Verification Required"
    else:
        pmmvy = "Not Eligible Under Base Child-Order Rule"
    jsy = (
        "Potentially Eligible - State Rule Verification Required"
        if int(row["institutional_delivery_planned"]) == 1
        else "Institutional Delivery Plan Required"
    )
    public = int(row["public_health_facility_planned"]) == 1
    trimester = str(row["trimester"])
    if trimester == "UNKNOWN":
        pmsma = "Gestational Age Verification Required"
    elif trimester == "First":
        pmsma = "Not Yet Due"
    else:
        pmsma = "Due Now"
    return {
        "pmmvy_status": pmmvy,
        "jsy_status": jsy,
        "jssk_status": "Eligible If Public Facility Used" if public else "Public Facility Use Required",
        "pmsma_status": pmsma,
        "suman_status": "Eligible If Designated Public Facility Used" if public else "Designated Public Facility Linkage Required",
        "recommended_next_action": "ASHA or ANM verification and official portal submission where applicable",
        "rule_version": "SCHEME_RULES_2026_01",
    }


def emergency_override(payload: dict[str, Any]) -> list[str]:
    triggers: list[str] = []
    if payload.get("convulsion") or payload.get("seizure") or payload.get("unconscious"):
        triggers.append("ER001")
    if payload.get("vaginal_bleeding"):
        triggers.append("ER002")
    high_bp = float(payload.get("systolic_bp", 0)) >= 160 or float(payload.get("diastolic_bp", 0)) >= 110
    if high_bp and (payload.get("severe_headache") or payload.get("blurred_vision")):
        triggers.append("ER003")
    if payload.get("severe_abdominal_pain") and (
        payload.get("vaginal_bleeding") or payload.get("shock_symptoms") or payload.get("reduced_fetal_movement")
    ):
        triggers.append("ER004")
    if float(payload.get("haemoglobin_g_dl", 99)) < 7 and (
        payload.get("breathlessness") or payload.get("fainting") or payload.get("cardiac_symptoms")
    ):
        triggers.append("ER005")
    return triggers


def validate_rules(package_root: Path, output_root: Path) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []

    nutrition_inputs = pd.read_csv(package_root / "03_Nutrition_and_Resource_Recommendation/real_derived/nutrition_profile_records.csv")
    nutrition_expected = pd.read_csv(package_root / "03_Nutrition_and_Resource_Recommendation/rule_outputs/resource_and_diet_recommendations.csv")
    nutrition_generated = pd.DataFrame([nutrition_rule_engine(row) for _, row in nutrition_inputs.iterrows()])
    nutrition_generated.insert(0, "case_id", nutrition_inputs["case_id"].values)
    nutrition_merged = nutrition_expected.merge(nutrition_generated, on="case_id", suffixes=("_expected", "_generated"))
    nutrition_fields = [
        "anemia_screening_level",
        "iron_support_priority",
        "calcium_supplementation_status",
        "protein_energy_risk",
        "nutrition_kit_priority",
        "clinical_referral_required",
    ]
    field_agreement = {}
    for field in nutrition_fields:
        agree = (nutrition_merged[f"{field}_expected"] == nutrition_merged[f"{field}_generated"]).mean()
        field_agreement[field] = float(agree)
        results.append({
            "module": "Nutrition and Resource Rules",
            "data_class": "RULE_GENERATED",
            "metric": f"exact_agreement_{field}",
            "value": float(agree),
            "rows": len(nutrition_merged),
        })
    nutrition_generated.to_csv(output_root / "reports" / "nutrition_rule_replay.csv", index=False)

    scheme_inputs = pd.read_csv(package_root / "04_Government_Scheme_Recommendation/real_derived/socioeconomic_profile_records.csv")
    scheme_expected = pd.read_csv(package_root / "04_Government_Scheme_Recommendation/rule_outputs/scheme_screening_results.csv")
    scheme_generated = pd.DataFrame([scheme_rule_engine(row) for _, row in scheme_inputs.iterrows()])
    scheme_generated.insert(0, "case_id", scheme_inputs["case_id"].values)
    scheme_merged = scheme_expected.merge(scheme_generated, on="case_id", suffixes=("_expected", "_generated"))
    scheme_fields = ["pmmvy_status", "jsy_status", "jssk_status", "pmsma_status", "suman_status"]
    scheme_agreement = {}
    for field in scheme_fields:
        agree = (scheme_merged[f"{field}_expected"] == scheme_merged[f"{field}_generated"]).mean()
        scheme_agreement[field] = float(agree)
        results.append({
            "module": "Government Scheme Rules",
            "data_class": "RULE_GENERATED",
            "metric": f"exact_agreement_{field}",
            "value": float(agree),
            "rows": len(scheme_merged),
        })
    scheme_generated.to_csv(output_root / "reports" / "scheme_rule_replay.csv", index=False)

    emergency_tests = [
        ({"convulsion": True}, {"ER001"}),
        ({"vaginal_bleeding": True}, {"ER002"}),
        ({"systolic_bp": 170, "severe_headache": True}, {"ER003"}),
        ({"severe_abdominal_pain": True, "reduced_fetal_movement": True}, {"ER004"}),
        ({"haemoglobin_g_dl": 6.2, "breathlessness": True}, {"ER005"}),
        ({"systolic_bp": 120, "diastolic_bp": 80, "haemoglobin_g_dl": 11.5}, set()),
    ]
    correct = sum(set(emergency_override(payload)) == expected for payload, expected in emergency_tests)
    results.append({
        "module": "Emergency Override Rules",
        "data_class": "GUIDELINE_RULES",
        "metric": "unit_test_pass_rate",
        "value": correct / len(emergency_tests),
        "rows": len(emergency_tests),
    })

    summary = {
        "nutrition_field_agreement": field_agreement,
        "scheme_field_agreement": scheme_agreement,
        "emergency_test_pass_rate": correct / len(emergency_tests),
        "note": "Agreement measures deterministic replay of supplied rule-generated outputs; it is not clinical accuracy.",
    }
    (output_root / "reports" / "rule_validation_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return results


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--package-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--n-iter", type=int, default=3)
    parser.add_argument("--tasks", nargs="*", default=None, help="Optional task names to run")
    args = parser.parse_args()
    args.output_root.mkdir(parents=True, exist_ok=True)
    (args.output_root / "artifacts").mkdir(exist_ok=True)
    (args.output_root / "reports").mkdir(exist_ok=True)

    tasks = [
        TaskSpec(
            name="overall_risk_uci",
            relative_path="01_Risk_Prediction/real_reference/uci_maternal_risk_reference.csv",
            target="risk_level",
            id_or_leakage_columns=["record_id"],
            engineer=risk_features,
            primary_scoring="f1_macro",
            data_class="REAL_REFERENCE",
            limitation="Small UCI benchmark; identical profiles may have conflicting labels; external clinical validation required.",
        ),
        TaskSpec(
            name="anc_inadequate_4plus_bdhs",
            relative_path="05_ANC_Adherence_and_Followup/model_ready/bdhs_2022_anc_adherence_model_ready.csv",
            target="inadequate_4plus_anc",
            id_or_leakage_columns=[
                "survey_row_id",
                "skilled_anc_visit_count",
                "inadequate_8plus_anc",
                "sampling_weight",
            ],
            engineer=anc_features,
            primary_scoring="average_precision",
            positive_label=1,
            sample_weight_column="sampling_weight",
            data_class="REAL_DERIVED_FROM_REAL_REFERENCE",
            limitation="Cross-sectional BDHS data predicts overall attendance, not a particular future appointment.",
        ),
        TaskSpec(
            name="hypertensive_pregnancy_cardiac",
            relative_path="02_Complication_Screening/Preeclampsia/real_reference/cardiac_study_reference.csv",
            target="hypertensive_pregnancy_label",
            id_or_leakage_columns=["record_id", "diagnosis_label"],
            engineer=cardiac_features,
            primary_scoring="average_precision",
            positive_label=1,
            data_class="REAL_REFERENCE",
            limitation="Only 100 study records; metrics are preliminary and highly uncertain.",
        ),
        TaskSpec(
            name="preeclampsia_severe_features_platelet",
            relative_path="02_Complication_Screening/Preeclampsia/real_reference/platelet_severity_reference.csv",
            target="severe_features_label",
            id_or_leakage_columns=["record_id", "delivery_method"],
            engineer=platelet_features,
            primary_scoring="average_precision",
            positive_label=1,
            data_class="REAL_REFERENCE",
            limitation="Only 174 records; delivery method excluded because it may occur after severity assessment.",
        ),
        TaskSpec(
            name="anemia_cbc_exploratory",
            relative_path="02_Complication_Screening/Severe_Anaemia/real_reference/reproductive_age_female_cbc_reference.csv",
            target="anemia_label",
            id_or_leakage_columns=["record_id", "sex", "haemoglobin_g_dl"],
            engineer=anemia_features,
            primary_scoring="average_precision",
            positive_label=1,
            data_class="REAL_REFERENCE_NON_PREGNANCY_SPECIFIC",
            limitation="CBC data are not confirmed pregnancy-specific; haemoglobin was excluded because the label is threshold-related.",
        ),
    ]

    if args.tasks:
        requested = set(args.tasks)
        tasks = [task for task in tasks if task.name in requested]
        unknown = requested - {task.name for task in tasks}
        if unknown:
            raise ValueError(f"Unknown task names: {sorted(unknown)}")

    all_rows: list[dict[str, Any]] = []
    metadata: dict[str, Any] = {}
    for task in tasks:
        rows, meta = fit_task(task, args.package_root, args.output_root, args.n_iter)
        all_rows.extend(rows)
        metadata[task.name] = meta

    rule_rows = validate_rules(args.package_root, args.output_root)
    comparisons = pd.DataFrame(all_rows)
    comparisons.to_csv(args.output_root / "reports" / "model_comparison.csv", index=False)
    pd.DataFrame(rule_rows).to_csv(args.output_root / "reports" / "rule_validation_metrics.csv", index=False)

    champions = comparisons.loc[comparisons.groupby("task")["cv_primary_score"].idxmax()].copy()
    champions.to_csv(args.output_root / "reports" / "champion_summary.csv", index=False)
    (args.output_root / "reports" / "all_task_metadata.json").write_text(
        json.dumps(metadata, indent=2, default=str), encoding="utf-8"
    )
    print("\nChampion summary:\n", champions[["task", "model", "cv_primary_score", "macro_f1", "balanced_accuracy", "roc_auc", "pr_auc"]].to_string(index=False))


if __name__ == "__main__":
    main()
