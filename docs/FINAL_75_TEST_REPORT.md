# Final Quality-Assurance Report

**Automated tests executed:** 75  
**Passed:** 75  
**Failed:** 0

The suite covers source row preservation, neutral dataset naming, leakage exclusions, validation/test separation, artifact loading, rule coverage, database integrity, role assignments, non-flat histories, scheme workflow semantics, notification categories, routes/GPS contracts, patient dialogs, clinical record entry, bilingual assistant contracts, chart safety and exactly two primary pages per role.

## Additional checks

- Python compilation: passed
- UI import smoke test with Streamlit/PyDeck stubs: passed
- SQLite `PRAGMA integrity_check`: `ok`
- SQLite foreign-key check: no violations
- Full model and rule evaluation generated from supplied source files
- ZIP CRC test is performed after packaging

## Browser note

Browser GPS requires a user permission click and generally works on `localhost` or HTTPS. It cannot be silently captured by a browser. A verified manual-coordinate fallback is included. A real Streamlit browser session could not be executed in the artifact container because Streamlit is not installed there; static UI imports, workflows and service/database tests were executed.
