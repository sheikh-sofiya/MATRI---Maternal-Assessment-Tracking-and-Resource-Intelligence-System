from __future__ import annotations

import json
from typing import Any

from services import database_service as db

FOOD_HI = {
    "spinach": "पालक", "amaranth leaves": "चौलाई के पत्ते", "lentils": "दाल", "chickpeas": "चना",
    "rajma": "राजमा", "beans": "फलियाँ", "sesame": "तिल", "sesame seeds": "तिल",
    "milk": "दूध", "curd": "दही", "ragi": "रागी", "soybean": "सोयाबीन",
    "citrus fruits": "खट्टे फल", "orange": "संतरा", "guava": "अमरूद", "amla": "आँवला",
    "orange or lemon with meals": "भोजन के साथ संतरा या नींबू", "egg": "अंडा", "eggs": "अंडे",
    "fish": "मछली", "chicken": "चिकन", "chicken where acceptable": "स्वीकार्य होने पर चिकन",
    "lean meat where culturally acceptable": "सांस्कृतिक रूप से स्वीकार्य होने पर कम वसा वाला मांस",
    "fish where medically appropriate": "चिकित्सकीय रूप से उचित होने पर मछली",
    "small fish with edible bones where locally available": "स्थानीय रूप से उपलब्ध छोटी हड्डी सहित मछली",
    "peanuts": "मूंगफली", "groundnuts": "मूंगफली", "soy": "सोया", "tofu": "टोफू",
    "paneer": "पनीर", "whole grains": "साबुत अनाज", "high-fibre whole grains": "उच्च रेशा वाले साबुत अनाज",
    "green leafy vegetables": "हरी पत्तेदार सब्जियाँ", "non-starchy vegetables": "बिना स्टार्च वाली सब्जियाँ",
    "unsweetened curd where acceptable": "स्वीकार्य होने पर बिना चीनी का दही", "dates": "खजूर",
    "jaggery": "गुड़", "jaggery in moderation": "सीमित मात्रा में गुड़", "banana": "केला",
    "seasonal vegetables": "मौसमी सब्जियाँ", "seasonal fruits": "मौसमी फल", "pulses": "दालें",
    "moong dal": "मूंग दाल", "masoor dal": "मसूर दाल", "chana": "चना",
    "adequate safe water": "पर्याप्त सुरक्षित पानी",
}


def translate_food_name(name: str, lang: str) -> str:
    clean = str(name).strip()
    if lang != "hi":
        return clean
    lower = clean.lower()
    return FOOD_HI.get(lower, clean)


def disease_screening_summary(patient_id: str, lang: str = "en") -> list[dict[str, Any]]:
    a = db.query_one("SELECT * FROM model_assessments WHERE patient_id=? ORDER BY assessment_time DESC LIMIT 1", (patient_id,)) or {}
    lab = db.query_one("SELECT * FROM lab_reports WHERE patient_id=? ORDER BY report_date DESC LIMIT 1", (patient_id,)) or {}
    anc = db.query_one("SELECT * FROM anc_visits WHERE patient_id=? ORDER BY visit_date DESC LIMIT 1", (patient_id,)) or {}
    reading = db.query_one("SELECT * FROM vital_readings WHERE patient_id=? ORDER BY recorded_at DESC LIMIT 1", (patient_id,)) or {}
    # Historical seed files and worker-entered visits may contain symptoms as a
    # dictionary, a JSON list, or a plain string. Normalise every supported shape
    # so one malformed/legacy record can never crash an entire role dashboard.
    raw_symptoms = anc.get("symptoms_json")
    try:
        parsed = json.loads(raw_symptoms) if isinstance(raw_symptoms, str) and raw_symptoms.strip() else raw_symptoms
    except (TypeError, ValueError, json.JSONDecodeError):
        parsed = raw_symptoms
    if isinstance(parsed, dict):
        symptoms = {str(k).strip().lower(): bool(v) for k, v in parsed.items()}
    elif isinstance(parsed, (list, tuple, set)):
        symptoms = {str(item).strip().lower().replace(" ", "_"): True for item in parsed if str(item).strip()}
    elif isinstance(parsed, str) and parsed.strip():
        symptoms = {x.strip().lower().replace(" ", "_"): True for x in parsed.split(",") if x.strip()}
    else:
        symptoms = {}

    # Accept common historical aliases used by the old project and imported data.
    aliases = {
        "convulsion": "convulsions",
        "fits": "convulsions",
        "unconscious": "loss_of_consciousness",
        "unconsciousness": "loss_of_consciousness",
        "heavy_vaginal_bleeding": "heavy_bleeding",
        "bleeding": "vaginal_bleeding",
    }
    for old_key, new_key in aliases.items():
        if symptoms.get(old_key):
            symptoms[new_key] = True

    def level(prob: float | None, high: float = .70, moderate: float = .40) -> str:
        if prob is None:
            return "Pending"
        if prob >= high:
            return "High"
        if prob >= moderate:
            return "Moderate"
        return "Low"

    pre_prob = a.get("preeclampsia_severe_features_risk")
    pre_level = level(pre_prob, .65, .35)
    hb = lab.get("haemoglobin")
    if hb is None:
        anemia_level = "Pending"
    elif hb < 7:
        anemia_level = "High"
    elif hb < 11:
        anemia_level = "Moderate"
    else:
        anemia_level = "Low"
    sys = reading.get("systolic_bp_mmhg") or anc.get("systolic_bp")
    dia = reading.get("diastolic_bp_mmhg") or anc.get("diastolic_bp")
    severe_bp = bool(sys and dia and (float(sys) >= 160 or float(dia) >= 110))
    neuro = any(bool(symptoms.get(k)) for k in ["convulsions", "seizure", "loss_of_consciousness", "blurred_vision", "severe_headache"])
    eclampsia_level = "High" if severe_bp and neuro else ("Moderate" if severe_bp or neuro else "Low")
    bleeding = any(bool(symptoms.get(k)) for k in ["vaginal_bleeding", "heavy_bleeding", "antepartum_bleeding"])
    aph_level = "High" if bleeding else "Low"
    pph_level = "Pending" if (db.query_one("SELECT pregnancy_status FROM beneficiaries WHERE patient_id=?", (patient_id,)) or {}).get("pregnancy_status") == "Active" else ("High" if bleeding else "Low")
    glucose = lab.get("blood_glucose")
    gdm_level = "Pending" if glucose is None else ("High" if float(glucose) >= 200 else "Moderate" if float(glucose) >= 140 else "Low")

    labels_en = {
        "Preeclampsia": {
            "High": "Preeclampsia warning signs detected - doctor review needed",
            "Moderate": "Some preeclampsia-related indicators need review",
            "Low": "No current preeclampsia model warning",
            "Pending": "Preeclampsia assessment pending",
        },
        "Severe anaemia": {
            "High": "Severe anaemia warning - urgent clinical review needed",
            "Moderate": "Low haemoglobin pattern - follow-up and prescribed supplements needed",
            "Low": "No current severe anaemia warning",
            "Pending": "Anaemia assessment pending",
        },
        "Eclampsia": {
            "High": "Eclampsia danger signs possible - emergency review needed",
            "Moderate": "Blood-pressure or neurological warning requires prompt review",
            "Low": "No current eclampsia danger-rule trigger",
            "Pending": "Eclampsia assessment pending",
        },
        "Antepartum haemorrhage": {
            "High": "Bleeding danger sign reported - immediate care required",
            "Low": "No current bleeding danger sign recorded",
            "Pending": "Bleeding-risk assessment pending",
        },
        "Postpartum haemorrhage": {
            "High": "Post-delivery bleeding warning recorded",
            "Low": "No current postpartum bleeding warning",
            "Pending": "Applicable after delivery; currently monitored as a safety rule",
        },
        "Gestational diabetes": {
            "High": "Very high glucose value - urgent clinical review needed",
            "Moderate": "Raised glucose value - confirmatory clinical testing needed",
            "Low": "No current glucose warning",
            "Pending": "Glucose test result is not available",
        },
    }
    labels_hi = {
        "Preeclampsia": {"High":"प्री-एक्लेम्पसिया के चेतावनी संकेत मिले - डॉक्टर की जाँच आवश्यक","Moderate":"कुछ प्री-एक्लेम्पसिया संकेतों की समीक्षा आवश्यक","Low":"फिलहाल प्री-एक्लेम्पसिया मॉडल चेतावनी नहीं","Pending":"प्री-एक्लेम्पसिया मूल्यांकन लंबित"},
        "Severe anaemia": {"High":"गंभीर एनीमिया चेतावनी - तुरंत चिकित्सकीय समीक्षा आवश्यक","Moderate":"हीमोग्लोबिन कम है - फॉलो-अप और निर्धारित सप्लीमेंट आवश्यक","Low":"फिलहाल गंभीर एनीमिया चेतावनी नहीं","Pending":"एनीमिया मूल्यांकन लंबित"},
        "Eclampsia": {"High":"एक्लेम्पसिया के खतरे के संकेत संभव - आपात जाँच आवश्यक","Moderate":"रक्तचाप या तंत्रिका संबंधी चेतावनी की शीघ्र समीक्षा आवश्यक","Low":"फिलहाल एक्लेम्पसिया खतरा नियम सक्रिय नहीं","Pending":"एक्लेम्पसिया मूल्यांकन लंबित"},
        "Antepartum haemorrhage": {"High":"रक्तस्राव का खतरे का संकेत - तुरंत देखभाल आवश्यक","Low":"फिलहाल गर्भावस्था रक्तस्राव संकेत दर्ज नहीं","Pending":"रक्तस्राव जोखिम मूल्यांकन लंबित"},
        "Postpartum haemorrhage": {"High":"प्रसव के बाद रक्तस्राव चेतावनी दर्ज","Low":"फिलहाल प्रसवोत्तर रक्तस्राव चेतावनी नहीं","Pending":"प्रसव के बाद लागू; अभी सुरक्षा नियम के रूप में निगरानी"},
        "Gestational diabetes": {"High":"रक्त शर्करा बहुत अधिक - तुरंत चिकित्सकीय समीक्षा आवश्यक","Moderate":"रक्त शर्करा बढ़ी है - पुष्टि जाँच आवश्यक","Low":"फिलहाल ग्लूकोज़ चेतावनी नहीं","Pending":"ग्लूकोज़ जाँच उपलब्ध नहीं"},
    }
    conditions = [
        ("Preeclampsia", pre_level, pre_prob, "ML + clinical context"),
        ("Severe anaemia", anemia_level, a.get("anemia_cbc_risk"), "Hb threshold + CBC model"),
        ("Eclampsia", eclampsia_level, None, "Transparent danger-sign rule"),
        ("Antepartum haemorrhage", aph_level, None, "Transparent bleeding rule"),
        ("Postpartum haemorrhage", pph_level, None, "Transparent post-delivery safety rule"),
        ("Gestational diabetes", gdm_level, None, "Glucose guideline rule"),
    ]
    label_set = labels_hi if lang == "hi" else labels_en
    condition_hi = {
        "Preeclampsia": "प्री-एक्लेम्पसिया",
        "Severe anaemia": "गंभीर एनीमिया",
        "Eclampsia": "एक्लेम्पसिया",
        "Antepartum haemorrhage": "प्रसव-पूर्व रक्तस्राव",
        "Postpartum haemorrhage": "प्रसवोत्तर रक्तस्राव",
        "Gestational diabetes": "गर्भकालीन मधुमेह",
    }
    level_hi = {"Low": "कम", "Moderate": "मध्यम", "High": "उच्च", "Critical": "गंभीर", "Pending": "लंबित"}
    output = []
    for name, lvl, prob, method in conditions:
        output.append({
            "condition": condition_hi.get(name, name) if lang == "hi" else name,
            "condition_key": name,
            "level": lvl,
            "level_label": level_hi.get(lvl, lvl) if lang == "hi" else lvl,
            "probability": prob,
            "explanation": label_set[name].get(lvl, label_set[name].get("Pending")),
            "method": method,
        })
    return output


def patient_resources(patient_id: str) -> list[dict[str, Any]]:
    rows = db.query("SELECT * FROM patient_resources WHERE patient_id=? ORDER BY resource_name", (patient_id,))
    if rows:
        return rows
    n = db.query_one("SELECT * FROM nutrition_recommendations WHERE patient_id=? ORDER BY created_at DESC LIMIT 1", (patient_id,)) or {}
    resources = []
    if n.get("iron_priority") not in {None, "Routine", "Low", "Not evaluated"}:
        resources.append({"resource_name":"IFA tablets","quantity":"30 tablets","status":"Recommended","allotted_at":n.get("created_at")})
    if n.get("calcium_status"):
        resources.append({"resource_name":"Calcium tablets","quantity":"30 tablets","status":"Recommended","allotted_at":n.get("created_at")})
    if n.get("nutrition_kit_priority") in {"High","Urgent"}:
        resources.append({"resource_name":"Nutrition kit","quantity":"1 kit","status":"Pending allocation","allotted_at":n.get("created_at")})
    return resources
