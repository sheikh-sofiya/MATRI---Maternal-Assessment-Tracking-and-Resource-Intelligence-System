# Model-Wise Training Guide

## 1. Risk Prediction
- Real/reference: UCI benchmark and NFHS-derived screening reference.
- Development demo: pipeline testing and UI scenarios only.
- Compare Logistic Regression, Random Forest, Extra Trees, CatBoost, and LightGBM.
- Select by macro F1, High/Critical recall, PR-AUC, and calibration.

## 2. Complication Screening
- Real preeclampsia studies are small and suitable only for preliminary experiments.
- Eclampsia, APH, PPH, and severe-anaemia scenario files are development records.
- Emergency symptoms must use deterministic override rules.
- Outputs are screening warnings, not confirmed diagnoses.

## 3. Nutrition and Resource Recommendation
- Use a transparent rule engine, not an ML classifier.
- Generate reasons, food suggestions, resource needs, and referral flags.

## 4. Government Scheme Recommendation
- Use effective-dated eligibility rules and document verification.
- The output is potential eligibility or verification status, not final approval.

## 5. ANC Adherence and Follow-up
- Train the initial real-data model with `bdhs_2022_anc_adherence_model_ready.csv`.
- This predicts inadequate overall ANC attendance.
- Use `next_visit_operational_records.csv` only to build and test the exact next-visit workflow.
- Replace development records with actual MySQL scheduled-versus-attended history when enough records are collected.
