from __future__ import annotations

from typing import Any

from services import database_service as db

SCHEMES: dict[str, dict[str, dict[str, str]]] = {
    "PMMVY": {
        "en": {
            "name": "Pradhan Mantri Matru Vandana Yojana (PMMVY)",
            "benefit": "Conditional maternity benefit support, subject to the current official eligibility and instalment rules.",
            "criteria": "Pregnancy order, registration, Aadhaar/bank details and other official conditions must be verified on the authorised portal.",
            "next": "Upload pregnancy registration, identity and bank-supporting documents for ASHA verification.",
        },
        "hi": {
            "name": "प्रधानमंत्री मातृ वंदना योजना (PMMVY)",
            "benefit": "वर्तमान आधिकारिक पात्रता और किस्त नियमों के अधीन मातृत्व लाभ सहायता।",
            "criteria": "गर्भावस्था क्रम, पंजीकरण, आधार/बैंक विवरण और अन्य आधिकारिक शर्तों का अधिकृत पोर्टल पर सत्यापन आवश्यक है।",
            "next": "गर्भावस्था पंजीकरण, पहचान और बैंक संबंधी दस्तावेज़ ASHA सत्यापन के लिए अपलोड करें।",
        },
    },
    "JSY": {
        "en": {
            "name": "Janani Suraksha Yojana (JSY)",
            "benefit": "Conditional assistance that supports institutional delivery and access to safe-motherhood services.",
            "criteria": "Eligibility varies by state, beneficiary category and current programme rules; official verification is required.",
            "next": "Confirm the institutional-delivery plan and applicable state criteria with the assigned ASHA worker.",
        },
        "hi": {
            "name": "जननी सुरक्षा योजना (JSY)",
            "benefit": "संस्थागत प्रसव और सुरक्षित मातृत्व सेवाओं तक पहुँच के लिए शर्ताधारित सहायता।",
            "criteria": "पात्रता राज्य, लाभार्थी वर्ग और वर्तमान कार्यक्रम नियमों के अनुसार बदलती है; आधिकारिक सत्यापन आवश्यक है।",
            "next": "निर्धारित ASHA कार्यकर्ता से संस्थागत प्रसव योजना और लागू राज्य शर्तों की पुष्टि करें।",
        },
    },
    "JSSK": {
        "en": {
            "name": "Janani Shishu Suraksha Karyakram (JSSK)",
            "benefit": "Zero-expense entitlements at eligible public facilities, including specified medicines, diagnostics, diet, blood and transport services where applicable.",
            "criteria": "This is a service entitlement linked to care at an eligible public health institution, not a cash-benefit prediction.",
            "next": "Confirm the selected public facility and available entitlement package with the care team.",
        },
        "hi": {
            "name": "जननी शिशु सुरक्षा कार्यक्रम (JSSK)",
            "benefit": "पात्र सरकारी स्वास्थ्य संस्थानों में लागू नियमों के अनुसार दवाइयाँ, जाँच, आहार, रक्त और परिवहन सहित शून्य-व्यय सेवाएँ।",
            "criteria": "यह पात्र सरकारी स्वास्थ्य संस्था में सेवा लेने से जुड़ा अधिकार है, नकद लाभ की भविष्यवाणी नहीं।",
            "next": "चयनित सरकारी सुविधा और उपलब्ध सेवा पैकेज की देखभाल टीम से पुष्टि करें।",
        },
    },
    "PMSMA": {
        "en": {
            "name": "Pradhan Mantri Surakshit Matritva Abhiyan (PMSMA)",
            "benefit": "Assured quality antenatal assessment at designated public facilities on notified PMSMA clinic days.",
            "criteria": "Primarily relevant after the first trimester; facility schedule and clinical eligibility must be confirmed locally.",
            "next": "Ask the ASHA worker for the nearest notified PMSMA clinic and appointment date.",
        },
        "hi": {
            "name": "प्रधानमंत्री सुरक्षित मातृत्व अभियान (PMSMA)",
            "benefit": "निर्धारित सरकारी स्वास्थ्य संस्थानों में अधिसूचित PMSMA दिवसों पर गुणवत्तापूर्ण ANC जाँच।",
            "criteria": "मुख्य रूप से पहली तिमाही के बाद प्रासंगिक; सुविधा कार्यक्रम और चिकित्सकीय पात्रता स्थानीय स्तर पर सत्यापित होती है।",
            "next": "निकटतम PMSMA क्लिनिक और तिथि के लिए ASHA कार्यकर्ता से पूछें।",
        },
    },
    "SUMAN": {
        "en": {
            "name": "Surakshit Matritva Aashwasan (SUMAN)",
            "benefit": "Assured respectful, dignified and zero-expense maternal and newborn services at eligible public facilities.",
            "criteria": "The applicable service package depends on an eligible public facility and the current SUMAN implementation status.",
            "next": "Verify the nearest SUMAN-compliant facility with the assigned care team.",
        },
        "hi": {
            "name": "सुरक्षित मातृत्व आश्वासन (SUMAN)",
            "benefit": "पात्र सरकारी स्वास्थ्य संस्थानों में सम्मानजनक, गरिमापूर्ण और शून्य-व्यय मातृ एवं नवजात सेवाएँ।",
            "criteria": "लागू सेवा पैकेज पात्र सरकारी सुविधा और वर्तमान SUMAN कार्यान्वयन स्थिति पर निर्भर है।",
            "next": "निर्धारित देखभाल टीम से निकटतम SUMAN-अनुरूप सुविधा की पुष्टि करें।",
        },
    },
}


def metadata(scheme_name: str, lang: str = "en") -> dict[str, str]:
    record = SCHEMES.get(str(scheme_name).upper())
    if not record:
        return {
            "name": str(scheme_name),
            "benefit": "Benefit information requires official verification.",
            "criteria": "Eligibility requires official verification.",
            "next": "Contact the assigned ASHA worker.",
        }
    return record["hi" if lang == "hi" else "en"]


def friendly_eligibility(row: dict[str, Any], lang: str = "en") -> str:
    scheme = str(row.get("scheme_name") or "").upper()
    status = str(row.get("eligibility_status") or "Verification Pending")
    if lang == "hi":
        mapping = {
            "Eligible": "प्रारंभिक रूप से पात्र — आधिकारिक सत्यापन आवश्यक",
            "Potentially Eligible": "संभावित रूप से पात्र — दस्तावेज़/नियम सत्यापन आवश्यक",
            "More Information Required": "अधिक जानकारी आवश्यक",
            "Not Eligible": "वर्तमान दर्ज जानकारी के आधार पर पात्र नहीं",
            "Not Currently Due": "अभी लागू नहीं — गर्भावस्था चरण या सेवा समय की पुष्टि करें",
            "Service Entitlement Identified": "पात्र सरकारी सुविधा में सेवा अधिकार पहचाना गया",
        }
        if scheme in {"JSSK", "SUMAN"} and status not in {"Not Eligible", "Not Currently Due"}:
            return "पात्र सरकारी सुविधा में सेवा अधिकार लागू हो सकता है"
        return mapping.get(status, status)
    if scheme in {"JSSK", "SUMAN"} and status not in {"Not Eligible", "Not Currently Due"}:
        return "Service entitlement identified — confirm the selected eligible public facility"
    mapping = {
        "Eligible": "Preliminarily eligible — official verification required",
        "Potentially Eligible": "Potentially eligible — document/rule verification required",
        "More Information Required": "More information required",
        "Not Eligible": "Not eligible based on the currently recorded information",
        "Not Currently Due": "Not currently due — confirm pregnancy stage or service schedule",
        "Service Entitlement Identified": "Service entitlement identified — facility confirmation required",
    }
    return mapping.get(status, status)


def applications_for_patient(patient_id: str, lang: str = "en") -> list[dict[str, Any]]:
    return db.query("SELECT * FROM scheme_applications WHERE patient_id=? ORDER BY scheme_name", (patient_id,))

# Backward-compatible, readable service names used by the UI.
def scheme_info(scheme_name: str, lang: str = "en") -> dict[str, str]:
    return metadata(scheme_name, lang)
