# MATRI final model and rule summary

## Best tuned ANC model

The current ANC champion is the **post-first-contact calibrated ensemble** (90% regularized XGBoost + 10% ridge Logistic Regression) trained on **3,839 rows** with **38 engineered prediction attributes**. Nested survey-cluster grouped validation produced **Macro-F1 67.01%, PR-AUC 83.84%, ROC-AUC 75.12%, accuracy 68.46%, balanced accuracy 67.17%, and inadequate-ANC recall 72.80%**.

## Hypertensive cardiac reduced-leakage model

This research classifier uses **100 rows** and accepts **11 input attributes**. `SelectKBest` retains **8 attributes** inside each pipeline fit: parity_group, body_surface_area_m2, cardiac_index, left_ventricular_mass_index, interventricular_septal_thickness, lv_posterior_wall_thickness, ejection_fraction_percent, fractional_shortening_percent. Nested repeated 5x5 validation produced **Macro-F1 86.77%, balanced accuracy 86.80%, ROC-AUC 92.87%, PR-AUC 94.69%, accuracy 86.80%, and Brier score 0.1135**. Direct and derived BP fields remain excluded, and BP danger screening stays rule-based.

## Rule validation

Nutrition/resource rules were replayed on 27,220 rows: all principal outputs reached 100% agreement except calcium status at 99.51%. Scheme rules were replayed on 28,408 rows with 100% agreement for PMMVY, JSY, JSSK, PMSMA and SUMAN. Emergency override tests passed 6/6. Rule replay is software verification, not clinical accuracy.
