# Maternal Health Decision-Support Data Package

This repository-ready package contains model-wise datasets, rule catalogues, reference data, and application demonstration records.

## Data classes

- **REAL_REFERENCE**: cleaned records originating from published/open datasets.
- **REAL_DERIVED**: processed profiles derived from real-source datasets.
- **RULE_GENERATED**: outputs produced by transparent clinical or eligibility rules.
- **SIMULATED_DEMO**: scenario records created only for software development, streaming tests, dashboards, and workflow demonstrations.

Simulated records are intentionally separated from real-source records. They must not be described as hospital-validated observations.

## Folder map

1. `01_Risk_Prediction`
2. `02_Complication_Screening`
3. `03_Nutrition_and_Resource_Recommendation`
4. `04_Government_Scheme_Recommendation`
5. `05_ANC_Adherence_and_Followup`
6. `06_Facility_and_Region_Data`
7. `07_Application_Demo_Seed`

## Recommended use

- Train the initial ANC adherence model using the readable/model-ready BDHS 2022 file.
- Use development-demo records to test preprocessing, APIs, Kafka/PySpark, dashboards, and alerts.
- Keep nutrition/resource and government-scheme modules rule-based.
- Report metrics from real-reference and simulated-demo datasets separately.
- Treat all medical outputs as screening or decision support, not confirmed diagnosis.
