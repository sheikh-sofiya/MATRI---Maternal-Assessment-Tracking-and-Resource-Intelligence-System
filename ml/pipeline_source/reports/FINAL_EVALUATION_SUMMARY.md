# MATRI Realistic ML and Rule Pipeline — Evaluation Summary

## Evaluation design

All preprocessing, imputation, scaling, one-hot encoding and hyperparameter tuning are contained within training pipelines. Identical feature profiles are grouped into the same folds to reduce duplicate-row leakage. IDs and outcome-derived columns are excluded. In particular, the ANC visit count is excluded because the ANC target is calculated from it; haemoglobin is excluded from the exploratory CBC model because the anaemia label is threshold-related; and delivery method is excluded from the platelet-severity model because it can occur after severity assessment. Eight candidates were compared where computationally appropriate: Logistic Regression, RBF-SVM, Random Forest, Extra Trees, HistGradientBoosting, XGBoost, LightGBM and CatBoost. Champions were chosen by grouped training cross-validation and then evaluated once on an untouched grouped test fold.

## Champion results

| Module | Champion | Test macro-F1 | Balanced accuracy | ROC-AUC | PR-AUC | Interpretation |
|---|---:|---:|---:|---:|---:|---|
| Overall maternal risk — UCI real reference | Random Forest | 0.707 | 0.706 | 0.832 | 0.730 | Preliminary academic benchmark; Mid Risk recall remains the weakest class. |
| Inadequate 4+ ANC — BDHS real-derived | Logistic Regression | 0.648 | 0.657 | 0.709 | 0.772 | Real survey-based adherence screening; suitable for prioritisation, not exact appointment prediction. |
| Preeclampsia severe features — platelet study | Extra Trees | 0.857 | 0.858 | 0.958 | 0.967 | Promising but only 174 records; requires external validation. |
| Anaemia from CBC indices, Hb excluded | RBF-SVM | 0.943 | 0.932 | 0.996 | 0.992 | Exploratory and not pregnancy-specific; Hb exclusion prevents trivial target leakage. |
| Hypertensive pregnancy — cardiac study | Random Forest | 1.000 | 1.000 | 1.000 | 1.000 | Do not present as clinical validation: only 100 records and diagnostic BP/cardiac variables make classes perfectly separable. |

## Rule-engine verification

- Nutrition/resource rule replay: 100% exact agreement for anaemia level, iron priority, protein-energy risk, nutrition-kit priority and referral; 99.51% for calcium status because the source file contains rounded adherence values that map to different pre-rounding outcomes.
- Government scheme status replay: 100% exact agreement for PMMVY, JSY, JSSK, PMSMA and SUMAN status fields.
- Emergency override test matrix: 100% pass rate for convulsion/unconsciousness, pregnancy bleeding, severe BP with neurological symptoms, severe abdominal-pain combinations and severe-anaemia symptoms.

## Correct interpretation

The realistic results are lower than synthetic-demo scores because leakage-prone fields and duplicate-profile leakage were removed. The saved models are academic screening pipelines, not diagnostic systems. Simulated complication and watch-stream datasets should be used only for API, Kafka, PySpark, dashboard and alert testing; their metrics must be reported separately from real-reference metrics.
