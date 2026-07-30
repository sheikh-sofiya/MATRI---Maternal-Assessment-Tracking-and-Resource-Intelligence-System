# MATRI final updated ML and rule-based pipelines

This folder is the current project pipeline set. The earlier ANC Logistic Regression artifact and the earlier 100%-scoring cardiac Random Forest are deliberately excluded because they are superseded.

## Final ML models

1. Overall maternal-risk benchmark: tuned Random Forest on UCI real-reference data.
2. CBC anaemia exploratory screen: tuned RBF-SVM with haemoglobin excluded from predictors.
3. Platelet/preeclampsia severity experiment: tuned Extra Trees with post-outcome delivery method excluded.
4. ANC baseline early screen: calibrated regularized XGBoost model before first provider contact.
5. ANC post-first-contact champion: calibrated 90% XGBoost + 10% ridge-logistic ensemble after `Specialized_ANC` is known.
6. Hypertensive cardiac research pattern: regularized Logistic Regression with SelectKBest, excluding direct and derived BP fields.

## Rule-based modules

- Nutrition and resource recommendations.
- PMMVY, JSY, JSSK, PMSMA and SUMAN screening workflows.
- Emergency clinical override rules.
- ANC follow-up priority rules.

Use `code/core_inference.py` for overall risk, anaemia and platelet models. Use `code/updated_inference.py` for the two ANC stages and the reduced-leakage cardiac model. Use `rule_based/rule_engine.py` for deterministic rules.

All outputs are screening or workflow support only and require clinical/official verification where applicable.
