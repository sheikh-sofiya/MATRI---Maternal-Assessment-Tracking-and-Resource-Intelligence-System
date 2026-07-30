# MATRI v5.1 Final Correction and QA Report

## Compared builds
- MATRI v3.1 previous professional project: reviewed for its stable workflows and earlier branding.
- MATRI v5.0 realistic Streamlit project: retained for the realistic data, trained artifacts, role dashboards and persistent database.
- v5.1 combines the stronger architecture while correcting the reported runtime and UX defects.

## Critical corrections completed
1. Legacy `symptoms_json` can now be a dictionary, list or text without causing `list has no attribute get`.
2. Login opens the Current Location dialog immediately; the compact header also contains Location, role-aware Assistant, Notifications and visible red Logout.
3. Beneficiary dashboard includes guided smartwatch/self-assessment, ANC due/overdue alerts, disease and complication screening, suitable hospital contact and route, resources and personalised diet.
4. Nutrition support levels now include a plain-language explanation instead of an unexplained `Low/Routine` label.
5. Hindi food names are translated from a central catalogue.
6. Scheme cards now explain benefits, service/eligibility criteria, current progress, required documents, next step and official verification limits.
7. ASHA pages include new-registration, High/Critical and scheme-document notifications, patient contact/route, detailed report dialog and ANC/lab/vitals/prescription entry.
8. Health Official pages retain useful resource scarcity, ANC skip reason, disease screening, unresolved-case and workload analytics.
9. Demo accounts are self-healed on every database start; `dr.rajesh / Doctor@123` is verified.
10. All operational seed names and notifications exclude the rejected demo name.
11. Previous MATRI mother-and-child logo is retained at higher display resolution without changing its aspect ratio.

## GPS behaviour
Browser geolocation requires user permission and a secure browser context. For local presentation use `http://localhost:8501`; browsers may block GPS on a plain HTTP Network URL. MATRI never invents coordinates and offers verified manual coordinates or registered-location fallback.

## Final automated verification
- 15/15 service and static tests passed.
- Python compileall passed.
- UI module import smoke passed.
- SQLite integrity passed and no operational rejected-name match exists.
- Both High and Critical care workflows remain persistent and require patient confirmation or audited official override.

## Mandatory local acceptance
Because the build environment has no Streamlit package/browser, a final visual click-through must be performed on the target Windows laptop after `pip install -r requirements.txt`.
