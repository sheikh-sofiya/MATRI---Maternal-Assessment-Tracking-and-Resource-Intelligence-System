# Implemented Components

## Authentication and persistence

- Three-role login and role-specific registration
- PBKDF2 password hashing
- Persistent SQLite database
- Duplicate-registration validation
- Browser-GPS/manual coordinate capture with explicit confirmation and no unrelated defaults
- Regional ASHA, official and suitable-facility assignment
- Unknown clinical data stored as NULL, never as fake normal values
- Audit log for sensitive workflow actions

## Beneficiary

- Two-page app-like dashboard
- Current risk, ANC, vitals, care team and hospital view
- Guided simulated watch-assessment flow
- Combined watch + ANC + lab + history screening
- Health-history charts
- Preference/allergy-aware nutrition recommendations
- Scheme cards and document upload
- Persistent critical-case banner, exact confirmed location metadata and beneficiary treatment confirmation
- English/Hindi record-aware chatbot and read-aloud

## Field Worker

- Assigned-region KPI dashboard
- Ranked high-priority alerts and tasks
- Authorized patient map
- Beneficiary search/filter/detail view
- Emergency status/treatment workflow
- Resource request workflow
- Scheme-document verification/re-upload workflow
- English/Hindi authorized chatbot and read-aloud

## Health Official

- Jurisdiction-scoped command centre
- Region/block/facility/risk filters
- Risk, complication, ANC and trend analytics
- Jurisdiction-authorized patient map with risk/contact tooltips
- Hospital capability snapshot
- Emergency acknowledgement and audited override
- Resource approval workflow
- Scheme and workforce analytics
- English/Hindi aggregated chatbot and read-aloud

## Models and rule pipelines

- Overall maternal risk
- Preeclampsia severe-feature screening
- Anaemia CBC pattern screening
- ANC attendance-support prediction artifacts
- Hypertensive cardiac research pattern artifact
- Emergency safety overrides
- Nutrition/resource recommendation
- PMMVY/JSY/JSSK/PMSMA/SUMAN screening
- ANC follow-up priority rules
