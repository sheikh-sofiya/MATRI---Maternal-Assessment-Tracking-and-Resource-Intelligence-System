# Final Model and Rule Evaluation

All source CSV row counts are preserved. Model selection uses training/validation data; the final test split is evaluated only after the champion and threshold are frozen. Rule datasets are reported by coverage and reproducibility, not as clinical accuracy.

| Module | Rows | Features | Champion / method | Macro-F1 | ROC-AUC | PR-AUC | Recall / Macro recall |
|---|---:|---:|---|---:|---:|---:|---:|
| Overall maternal risk screening | 8,930 | 20 | xgboost_tuned | 99.09% | 100.00% | — | 99.49% |
| Preeclampsia Severity | 174 | 15 | rbf_svm | 88.49% | 97.71% | 98.16% | 94.44% |
| Anaemia Cbc | 976 | 10 | extra_trees_tuned | 95.83% | 99.29% | 99.05% | 97.56% |
| ANC attendance-support prediction | 3,839 | 26 | ensemble_lr_0.35_xgb_0.65 | 58.93% | 74.36% | 82.43% | 90.89% |
| Hypertensive cardiac study (exploratory) | 100 | 14 | regularized_logistic_selectkbest | 83.97% | 92.95% | 94.68% | 76.92% |
| Eclampsia danger-sign rules | 149,864 | 11 | Transparent deterministic rules | — | — | — | — |
| Antepartum haemorrhage rules | 91,495 | 8 | Transparent deterministic rules | — | — | — | — |
| Postpartum haemorrhage rules | 69,831 | 6 | Transparent deterministic rules | — | — | — | — |
| Nutrition and resource rules | 27,220 | 36 | Transparent deterministic rules | — | — | — | — |
| Government scheme rules | 28,408 | 52 | Transparent deterministic rules | — | — | — | — |

## Interpretation safeguards
- The overall-risk target is an uploaded screening label closely related to its clinical input features; its very high score is not external clinical validation.
- The ANC model is intentionally evaluated with survey-cluster separation and no test-set threshold tuning. Its high positive-class recall prioritizes identifying women who may need attendance support.
- The 100-row cardiac study remains exploratory because the sample is too small for standalone deployment.
- Eclampsia, APH, PPH, nutrition/resource and scheme modules are explainable rules. Their 100% coverage means every row produced a reproducible output—not that clinical accuracy is 100%.