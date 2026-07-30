# MATRI Updated ANC and Cardiac Models

## 1. ANC visit model

The previous ANC model used a smaller readable feature set and achieved **macro-F1 0.6478** and **PR-AUC 0.7715** on one grouped holdout. The updated design uses the original 3,839-row Bangladesh ANC file, richer socioeconomic and access features, survey sampling weights, feature interactions, probability calibration, and survey-cluster grouped validation. It is split into two valid operating stages:

| Stage | Correct use | Macro-F1 | PR-AUC | ROC-AUC | Accuracy | Recall for inadequate ANC |
|---|---|---:|---:|---:|---:|---:|
| Baseline early screen | Before any provider-contact field is known | 0.6490 | 0.7730 | 0.7105 | 0.6702 | 0.7463 |
| Post-first-contact champion | After `Specialized_ANC` is known | **0.6701** | **0.8384** | **0.7512** | **0.6846** | 0.7280 |

The post-first-contact model improves PR-AUC by approximately **6.7 percentage points** and macro-F1 by approximately **2.2 percentage points** over the old model. `ANC_skilled`, `Skilled_4_ANC`, and `Skilled_8_ANC` remain excluded because they directly reveal or construct the outcome. `Specialized_ANC` is allowed only in the post-first-contact stage; using it before first contact would be invalid.

## 2. Hypertensive pregnancy cardiac study

The former Random Forest returned perfect values on a 20-record test subset, but the dataset has only 100 records and included direct or derived blood-pressure variables. The replacement is a compact **regularized Logistic Regression** with feature selection inside validation. It excludes systolic BP, diastolic BP, mean arterial pressure, cardiac work index, diagnosis label, and record ID. Under nested repeated 5×5 stratified validation, it produces **macro-F1 0.8677, balanced accuracy 0.8680, ROC-AUC 0.9287, PR-AUC 0.9469, and Brier score 0.1135**. The lower result is more credible than the previous perfect score. This model is retained only as a supplementary cardiac-pattern research classifier; BP danger screening must remain in the separate rule/clinical workflow.

## 3. Final saved models

- `artifacts/anc_baseline_early_screen/model.joblib`
- `artifacts/anc_post_first_contact/model.joblib`
- `artifacts/hypertensive_cardiac_reduced_leakage/model.joblib`

Use `inference.py` for application integration. Run `python smoke_test.py` to verify all three artifacts.
