<p align="center">
  <img src="assets/matri_logo.png" alt="MATRI Logo" width="120">
</p>

<h1 align="center">MATRI</h1>

<p align="center">
  <strong>Maternal Assessment and Tracking Resource Intelligence</strong><br>
  An AI-enabled maternal healthcare decision-support platform for beneficiaries, ASHA workers, and health officials.
</p>

<p align="center">
  <code>Python 3.12</code> ·
  <code>Streamlit 1.48.1</code> ·
  <code>SQLite</code> ·
  <code>Scikit-learn</code> ·
  <code>XGBoost</code> ·
  <code>Plotly</code> ·
  <code>PyDeck</code>
</p>

<p align="center">
  <strong>Academic PGCP-BDA Project — CDAC Noida</strong><br>
  <strong>Quality status:</strong> 75/75 automated tests passed
</p>

---

## Overview

MATRI is a role-based maternal healthcare decision-support system designed for rural and underserved care settings. It brings patient history, ANC records, laboratory reports, symptoms, simulated smartwatch readings, nutrition support, government-scheme workflows, hospital navigation, and regional analytics into one integrated Streamlit application.

The system supports exactly three roles:

| Role | Primary pages | Main responsibility |
|---|---:|---|
| Beneficiary | 2 | Health monitoring, self-assessment, history, nutrition, schemes, and emergency support |
| Field Worker / ASHA | 2 | Patient follow-up, clinical data entry, alerts, resources, and document verification |
| Health Official | 2 | Regional monitoring, case review, facility readiness, resources, and analytics |

> MATRI is a screening and workflow-support platform. It does not replace a doctor, issue a confirmed diagnosis, prescribe medication independently, confirm ambulance dispatch, or approve a government scheme.

---

## Key Capabilities

### Beneficiary

- Role-based login and registration
- Current risk, ANC status, vitals, care team, and nearest suitable hospital
- Guided simulated smartwatch assessment
- Combined assessment using watch data, ANC history, laboratory records, symptoms, and previous assessments
- Disease-risk and danger-sign screening
- English/Hindi MATRI Health Assistant with read-aloud
- Personalised nutrition based on haemoglobin, BMI, trimester, glucose, food preference, and allergies
- Scheme eligibility, benefits, status tracking, and document upload
- Persistent High/Critical care-case workflow
- Treatment confirmation before case closure

### Field Worker / ASHA

- Assigned-area dashboard and patient map
- High-priority and overdue follow-up tasks
- Searchable beneficiary list with authorised details
- Patient popup with current and historical reports
- ANC, vital, laboratory, symptom, prescription, referral, and visit-note entry
- Resource allocation and request workflow
- Scheme-document verification and re-upload workflow
- Patient contact, location, route, and nearest-facility actions
- English/Hindi ASHA Assistant

### Health Official

- Jurisdiction-scoped maternal-health command centre
- High/Critical case monitoring
- Region-wise risk, ANC, disease, workforce, and resource analytics
- Hospital and maternal-emergency facility readiness
- Jurisdiction-authorised patient map
- Resource approval and scheme-workflow oversight
- Audited emergency acknowledgement and override actions
- English/Hindi Health Official Assistant

---

## System Architecture

```mermaid
flowchart LR
    A[Beneficiary] --> UI[Streamlit Role-Based UI]
    B[ASHA Worker] --> UI
    C[Health Official] --> UI

    UI --> S[Python Service Layer]
    S --> DB[(SQLite Database)]
    S --> ML[ML Screening Pipelines]
    S --> RULES[Clinical and Operational Rule Engines]
    S --> MAPS[GPS, PyDeck and Google Maps Routes]
    S --> NOTIFY[Notifications and Care-Case Workflow]
    S --> CHAT[English/Hindi Assistants and Read-Aloud]

    ML --> S
    RULES --> S
    DB --> S
```

---

## Technology Stack

| Layer | Technology |
|---|---|
| Application language | Python 3.12 |
| Frontend | Streamlit 1.48.1 |
| Styling | Streamlit components with HTML/CSS |
| Data processing | Pandas 2.2.3, NumPy 2.1.3 |
| Machine learning | Scikit-learn 1.5.2, XGBoost 2.1.3 |
| Model persistence | Joblib 1.4.2 |
| Database | SQLite |
| Visualisation | Plotly 5.24.1 |
| Maps | PyDeck 0.9.1 |
| Browser location | streamlit-geolocation |
| Image handling | Pillow 11.0.0 |
| Spreadsheet support | OpenPyXL 3.1.5 |
| Security | PBKDF2-SHA256 salted password hashing |
| Testing | Python `unittest` |

---

## Machine-Learning and Rule Pipelines

### Trained ML models

| Module | Source rows | Champion model | Key untouched-test result |
|---|---:|---|---|
| Overall maternal-risk screening | 8,930 | Tuned XGBoost | Macro-F1 **99.09%**, macro ROC-AUC **100.00%** |
| Preeclampsia severe-feature screening | 174 | RBF-SVM | Macro-F1 **88.49%**, ROC-AUC **97.71%** |
| Anaemia CBC-pattern screening | 976 | Tuned Extra Trees | Macro-F1 **95.83%**, ROC-AUC **99.29%** |
| ANC attendance-support prediction | 3,839 | 35% regularised LR + 65% tuned XGBoost | PR-AUC **82.43%**, recall **90.89%** |
| Hypertensive cardiac study | 100 | Regularised LR + SelectKBest | Exploratory Macro-F1 **83.97%** |

### Explainable rule engines

| Module | Source rows | Validation |
|---|---:|---|
| Eclampsia danger-sign rules | 149,864 | 100% deterministic output coverage |
| Antepartum haemorrhage warning rules | 91,495 | 100% deterministic output coverage |
| Postpartum haemorrhage preparedness rules | 69,831 | 100% deterministic output coverage |
| Nutrition and resource rules | 27,220 | 100% deterministic output coverage |
| Government-scheme rules | 28,408 | 100% deterministic output coverage |

**Interpretation note:** Rule-engine coverage confirms that every valid input row produces a reproducible output. It is not the same as clinical accuracy.

The overall maternal-risk score is unusually high because the supplied target is a screening label closely related to the clinical input features. It must not be presented as external hospital validation. The ANC pipeline uses survey-cluster-separated train, validation, and test partitions; model weighting and threshold selection are performed on validation data only.

---

## Data Provenance and Privacy

The project combines two categories of data:

1. **Real/reference data** used for model development, rule design, and realistic distributions.
2. **Privacy-safe linked demonstration records** used to show the complete beneficiary–ASHA–official workflow without exposing real patient identities.

The model and rule package includes maternal-risk, ANC attendance, CBC/anaemia, platelet/preeclampsia, hypertensive-pregnancy cardiac, nutrition, facility, and scheme-reference data.

Operational demo data includes:

- 180 linked beneficiaries
- 15 ASHA workers
- 12 health officials
- 173 facility records
- 1,080 vital readings
- 720 laboratory reports
- 720 historical assessments
- 395 ANC visits
- 900 scheme workflow records

Unknown clinical values are stored as `NULL`, `Not Recorded`, or `Assessment Pending`; they are never silently replaced with normal values.

For detailed provenance, see:

- `docs/DATA_PROVENANCE.md`
- `docs/DATASET_PROVENANCE.csv`
- `docs/MODEL_REGISTRY.csv`
- `docs/FINAL_EVALUATION_SUMMARY.md`

---

## Project Structure

```text
MATRI_Maternal_Care_Decision_Support_v6.0_FINAL/
├── app.py
├── requirements.txt
├── run_windows.bat
├── run_macos_linux.sh
├── .streamlit/
│   └── config.toml
├── assets/
│   └── matri_logo.png
├── data/
│   ├── matri.db
│   └── source_data/
├── docs/
│   ├── DATA_PROVENANCE.md
│   ├── FINAL_75_TEST_REPORT.md
│   ├── FINAL_EVALUATION_SUMMARY.md
│   ├── IMPLEMENTED_COMPONENTS.md
│   ├── MODEL_REGISTRY.csv
│   └── UI_CORRECTION_MATRIX.md
├── localization/
│   └── translations.py
├── ml/
│   └── train_final_models.py
├── scripts/
│   ├── init_database.py
│   ├── reset_demo_database.py
│   └── generate_seed_data.py
├── services/
│   ├── assessment_service.py
│   ├── auth_service.py
│   ├── chatbot_service.py
│   ├── clinical_service.py
│   ├── hospital_service.py
│   ├── model_service.py
│   ├── notification_service.py
│   ├── rule_service.py
│   └── scheme_service.py
├── tests/
│   ├── test_data_models.py
│   ├── test_database_quality.py
│   ├── test_services.py
│   ├── test_static.py
│   └── test_ui_contracts.py
├── ui/
│   ├── auth_ui.py
│   ├── beneficiary_ui.py
│   ├── field_worker_ui.py
│   ├── health_official_ui.py
│   ├── location_capture.py
│   └── styles.py
└── utils/
    ├── security.py
    ├── session_manager.py
    └── validators.py
```

---

## Installation and Setup

### Windows — Anaconda Prompt

```bat
cd /d "C:\path\to\MATRI_Maternal_Care_Decision_Support_v6.0_FINAL"

conda create -n matri_v6 python=3.12 -y
conda activate matri_v6

python -m pip install --upgrade pip
python -m pip install -r requirements.txt

python scripts\init_database.py
python -m streamlit run app.py
```

Open:

```text
http://localhost:8501
```

### macOS / Linux

```bash
cd /path/to/MATRI_Maternal_Care_Decision_Support_v6.0_FINAL

python3 -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install -r requirements.txt

python scripts/init_database.py
python -m streamlit run app.py
```

---

## Demo Credentials

| Role | Username | Password |
|---|---|---|
| Beneficiary | `sita` | `Sita@123` |
| Field Worker / ASHA | `asha.sunita` | `Asha@123` |
| Health Official | `dr.rajesh` | `Doctor@123` |

> These credentials are for local academic demonstration only. Replace them before any deployed use.

---

## Testing

Run the complete automated suite:

```bash
python -m unittest discover -s tests -v
python tests/ui_import_smoke.py
```

Final recorded result:

```text
Automated tests: 75
Passed: 75
Failed: 0
```

The test suite covers:

- Source-row preservation
- Neutral dataset naming
- Leakage-column exclusion
- Train/validation/test separation
- Model artifact loading
- Rule-engine coverage
- Database integrity and foreign keys
- Role assignments and access control
- Non-flat health histories
- Scheme semantics and upload gating
- Notification categories
- GPS and route contracts
- Patient dialogs and clinical entry
- Bilingual assistant behaviour
- Chart safety
- Exactly two primary pages per role

See `docs/FINAL_75_TEST_REPORT.md` for details.

---

## GPS and Maps

Browser GPS normally requires:

- `http://localhost:8501`, or
- an HTTPS deployment, and
- explicit permission from the user.

A browser cannot silently capture location. MATRI therefore includes a verified manual-coordinate fallback. Location records store their source, confirmation status, update time, and available accuracy.

---

## Safety, Ethics, and Limitations

- ML outputs are screening estimates, not confirmed diagnoses.
- Danger-sign rules prioritise escalation but do not replace clinical judgement.
- The system does not independently prescribe medicine or dosage.
- Government-scheme results indicate preliminary eligibility or service entitlement only.
- Ambulance dispatch is not shown as confirmed without an authorised integration.
- Real deployment requires clinical validation, cybersecurity review, consent governance, privacy controls, and authorised health-system integrations.
- The hypertensive cardiac model is exploratory because the available study contains only 100 records.

---

## Future Scope

- MySQL or managed PostgreSQL deployment
- Kafka and PySpark Structured Streaming for real-time wearable ingestion
- Verified government and hospital API integrations
- Secure cloud deployment with role-based audit controls
- Real smartwatch and medical-device integration
- External multi-centre clinical validation
- Additional Indian-language support
- Explainability dashboards using SHAP
- Offline-first mobile/PWA support for low-connectivity regions

---

## Academic Context

MATRI was developed as a **PGCP-BDA academic project for CDAC Noida** to demonstrate:

- Applied machine learning
- Data preprocessing and feature engineering
- Explainable rule-based decision support
- Role-based healthcare workflows
- Relational data modelling
- Geospatial decision support
- Bilingual human-computer interaction
- Testing and quality assurance

---

## Disclaimer

This repository is intended for academic demonstration and research-oriented learning. It is not a certified medical device and must not be used as a substitute for professional medical care, emergency services, or official government approval.
