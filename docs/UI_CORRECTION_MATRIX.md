# MATRI UI and Workflow Correction Matrix

| Reported issue | Final correction |
|---|---|
| History tabs crash on timestamps containing microseconds | Central mixed/ISO datetime parser with invalid-value protection |
| “Nutrition priority: Routine” is difficult to understand | Replaced by “Nutrition Support - Standard Guidance” and Hindi equivalent |
| Hindi food names remain English | Dynamic English/Hindi food dictionary used for personalized foods |
| Duplicate chatbot on second beneficiary page | Removed; MATRI Health Assistant is directly available on the home dashboard |
| Assistant should read answers | Added English/Hindi browser text-to-speech control |
| Current location requested repeatedly | Captured after login/registration; removed from self-assessment flow |
| Patient cannot see emergency hospital route/contact | Suitable hospital, verified project contact, services, distance and directions shown for High/Critical cases |
| ASHA/official alert lacks contact, location and report | Actionable alert includes phone, exact coordinates/route, patient report and case review |
| Duplicate bottom app navigation | Removed from all roles; top two-page navigation retained |
| Open Patient / Review Case does not open useful details | Compact dialog or in-card expansion shows current/past reports, disease risks, schemes, resources and actions |
| ASHA cannot record patient visit/test data | Added ANC/vitals/lab/prescription/referral/notes form with database persistence |
| Map pins do not show every patient or useful tooltip | All authorized patients plotted with name, ID, phone, risk and ANC skip probability |
| Health-official map shows “Aggregated beneficiaries: 1” | Authorized patient-level markers used in command-centre map |
| “ANC support risk” is confusing | Renamed to “ANC Visit Skip Probability” |
| “Elevated estimated risk” is hard to understand | Reworded as plain-language warning and next action; no diagnosis claim |
| Stagnant BP graph | Replaced/supplemented with multi-vital and risk variation by date/visit |
| High-risk cases are not treated as actionable | Both High and Critical create notifications and persistent care workflow |
| Resource recommendations lack diet guidance | Resource allocation and preference/allergy-aware food guidance displayed together |
| Government schemes/documents missing | Eligible, availed/progressed, benefits, criteria, missing documents and upload workflow included |
| Facility readiness appears too low on page | Moved near the top and renamed “Maternal Emergency Facility Readiness” |
| Unclear health-official charts | Replaced by resource scarcity, ANC skip reasons, disease distribution, unresolved cases and workload |
| Registration fails after all fields are filled | Role-specific validators now return the exact invalid or missing field; pregnancy week is integer |
| Demonstration login text displayed publicly | Removed from login UI; credentials remain only in README for project testing |
| Logout missing | Visible in authenticated header |
| Low-quality logo | Cleaned MATRI mother-and-child logo used with preserved aspect ratio |
| Specifically excluded demo identity should not appear | Removed from final seed data, notifications and database; verified during QA |
