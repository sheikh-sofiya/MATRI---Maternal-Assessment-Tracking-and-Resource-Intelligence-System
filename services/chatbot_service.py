from __future__ import annotations

from typing import Any

from services import database_service as db
from services.assessment_service import patient_snapshot
from services.hospital_service import assigned_hospital
from utils.formatters import format_dt

DANGER_EN = (
    "Severe bleeding, convulsions, unconsciousness, severe breathlessness, chest pain, "
    "very high blood-pressure symptoms, or markedly reduced fetal movement require urgent medical attention. "
    "Contact your assigned care team and emergency service immediately."
)
DANGER_HI = (
    "अधिक रक्तस्राव, दौरे, बेहोशी, गंभीर साँस की तकलीफ़, सीने में दर्द, बहुत अधिक रक्तचाप के लक्षण "
    "या भ्रूण की गति बहुत कम होने पर तुरंत चिकित्सा सहायता लें। अपनी निर्धारित देखभाल टीम और आपात सेवा से तुरंत संपर्क करें।"
)

FOOD_HI = {
    "spinach": "पालक",
    "amaranth leaves": "चौलाई के पत्ते",
    "lentils": "दालें",
    "chickpeas": "चना",
    "rajma": "राजमा",
    "sesame seeds": "तिल",
    "dates": "खजूर",
    "jaggery in moderation": "सीमित मात्रा में गुड़",
    "guava": "अमरूद",
    "orange or lemon with meals": "भोजन के साथ संतरा या नींबू",
    "milk": "दूध",
    "curd": "दही",
    "paneer": "पनीर",
    "ragi": "रागी",
    "soybean": "सोयाबीन",
    "tofu": "टोफू",
    "green leafy vegetables": "हरी पत्तेदार सब्जियाँ",
    "moong dal": "मूंग दाल",
    "masoor dal": "मसूर दाल",
    "chana": "चना",
    "groundnuts": "मूंगफली",
    "whole grains": "साबुत अनाज",
    "seasonal vegetables": "मौसमी सब्जियाँ",
    "seasonal fruits": "मौसमी फल",
    "pulses": "दालें",
    "adequate safe water": "पर्याप्त सुरक्षित पानी",
    "eggs": "अंडे",
    "fish": "मछली",
    "chicken where acceptable": "स्वीकार्य होने पर चिकन",
}

BASE_BENEFICIARY_QUESTIONS = {
    "en": [
        "What do my latest health readings indicate?",
        "Why is my current risk level shown?",
        "When is my next ANC visit?",
        "What should I eat based on my latest report?",
        "Who is my assigned ASHA worker?",
        "Which hospital is assigned to me?",
        "What is my scheme application status?",
        "What pregnancy danger signs should I not ignore?",
    ],
    "hi": [
        "मेरी नवीनतम स्वास्थ्य रीडिंग क्या दर्शाती हैं?",
        "मेरा वर्तमान जोखिम स्तर ऐसा क्यों है?",
        "मेरी अगली ANC विज़िट कब है?",
        "मेरी नवीनतम रिपोर्ट के अनुसार मुझे क्या खाना चाहिए?",
        "मेरी निर्धारित आशा कार्यकर्ता कौन हैं?",
        "मेरे लिए कौन-सा अस्पताल निर्धारित है?",
        "मेरे योजना आवेदन की स्थिति क्या है?",
        "गर्भावस्था के किन खतरे के संकेतों को नज़रअंदाज़ नहीं करना चाहिए?",
    ],
}

NO_ASSESSMENT_QUESTIONS = {
    "en": [
        "When is my first health assessment scheduled?",
        "Who is my assigned ASHA worker?",
        "Which hospital is assigned to me?",
        "What information is required for my first ANC visit?",
        "How can I record a smartwatch assessment?",
        "What pregnancy danger signs should I not ignore?",
    ],
    "hi": [
        "मेरी पहली स्वास्थ्य जाँच कब निर्धारित है?",
        "मेरी निर्धारित आशा कार्यकर्ता कौन हैं?",
        "मेरे लिए कौन-सा अस्पताल निर्धारित है?",
        "मेरी पहली ANC जाँच के लिए कौन-सी जानकारी आवश्यक है?",
        "मैं स्मार्टवॉच स्वास्थ्य जाँच कैसे रिकॉर्ड करूँ?",
        "गर्भावस्था के किन खतरे के संकेतों को नज़रअंदाज़ नहीं करना चाहिए?",
    ],
}

HIGH_RISK_QUESTIONS = {
    "en": [
        "Why has my risk level increased?",
        "Which latest readings require attention?",
        "What should I do before speaking to my doctor?",
        "Has my ASHA worker been notified?",
        "Which nearby hospital can manage my condition?",
        "What symptoms require immediate medical attention?",
    ],
    "hi": [
        "मेरा जोखिम स्तर क्यों बढ़ा है?",
        "मेरी कौन-सी नवीनतम रीडिंग पर ध्यान देना आवश्यक है?",
        "डॉक्टर से बात करने से पहले मुझे क्या करना चाहिए?",
        "क्या मेरी आशा कार्यकर्ता को सूचना भेजी गई है?",
        "मेरे पास कौन-सा अस्पताल मेरी स्थिति का उपचार कर सकता है?",
        "किन लक्षणों में तुरंत चिकित्सा सहायता लेनी चाहिए?",
    ],
}

EMERGENCY_QUESTIONS = {
    "en": [
        "Has my critical alert been sent?",
        "Who has received my emergency notification?",
        "Which hospital should I go to now?",
        "What is the ambulance contact number?",
        "Can I open directions to the hospital?",
        "What is the current status of my emergency case?",
    ],
    "hi": [
        "क्या मेरी गंभीर स्वास्थ्य चेतावनी भेज दी गई है?",
        "मेरी आपातकालीन सूचना किन लोगों को भेजी गई है?",
        "मुझे अभी किस अस्पताल जाना चाहिए?",
        "एम्बुलेंस का संपर्क नंबर क्या है?",
        "क्या मैं अस्पताल का रास्ता खोल सकती हूँ?",
        "मेरी आपातकालीन स्थिति की वर्तमान स्थिति क्या है?",
    ],
}

WORKER_QUESTIONS = {
    "en": [
        "Which of my patients are currently critical?",
        "Who may miss the next ANC visit?",
        "Which patients need iron or calcium support?",
        "Which visits are due today?",
        "Which scheme documents are incomplete?",
        "Which alerts are unresolved?",
    ],
    "hi": [
        "मेरे कौन-से रोगी अभी गंभीर हैं?",
        "किस रोगी की अगली ANC विज़िट छूटने की संभावना है?",
        "किन रोगियों को आयरन या कैल्शियम सहायता चाहिए?",
        "आज किनकी विज़िट देय है?",
        "किन योजना दस्तावेज़ों में कमी है?",
        "कौन-से अलर्ट अभी अनसुलझे हैं?",
    ],
}

OFFICIAL_QUESTIONS = {
    "en": [
        "Which region has the most high-risk patients?",
        "How many critical alerts remain unresolved?",
        "Which ASHA worker has the highest workload?",
        "What are the main ANC-skip reasons?",
        "Which region has the largest resource shortage?",
        "What is the average distance to a facility?",
    ],
    "hi": [
        "किस क्षेत्र में सबसे अधिक उच्च-जोखिम रोगी हैं?",
        "कितने गंभीर अलर्ट अभी अनसुलझे हैं?",
        "किस आशा कार्यकर्ता पर सबसे अधिक कार्यभार है?",
        "ANC चूक के मुख्य कारण क्या हैं?",
        "किस क्षेत्र में संसाधन की सबसे बड़ी कमी है?",
        "स्वास्थ्य सुविधा की औसत दूरी कितनी है?",
    ],
}


def suggested_questions(role: str, language: str = "en", entity_id: str | None = None) -> list[str]:
    language = language if language in {"en", "hi"} else "en"
    if role == "beneficiary" and entity_id:
        try:
            snapshot = patient_snapshot(entity_id)
            if snapshot.get("emergency"):
                return EMERGENCY_QUESTIONS[language]
            assessment = snapshot.get("assessment")
            if not assessment:
                return NO_ASSESSMENT_QUESTIONS[language]
            if assessment.get("overall_risk") in {"Moderate", "High", "Critical"}:
                return HIGH_RISK_QUESTIONS[language]
        except Exception:
            pass
    if role == "beneficiary":
        return BASE_BENEFICIARY_QUESTIONS[language]
    if role == "field_worker":
        return WORKER_QUESTIONS[language]
    return OFFICIAL_QUESTIONS[language]


def _contains(q: str, *terms: str) -> bool:
    q = q.lower()
    return any(t.lower() in q for t in terms)


def _hi_foods(raw: str) -> str:
    foods = [x.strip() for x in raw.replace("|", ";").split(";") if x.strip()]
    return ", ".join(FOOD_HI.get(f.lower(), f) for f in foods)


def beneficiary_answer(patient_id: str, question: str, language: str = "en") -> str:
    s = patient_snapshot(patient_id)
    p, r, a, lab, anc = s["patient"], s["reading"], s["assessment"], s["lab"], s["anc"]
    ass = s["assignment"]
    hosp = s["hospital"] or assigned_hospital(patient_id)
    emergency = s["emergency"]
    q = question.strip().lower()
    hi = language == "hi"

    if _contains(q, "danger", "emergency symptoms", "खतरे", "तुरंत चिकित्सा", "लक्षण"):
        return DANGER_HI if hi else DANGER_EN

    if _contains(q, "first health assessment", "पहली स्वास्थ्य जाँच", "smartwatch assessment", "स्मार्टवॉच स्वास्थ्य जाँच"):
        task = db.query_one(
            "SELECT due_date,status FROM tasks WHERE patient_id=? AND task_type='Complete first assessment' ORDER BY due_date LIMIT 1",
            (patient_id,),
        )
        due = task["due_date"] if task else "not yet scheduled"
        if hi:
            return (
                f"आपकी पहली स्वास्थ्य जाँच की सुझाई गई तारीख {due} है। डैशबोर्ड पर ‘स्वास्थ्य मूल्यांकन शुरू करें’ चुनें, "
                "तैयारी निर्देश पढ़ें और केवल तैयार होने पर सिम्युलेटेड रीडिंग शुरू करें। यदि कोई क्लिनिकल रिपोर्ट उपलब्ध नहीं है, "
                "तो जोखिम स्थिति ‘मूल्यांकन लंबित’ रह सकती है।"
            )
        return (
            f"Your suggested first health-assessment date is {due}. Select ‘Start Health Assessment’ on the dashboard, "
            "follow the preparation instructions and begin the clearly labelled simulated reading only when ready. "
            "If required clinical reports are unavailable, the result may remain Assessment Pending."
        )

    if _contains(q, "information is required", "पहली anc", "required for my first"):
        return (
            "पहली ANC जाँच में गर्भावस्था सप्ताह, रक्तचाप, वजन, हीमोग्लोबिन, रक्त शर्करा, मूत्र प्रोटीन/शर्करा, लक्षण, पिछली गर्भावस्था और दवा/सप्लीमेंट जानकारी दर्ज की जाती है। अज्ञात मान अनुमानित नहीं किए जाते।"
            if hi
            else "The first ANC record should capture pregnancy week, blood pressure, weight, haemoglobin, blood glucose, urine protein/glucose, symptoms, previous pregnancy history and prescribed medicine/supplement information. Unknown values are not guessed."
        )

    if _contains(q, "latest", "reading", "रीडिंग", "vital", "health readings", "कौन-सी नवीनतम"):
        if not r:
            return (
                "अभी कोई स्वास्थ्य रीडिंग उपलब्ध नहीं है। पहला मूल्यांकन रिकॉर्ड करें या अपनी आशा कार्यकर्ता से सहायता लें।"
                if hi
                else "No health reading is available yet. Record the first assessment or contact your assigned ASHA worker for help."
            )
        bp = f"{int(r['systolic_bp_mmhg'])}/{int(r['diastolic_bp_mmhg'])} mmHg"
        risk = a["overall_risk"] if a else "Assessment Pending"
        source = r.get("source") or "Recorded source unavailable"
        if hi:
            return (
                f"{format_dt(r['recorded_at'])} की नवीनतम रीडिंग में हृदय गति {int(r['heart_rate_bpm'])} bpm, SpO₂ {int(r['spo2_percent'])}%, "
                f"रक्तचाप {bp} और तापमान {float(r['body_temperature_f']):.1f}°F है। स्रोत: {source}। संयुक्त जोखिम स्तर {risk} है। "
                "अगला कदम: निर्धारित ANC/देखभाल टीम की सलाह का पालन करें; गंभीर लक्षण होने पर तुरंत सहायता लें। यह स्क्रीनिंग अनुमान है, अंतिम निदान नहीं।"
            )
        return (
            f"Your latest reading from {format_dt(r['recorded_at'])} shows heart rate {int(r['heart_rate_bpm'])} bpm, SpO₂ {int(r['spo2_percent'])}%, "
            f"blood pressure {bp}, and temperature {float(r['body_temperature_f']):.1f}°F. Source: {source}. The combined risk level is {risk}. "
            "Next step: follow the scheduled ANC/care-team advice and seek urgent help for danger symptoms. This is a screening estimate, not a confirmed diagnosis."
        )

    if _contains(q, "risk", "जोखिम", "why", "क्यों बढ़ा"):
        if not a:
            return (
                "आवश्यक क्लिनिकल माप उपलब्ध होने के बाद जोखिम मूल्यांकन दिखेगा। अभी अपनी पहली ANC/स्वास्थ्य जाँच पूरी करें।"
                if hi
                else "Risk assessment will appear after the required clinical measurements are available. Complete the first ANC/health assessment next."
            )
        factors: list[str] = []
        if r and r.get("systolic_bp_mmhg") is not None and r["systolic_bp_mmhg"] >= 140:
            factors.append("blood pressure")
        if lab and lab.get("haemoglobin") is not None and lab["haemoglobin"] < 11:
            factors.append("haemoglobin")
        if a.get("preeclampsia_severe_features_risk") and a["preeclampsia_severe_features_risk"] >= 0.6:
            factors.append("platelet/liver/kidney screening pattern")
        if a.get("anc_skip_probability") and a["anc_skip_probability"] >= 0.55:
            factors.append("ANC attendance-support estimate")
        text = ", ".join(factors) if factors else "the combined current and historical data"
        if hi:
            return (
                f"आपका वर्तमान जोखिम स्तर {a['overall_risk']} है। मूल्यांकन समय {format_dt(a['assessment_time'])} है। ध्यान योग्य कारक: {text}। "
                "अगला कदम: अपनी आशा कार्यकर्ता/डॉक्टर से रिकॉर्ड की समीक्षा कराएँ। यह जोखिम अनुमान है, पुष्टि किया हुआ निदान नहीं।"
            )
        return (
            f"Your current risk level is {a['overall_risk']}. The assessment was generated at {format_dt(a['assessment_time'])}. "
            f"Factors requiring attention are {text}. Next step: review the record with your ASHA worker/doctor. This is a risk estimate, not a confirmed diagnosis."
        )

    if _contains(q, "anc", "visit", "विज़िट", "जाँच"):
        if not anc:
            return (
                "पहली ANC विज़िट अभी रिकॉर्ड नहीं हुई है। अपनी निर्धारित आशा कार्यकर्ता से संपर्क करके विज़िट तय करें।"
                if hi
                else "No ANC visit has been recorded yet. Contact your assigned ASHA worker to schedule it."
            )
        if hi:
            return (
                f"आपकी नवीनतम ANC विज़िट {anc['visit_date']} को हुई थी और अगली विज़िट {anc['next_visit_date']} को निर्धारित है। प्रदाता: {anc['provider_name']}। "
                "विज़िट न छूटे; नई समस्या या खतरे का लक्षण होने पर निर्धारित तारीख की प्रतीक्षा न करें।"
            )
        return (
            f"Your latest ANC visit was on {anc['visit_date']}, and the next visit is scheduled for {anc['next_visit_date']}. Provider: {anc['provider_name']}. "
            "Do not miss the visit, and do not wait for the scheduled date if a new danger symptom occurs."
        )

    if _contains(q, "eat", "food", "diet", "खाना", "भोजन", "पोषण"):
        n = s["nutrition"]
        if not n:
            return (
                "व्यक्तिगत पोषण सुझाव के लिए नवीनतम लैब रिपोर्ट और मूल्यांकन आवश्यक हैं। तब तक सामान्य संतुलित गर्भावस्था आहार लें और निर्धारित सप्लीमेंट जारी रखें।"
                if hi
                else "Latest lab reports and an assessment are required for personalized nutrition guidance. Until then, use general balanced pregnancy guidance and continue prescribed supplements."
            )
        foods = _hi_foods(n["recommended_foods"]) if hi else n["recommended_foods"].replace(";", ", ")
        if hi:
            return (
                f"{n['created_at']} की नवीनतम जानकारी और आपकी {p.get('food_preference')} भोजन पसंद के अनुसार सुझाए गए खाद्य पदार्थ हैं: {foods}। "
                f"कारण: {n['recommendation_reason']}। एलर्जी रिकॉर्ड: {p.get('allergies') or 'रिकॉर्ड नहीं'}। यह सलाह डॉक्टर द्वारा निर्धारित सप्लीमेंट का विकल्प नहीं है।"
            )
        return (
            f"Based on the recommendation saved at {n['created_at']} and your {p.get('food_preference')} preference, suggested foods include: {foods}. "
            f"Reason: {n['recommendation_reason']}. Recorded allergies: {p.get('allergies') or 'none recorded'}. This guidance does not replace prescribed supplements."
        )

    if _contains(q, "asha", "worker", "आशा", "notified", "सूचना"):
        if not ass or not ass.get("worker_name"):
            return "आशा कार्यकर्ता का असाइनमेंट अभी लंबित है।" if hi else "ASHA worker assignment is still pending."
        unread_alert = db.query_one(
            "SELECT COUNT(*) n FROM notifications WHERE recipient_type='field_worker' AND recipient_id=? AND patient_id=? AND is_read=0",
            (ass.get("worker_id"), patient_id),
        )["n"]
        if hi:
            return f"आपकी निर्धारित आशा कार्यकर्ता {ass['worker_name']} हैं। संपर्क: {ass['worker_phone']}। आपके रिकॉर्ड से संबंधित {unread_alert} अपठित सूचना उनके इन-ऐप पैनल में है।"
        return f"Your assigned ASHA worker is {ass['worker_name']}. Contact: {ass['worker_phone']}. Their in-app panel currently has {unread_alert} unread notification(s) linked to your record."

    if _contains(q, "hospital", "अस्पताल", "directions", "रास्ता", "ambulance", "एम्बुलेंस"):
        if not hosp:
            return "अस्पताल डेटा उपलब्ध नहीं है।" if hi else "Hospital information is not available."
        contact = hosp.get("emergency_contact") or hosp.get("primary_contact") or "source record does not provide a number"
        ambulance = hosp.get("ambulance_contact") or "108 (project emergency fallback)"
        services = []
        if hosp.get("obstetric_services_flag"):
            services.append("obstetric care")
        if hosp.get("blood_bank_flag"):
            services.append("blood bank")
        if hosp.get("operation_theatre_flag"):
            services.append("operation theatre")
        if hi:
            return (
                f"आपके लिए निर्धारित सुविधा {hosp['hospital_name']} है, दूरी लगभग {hosp.get('distance_km','—')} किमी और अनुमानित यात्रा समय {hosp.get('estimated_travel_minutes','—')} मिनट है। "
                f"अस्पताल संपर्क: {contact}; एम्बुलेंस संपर्क: {ambulance}; उपलब्ध क्षमता: {', '.join(services) or 'स्रोत में निर्दिष्ट नहीं'}। "
                "डैशबोर्ड के Map/Directions बटन सहेजे गए निर्देशांकों का उपयोग करते हैं।"
            )
        return (
            f"Your assigned facility is {hosp['hospital_name']}, approximately {hosp.get('distance_km','—')} km away with estimated travel time {hosp.get('estimated_travel_minutes','—')} minutes. "
            f"Hospital contact: {contact}; ambulance contact: {ambulance}; capability: {', '.join(services) or 'not specified in source'}. "
            "Use the dashboard Map/Directions buttons, which use the stored coordinates."
        )

    if _contains(q, "scheme", "योजना", "application", "आवेदन"):
        rows = db.query(
            "SELECT scheme_name,eligibility_status,application_status,missing_documents,updated_at FROM scheme_applications WHERE patient_id=?",
            (patient_id,),
        )
        if not rows:
            return "कोई योजना स्क्रीनिंग उपलब्ध नहीं है।" if hi else "No scheme screening is available."
        summary = "; ".join(f"{x['scheme_name']}: {x['application_status']}" for x in rows)
        missing = [f"{x['scheme_name']}: {x['missing_documents']}" for x in rows if x.get("missing_documents")]
        if hi:
            return f"आपकी योजना स्थिति: {summary}। लंबित दस्तावेज़: {'; '.join(missing) if missing else 'कोई दर्ज कमी नहीं'}। अंतिम स्वीकृति अधिकृत सरकारी प्राधिकरण द्वारा होती है।"
        return f"Your scheme status is: {summary}. Missing documents: {'; '.join(missing) if missing else 'none recorded'}. Final approval is made by the authorized government authority."

    if emergency or _contains(q, "critical alert", "emergency notification", "गंभीर स्वास्थ्य चेतावनी", "आपातकालीन सूचना", "current status"):
        if not emergency:
            return "कोई सक्रिय गंभीर केस नहीं है।" if hi else "There is no active critical case."
        recipients = db.query(
            "SELECT recipient_type,recipient_id,is_read FROM notifications WHERE patient_id=? AND notification_type='Critical Alert' ORDER BY created_at DESC",
            (patient_id,),
        )
        recipient_text = ", ".join(x["recipient_type"].replace("_", " ") for x in recipients) or "care team"
        if hi:
            return f"सक्रिय गंभीर केस {emergency['emergency_id']} की वर्तमान स्थिति {emergency['status']} है। सूचना {recipient_text} को भेजी गई है। केस तब तक खुला रहेगा जब तक उपचार और आवश्यक पुष्टि पूरी नहीं होती।"
        return f"Active critical case {emergency['emergency_id']} is currently {emergency['status']}. Notifications were sent to {recipient_text}. The case remains open until treatment and required confirmation are completed."

    return (
        "मैं आपकी नवीनतम अधिकृत स्वास्थ्य जानकारी से रीडिंग, ANC, पोषण, योजना, देखभाल टीम, अस्पताल और सक्रिय आपात स्थिति संबंधी प्रश्नों का उत्तर दे सकती हूँ।"
        if hi
        else "I can answer questions about your latest authorized readings, ANC visits, nutrition, schemes, care team, hospital and active emergency status."
    )


def worker_answer(worker_id: str, question: str, language: str = "en") -> str:
    hi = language == "hi"
    q = question.lower()
    patients = db.query(
        """SELECT b.*,ma.overall_risk,ma.anc_skip_probability,lr.haemoglobin,nr.calcium_status,
                  (SELECT COUNT(*) FROM emergency_cases e WHERE e.patient_id=b.patient_id AND e.resolution_status!='Closed') active_emergency
           FROM assignments a JOIN beneficiaries b ON b.patient_id=a.patient_id
           LEFT JOIN model_assessments ma ON ma.assessment_id=(SELECT assessment_id FROM model_assessments WHERE patient_id=b.patient_id ORDER BY assessment_time DESC LIMIT 1)
           LEFT JOIN lab_reports lr ON lr.lab_id=(SELECT lab_id FROM lab_reports WHERE patient_id=b.patient_id ORDER BY report_date DESC LIMIT 1)
           LEFT JOIN nutrition_recommendations nr ON nr.recommendation_id=(SELECT recommendation_id FROM nutrition_recommendations WHERE patient_id=b.patient_id ORDER BY created_at DESC LIMIT 1)
           WHERE a.worker_id=?""",
        (worker_id,),
    )

    if _contains(q, "scheme", "document", "incomplete", "योजना", "दस्तावेज़", "कमी"):
        rows = db.query(
            """SELECT b.patient_name,b.patient_id,s.scheme_name,s.application_status,s.missing_documents
               FROM assignments a JOIN beneficiaries b ON b.patient_id=a.patient_id
               JOIN scheme_applications s ON s.patient_id=b.patient_id
               WHERE a.worker_id=? AND (s.application_status IN ('Documents Required','Corrections Required','ASHA Verification Pending') OR COALESCE(s.missing_documents,'')!='')
               ORDER BY s.updated_at DESC LIMIT 12""",
            (worker_id,),
        )
        summary = "; ".join(f"{x['patient_name']} – {x['scheme_name']} ({x['application_status']})" for x in rows)
        if not summary:
            summary = "कोई अपूर्ण योजना दस्तावेज़ नहीं" if hi else "no incomplete scheme documents"
        return f"लंबित योजना दस्तावेज़: {summary}।" if hi else f"Pending scheme-document cases: {summary}."

    if _contains(q, "unresolved", "अनसुलझे", "alerts"):
        rows = db.query(
            """SELECT e.emergency_id,e.status,b.patient_name,b.patient_id
               FROM emergency_cases e JOIN beneficiaries b ON b.patient_id=e.patient_id
               WHERE e.worker_id=? AND e.resolution_status!='Closed' ORDER BY e.created_at DESC""",
            (worker_id,),
        )
        summary = "; ".join(f"{x['patient_name']} ({x['patient_id']}) – {x['status']}" for x in rows)
        if not summary:
            summary = "कोई नहीं" if hi else "none"
        return f"अनसुलझे गंभीर अलर्ट: {summary}।" if hi else f"Unresolved critical alerts: {summary}."

    if _contains(q, "critical", "गंभीर"):
        rows = [p for p in patients if p.get("active_emergency") or p.get("overall_risk") == "Critical"]
        names = ", ".join(f"{x['patient_name']} ({x['patient_id']})" for x in rows[:8]) or ("कोई नहीं" if hi else "none")
        return f"वर्तमान गंभीर रोगी: {names}। संबंधित केस खोलकर स्थान, संपर्क और स्थिति की जाँच करें।" if hi else f"Current critical patients: {names}. Open the related case to review location, contact and status."

    if _contains(q, "miss", "skip", "छूट", "anc"):
        rows = sorted(
            [p for p in patients if (p.get("anc_skip_probability") or 0) >= 0.55],
            key=lambda x: x.get("anc_skip_probability") or 0,
            reverse=True,
        )
        names = ", ".join(f"{x['patient_name']} ({x['anc_skip_probability']:.0%})" for x in rows[:8]) or ("कोई उच्च संभावना नहीं" if hi else "no high-probability cases")
        return f"ANC उपस्थिति सहायता की अधिक आवश्यकता वाले रोगी: {names}। यह समर्थन अनुमान है, निश्चित चूक नहीं।" if hi else f"Patients most likely to need ANC attendance support: {names}. This is a support estimate, not a certain missed visit."

    if _contains(q, "iron", "calcium", "आयरन", "कैल्शियम"):
        rows = [
            p
            for p in patients
            if (p.get("haemoglobin") is not None and p["haemoglobin"] < 11)
            or ("Improve" in str(p.get("calcium_status")))
        ]
        names = ", ".join(f"{x['patient_name']} ({x['patient_id']})" for x in rows[:10]) or ("कोई नहीं" if hi else "none")
        return f"आयरन/कैल्शियम सहायता सूची: {names}। सप्लीमेंट बदलाव डॉक्टर की सलाह से ही करें।" if hi else f"Iron/calcium support list: {names}. Supplement changes require clinical advice."

    if _contains(q, "due", "today", "आज", "visits"):
        rows = db.query(
            "SELECT t.*,b.patient_name FROM tasks t JOIN beneficiaries b ON b.patient_id=t.patient_id WHERE t.worker_id=? AND t.status='Pending' ORDER BY due_date LIMIT 10",
            (worker_id,),
        )
        names = "; ".join(f"{x['patient_name']} – {x['task_type']} ({x['due_date']})" for x in rows) or ("कोई लंबित कार्य नहीं" if hi else "no pending tasks")
        return names

    return (
        "मैं केवल आपके निर्धारित रोगियों, कार्यों, ANC सहायता जोखिम, संसाधन, योजना सत्यापन और गंभीर केस से संबंधित अधिकृत जानकारी दिखाती हूँ।"
        if hi
        else "I provide authorized information only about your assigned patients, tasks, ANC visit skip probability, resources, scheme verification and High/Critical cases."
    )


def official_answer(official_id: str, question: str, language: str = "en") -> str:
    hi = language == "hi"
    q = question.lower()
    o = db.query_one("SELECT * FROM health_officials WHERE official_id=?", (official_id,))
    if not o:
        return "अधिकृत अधिकारी रिकॉर्ड उपलब्ध नहीं है।" if hi else "The authorized official record is unavailable."
    where = "WHERE lower(b.state)=lower(?)"
    params: tuple = (o["state"],)
    if o.get("jurisdiction_level") != "State":
        where += " AND lower(b.district)=lower(?)"
        params += (o["district"],)

    if _contains(q, "critical", "unresolved", "गंभीर", "अनसुलझे"):
        row = db.query_one(
            f"SELECT COUNT(*) n FROM emergency_cases e JOIN beneficiaries b ON b.patient_id=e.patient_id {where} AND e.resolution_status!='Closed'",
            params,
        )
        return f"अभी {row['n']} गंभीर केस अनसुलझे हैं।" if hi else f"There are currently {row['n']} unresolved critical cases."

    if _contains(q, "region", "high-risk", "उच्च-जोखिम", "most"):
        rows = db.query(
            f"""SELECT b.district,COUNT(*) n FROM beneficiaries b
                JOIN model_assessments m ON m.assessment_id=(SELECT assessment_id FROM model_assessments WHERE patient_id=b.patient_id ORDER BY assessment_time DESC LIMIT 1)
                {where} AND m.overall_risk IN ('High','Critical')
                GROUP BY b.district ORDER BY n DESC""",
            params,
        )
        if not rows:
            return "कोई उच्च-जोखिम रिकॉर्ड नहीं।" if hi else "No high-risk records are available."
        return f"सबसे अधिक उच्च-जोखिम रोगी {rows[0]['district']} में हैं: {rows[0]['n']}।" if hi else f"The highest high-risk count is in {rows[0]['district']}: {rows[0]['n']} patients."

    if _contains(q, "workload", "asha", "कार्यभार", "आशा"):
        rows = db.query(
            f"""SELECT fw.worker_name,COUNT(DISTINCT a.patient_id) n
                FROM field_workers fw LEFT JOIN assignments a ON a.worker_id=fw.worker_id
                LEFT JOIN beneficiaries b ON b.patient_id=a.patient_id
                {where} GROUP BY fw.worker_id ORDER BY n DESC""",
            params,
        )
        if not rows:
            return "कार्यभार डेटा उपलब्ध नहीं।" if hi else "Workload data is unavailable."
        return f"सबसे अधिक कार्यभार {rows[0]['worker_name']} के पास है: {rows[0]['n']} लाभार्थी।" if hi else f"The highest workload is assigned to {rows[0]['worker_name']}: {rows[0]['n']} beneficiaries."

    if _contains(q, "anc-skip", "anc skip", "चूक के मुख्य", "reasons"):
        distance = db.query_one(
            f"SELECT COUNT(*) n FROM facility_assignments fa JOIN beneficiaries b ON b.patient_id=fa.patient_id {where} AND fa.distance_km>=5",
            params,
        )["n"]
        financial = db.query_one(
            f"SELECT COUNT(*) n FROM beneficiaries b {where} AND b.income_category IN ('Poorest','Poorer')",
            params,
        )["n"]
        high_support = db.query_one(
            f"""SELECT COUNT(*) n FROM beneficiaries b
                JOIN model_assessments m ON m.assessment_id=(SELECT assessment_id FROM model_assessments WHERE patient_id=b.patient_id ORDER BY assessment_time DESC LIMIT 1)
                {where} AND m.anc_skip_probability>=0.55""",
            params,
        )["n"]
        if hi:
            return f"उपलब्ध परिचालन संकेतकों में 5 किमी या अधिक दूरी वाले {distance}, निम्न आय वर्ग वाले {financial}, और उच्च ANC उपस्थिति-सहायता अनुमान वाले {high_support} लाभार्थी हैं। ये कारण-सिद्ध निष्कर्ष नहीं, सहायता-योजना संकेतक हैं।"
        return f"Available operational indicators show {distance} beneficiaries at least 5 km from the assigned facility, {financial} in lower-income categories, and {high_support} with elevated ANC attendance-support estimates. These are planning indicators, not proven causal reasons."

    if _contains(q, "resource", "shortage", "संसाधन", "कमी"):
        resource_where = "lower(state)=lower(?)"
        resource_params: tuple = (o["state"],)
        if o.get("jurisdiction_level") != "State":
            resource_where += " AND lower(district)=lower(?)"
            resource_params += (o["district"],)
        rows = db.query(
            f"""SELECT district,SUM(CASE WHEN required_quantity>available_quantity THEN required_quantity-available_quantity ELSE 0 END) shortage
                FROM resource_inventory WHERE {resource_where} GROUP BY district ORDER BY shortage DESC LIMIT 1""",
            resource_params,
        )
        if rows:
            return f"सबसे बड़ी दर्ज संसाधन कमी {rows[0]['district']} में है: {rows[0]['shortage']:.0f} इकाइयाँ।" if hi else f"The largest recorded resource shortage is in {rows[0]['district']}: {rows[0]['shortage']:.0f} units."
        return "इस क्षेत्र के लिए संसाधन इन्वेंटरी उपलब्ध नहीं है।" if hi else "Resource inventory is unavailable for this scope."

    if _contains(q, "distance", "दूरी"):
        row = db.query_one(
            f"SELECT AVG(fa.distance_km) avgd FROM facility_assignments fa JOIN beneficiaries b ON b.patient_id=fa.patient_id {where}",
            params,
        )
        avg = row.get("avgd") if row else None
        if avg is None:
            return "औसत दूरी उपलब्ध नहीं है।" if hi else "Average facility distance is unavailable."
        return f"निर्धारित सुविधा की औसत दूरी {avg:.1f} किमी है।" if hi else f"The average assigned-facility distance is {avg:.1f} km."

    return (
        "मैं आपके अधिकृत क्षेत्र के समेकित जोखिम, ANC, संसाधन, कार्यबल और गंभीर केस डेटा का उत्तर देती हूँ।"
        if hi
        else "I answer from aggregated risk, ANC, resource, workforce and critical-case data in your authorized jurisdiction."
    )


def answer(role: str, entity_id: str, question: str, language: str = "en") -> str:
    if role == "beneficiary":
        return beneficiary_answer(entity_id, question, language)
    if role == "field_worker":
        return worker_answer(entity_id, question, language)
    return official_answer(entity_id, question, language)
