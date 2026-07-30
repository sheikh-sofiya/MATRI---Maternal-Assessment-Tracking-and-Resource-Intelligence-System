# Short Project Flow and Technology Stack

## Complete flow

1. **Registration** — Beneficiary, field worker, or health official creates an account.
2. **First assessment** — The field worker records pregnancy details, reports, transport barriers, family support, and ANC history.
3. **Database** — Profiles, ANC schedules, reports, vitals, schemes, and notifications are stored in MySQL.
4. **Prediction and rules** — ML handles overall risk, complication screening, and ANC adherence. Rules handle nutrition/resources, schemes, and emergency overrides.
5. **Critical alert** — The assigned worker and health official receive the patient details, location, and suitable facility recommendation.
6. **Follow-up** — The worker records the visit or treatment. The beneficiary confirms or disputes that the visit occurred.
7. **Dashboards** — Workers see assigned patients and tasks. Officials see region-level risk, resources, ANC attendance, and scheme status.
8. **Chatbot** — The chatbot answers from approved records and guidance in English or Hindi.

## Easy technology stack

| Part | Technology |
|---|---|
| User interface | Streamlit |
| Backend APIs | FastAPI |
| Database | MySQL |
| ML models | scikit-learn, CatBoost, LightGBM |
| Saved pipelines | Joblib |
| Rule engine | Python |
| Smartwatch demo stream | Kafka |
| Stream processing | PySpark Structured Streaming |
| Charts | Plotly |
| Maps | OpenStreetMap + Folium |
| Routing | OSRM or OpenRouteService |
| Chatbot | OpenAI API with approved maternal-health documents |
| Languages | English/Hindi translation JSON files |
| Document upload | Secure file storage with MySQL metadata |
