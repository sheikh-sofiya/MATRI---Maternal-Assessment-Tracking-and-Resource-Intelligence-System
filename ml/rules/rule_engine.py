from __future__ import annotations

from typing import Any


def nutrition_resource_rules(payload: dict[str, Any]) -> dict[str, Any]:
    """Deterministic nutrition/resource screening logic used by MATRI."""
    hb = float(payload["haemoglobin_g_dl"])
    bmi = float(payload["bmi"])
    ferritin = float(payload["serum_ferritin_ng_ml"])
    week = float(payload["gestational_week"])
    diversity = int(payload["diet_diversity_score_1_to_5"])
    wealth = str(payload["wealth_index"]).lower()
    calcium_adherence = float(payload["calcium_adherence_ratio"])

    if hb < 7:
        anemia = "Severe"
        iron = "Urgent Clinical Review"
    elif hb < 10:
        anemia = "Moderate"
        iron = "High Priority"
    elif hb < 11:
        anemia = "Mild"
        iron = "Support Required"
    else:
        anemia = "Not Anaemic"
        iron = "Routine Prevention"

    if week < 14:
        calcium = "Not Yet Due"
    elif calcium_adherence > 0.8:
        calcium = "Continue as Scheduled"
    else:
        calcium = "Continue and Improve Adherence"

    if diversity <= 2 or bmi < 18.5:
        protein_risk = "High"
    elif diversity == 3 or bmi < 20:
        protein_risk = "Moderate"
    else:
        protein_risk = "Low"

    affordability_risk = wealth in {"poorest", "poorer"}
    if affordability_risk:
        kit = "High" if (hb < 10 or bmi < 18.5) else "Moderate"
    else:
        kit = "Moderate" if bmi < 20 else "Low"

    referral = int(hb < 7 or bmi < 16)
    focuses: list[str] = []
    reasons: list[str] = []
    if hb < 11 or ferritin < 15:
        focuses.append("iron_folate_vitamin_c")
        reasons.append(f"haemoglobin {hb:.1f} g/dL" if hb < 11 else f"ferritin {ferritin:.1f} ng/mL")
    if protein_risk != "Low":
        focuses.append("protein_energy")
    if calcium == "Continue and Improve Adherence":
        focuses.append("calcium_adherence")
    if not focuses:
        focuses = ["balanced_pregnancy_diet"]
        reasons.append("routine balanced pregnancy nutrition")

    return {
        "anemia_screening_level": anemia,
        "iron_support_priority": iron,
        "calcium_supplementation_status": calcium,
        "protein_energy_risk": protein_risk,
        "nutrition_kit_priority": kit,
        "clinical_referral_required": referral,
        "recommended_nutrient_focus": "|".join(focuses),
        "recommendation_reason": "; ".join(reasons),
        "rule_version": "NUTRITION_RULES_2026_01",
    }


def government_scheme_rules(payload: dict[str, Any]) -> dict[str, Any]:
    """Screen potential scheme status; final eligibility remains with official authorities."""
    order = int(payload["current_pregnancy_order"])
    if order == 1:
        pmmvy = "Potentially Eligible - Verification Required"
    elif order == 2:
        pmmvy = "Second Child Branch - Verification Required"
    else:
        pmmvy = "Not Eligible Under Base Child-Order Rule"

    jsy = (
        "Potentially Eligible - State Rule Verification Required"
        if int(payload["institutional_delivery_planned"]) == 1
        else "Institutional Delivery Plan Required"
    )
    public = int(payload["public_health_facility_planned"]) == 1
    trimester = str(payload["trimester"])
    if trimester == "UNKNOWN":
        pmsma = "Gestational Age Verification Required"
    elif trimester == "First":
        pmsma = "Not Yet Due"
    else:
        pmsma = "Due Now"

    return {
        "pmmvy_status": pmmvy,
        "jsy_status": jsy,
        "jssk_status": "Eligible If Public Facility Used" if public else "Public Facility Use Required",
        "pmsma_status": pmsma,
        "suman_status": (
            "Eligible If Designated Public Facility Used"
            if public
            else "Designated Public Facility Linkage Required"
        ),
        "recommended_next_action": "ASHA or ANM verification and official portal submission where applicable",
        "rule_version": "SCHEME_RULES_2026_01",
    }


def emergency_override_rules(payload: dict[str, Any]) -> list[str]:
    """Return emergency rule IDs that must override ML predictions."""
    triggers: list[str] = []
    if payload.get("convulsion") or payload.get("seizure") or payload.get("unconscious"):
        triggers.append("ER001")
    if payload.get("vaginal_bleeding"):
        triggers.append("ER002")
    high_bp = float(payload.get("systolic_bp", 0)) >= 160 or float(payload.get("diastolic_bp", 0)) >= 110
    if high_bp and (payload.get("severe_headache") or payload.get("blurred_vision")):
        triggers.append("ER003")
    if payload.get("severe_abdominal_pain") and (
        payload.get("vaginal_bleeding")
        or payload.get("shock_symptoms")
        or payload.get("reduced_fetal_movement")
    ):
        triggers.append("ER004")
    if float(payload.get("haemoglobin_g_dl", 99)) < 7 and (
        payload.get("breathlessness") or payload.get("fainting") or payload.get("cardiac_symptoms")
    ):
        triggers.append("ER005")
    return triggers


def anc_followup_priority_rules(payload: dict[str, Any]) -> dict[str, Any]:
    """Return the highest follow-up priority and all matching rule IDs."""
    matches: list[tuple[str, str, str]] = []
    if str(payload.get("current_health_risk", "")).lower() == "critical":
        matches.append(("ANC-P01", "Immediate", "Notify assigned worker and doctor; arrange urgent assessment"))
    if int(payload.get("previous_missed_visits", 0)) >= 2:
        matches.append(("ANC-P02", "High", "Phone contact followed by home visit if not reached"))
    if int(payload.get("transport_available", 1)) == 0 and float(payload.get("distance_to_facility_km", 0)) >= 5:
        matches.append(("ANC-P03", "High", "Arrange transport support or outreach visit"))
    if int(payload.get("fare_affordable", 1)) == 0:
        matches.append(("ANC-P04", "High", "Assess entitlement or transport assistance"))
    if int(payload.get("reminder_acknowledged", 1)) == 0 and int(payload.get("phone_access", 0)) == 1:
        matches.append(("ANC-P05", "Moderate", "Worker call before scheduled visit"))
    if int(payload.get("family_support_score_1_to_5", 5)) <= 2:
        matches.append(("ANC-P06", "Moderate", "Counselling and family engagement"))
    if int(payload.get("daily_wage_worker", 0)) == 1:
        matches.append(("ANC-P07", "Moderate", "Offer suitable appointment timing"))
    if int(payload.get("children_requiring_care", 0)) >= 2 and int(payload.get("accompanying_person_available", 1)) == 0:
        matches.append(("ANC-P08", "Moderate", "Discuss childcare and companion support"))

    rank = {"Routine": 0, "Moderate": 1, "High": 2, "Immediate": 3}
    highest = max((priority for _, priority, _ in matches), key=lambda p: rank[p], default="Routine")
    return {
        "priority": highest,
        "matched_rule_ids": [rule_id for rule_id, _, _ in matches],
        "recommended_actions": [action for _, _, action in matches],
        "rule_version": "ANC_FOLLOWUP_RULES_2026_01",
    }
