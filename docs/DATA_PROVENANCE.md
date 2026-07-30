# MATRI Data Provenance and Realism Statement

## Operational application data

The application dashboards require linked patient, ASHA, official, location, facility, visit, notification and resource records. To protect privacy and maintain a complete demonstration flow, these linked operational identities are fictional academic records. They are not presented as actual named patients.

## Real/reference basis

The seed generator draws structures and distributions from the uploaded source package, including:

- UCI maternal-risk reference data
- Bangladesh ANC-visit/adherence data
- female CBC/anaemia study data
- platelet and hypertensive-pregnancy cardiac study data
- NFHS-derived socioeconomic/reference profiles
- nutrition profile and food-composition rules
- hospital directory records
- official maternal-health and maternity-scheme guidance

The complete cleaned/model-ready package, original ML/facility files and all uploaded maternal-health/scheme guideline PDFs are retained in `data/source_data/`.

## Record labels

- `real_reference` — retained source/reference rows
- `real_derived` — transformed from uploaded reference data
- `realistic_demo_derived_from_uploaded_reference_distributions` — fictional linked operational record with source-derived distributions
- `simulated_demo` — explicitly simulated for app demonstration
- `new_registered_operational_record` — entered through MATRI registration

## Clinical interpretation

Machine-learning outputs are screening estimates used for prioritisation and project demonstration. They are not clinical validation, diagnosis or a replacement for professional care. Rule outputs are transparent workflow/safety decisions based on the included catalogues and require clinical or official confirmation where appropriate.


## Location provenance

Operational seed coordinates are labelled as verified project demonstration coordinates. Newly registered beneficiaries receive no default city coordinates. Location records store whether the source is browser GPS, beneficiary-confirmed manual coordinates, verified project seed coordinates or pending verification, together with accuracy and update time where available.
