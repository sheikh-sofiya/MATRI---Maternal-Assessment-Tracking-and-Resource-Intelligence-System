from __future__ import annotations

from typing import Any

import streamlit as st

from localization.translations import tr
from services import database_service as db
from services.auth_service import login, register_beneficiary, register_field_worker, register_health_official
from ui.components import brand_header
from ui.location_capture import capture_browser_location, manual_location
from utils.session_manager import login_user
from utils.validators import valid_email, valid_phone


def _text(lang: str, en: str, hi: str) -> str:
    return hi if lang == "hi" else en


def _role_options(lang: str) -> dict[str, str]:
    return {
        "beneficiary": f"🤰 {tr('beneficiary', lang)}",
        "field_worker": f"👩‍⚕️ {tr('field_worker', lang)}",
        "health_official": f"🩺 {tr('health_official', lang)}",
    }


def render_auth() -> None:
    lang = st.session_state.language
    brand_header(lang)
    st.markdown("<div style='height:.35rem'></div>", unsafe_allow_html=True)
    role_labels = _role_options(lang)
    role = st.segmented_control(
        tr("select_role", lang),
        options=list(role_labels),
        format_func=lambda value: role_labels[value],
        default=st.session_state.get("auth_role", "beneficiary"),
        key="auth_role_selector",
    )
    st.session_state.auth_role = role
    tabs = st.tabs([f"🔐 {tr('login', lang)}", f"📝 {tr('register', lang)}"])
    with tabs[0]:
        _login_panel(role, lang)
    with tabs[1]:
        if role == "beneficiary":
            _beneficiary_registration(lang)
        elif role == "field_worker":
            _worker_registration(lang)
        else:
            _official_registration(lang)


def _login_panel(role: str, lang: str) -> None:
    st.markdown(
        f"<div class='card soft-pink'><div class='card-title'>{_text(lang,'Secure role-based login','सुरक्षित भूमिका-आधारित लॉगिन')}</div>"
        f"<div class='small-note'>{_text(lang,'Use your registered account. No demonstration credentials are displayed on the login page.','अपने पंजीकृत खाते का उपयोग करें। लॉगिन पृष्ठ पर डेमो क्रेडेंशियल नहीं दिखाए जाते।')}</div></div>",
        unsafe_allow_html=True,
    )
    with st.form(f"login_form_{role}"):
        username = st.text_input(tr("username", lang))
        password = st.text_input(tr("password", lang), type="password")
        submit = st.form_submit_button(tr("login", lang), type="primary", use_container_width=True)
    if submit:
        user = login(username.strip(), password, role)
        if not user:
            st.error(tr("invalid_login", lang))
            return
        login_user(user)
        st.session_state.active_page = 0
        st.session_state.notification_panel = False
        st.rerun()


def _facility_options() -> tuple[list[str], dict[str, str]]:
    rows = db.query("SELECT facility_id,hospital_name,district FROM hospitals ORDER BY hospital_name LIMIT 500")
    ids = [r["facility_id"] for r in rows]
    labels = {r["facility_id"]: f"{r['hospital_name']} - {r['district']}" for r in rows}
    return ids, labels


def _missing(values: dict[str, Any]) -> list[str]:
    return [label for label, value in values.items() if value is None or str(value).strip() == ""]


def _beneficiary_registration(lang: str) -> None:
    st.info(
        _text(
            lang,
            "Unknown clinical measurements remain Not Recorded. MATRI never initializes missing BP, Hb, glucose or disease risk as normal.",
            "अज्ञात क्लिनिकल माप रिकॉर्ड नहीं किए गए के रूप में रहते हैं। MATRI लापता BP, Hb, ग्लूकोज़ या रोग जोखिम को सामान्य नहीं मानता।",
        )
    )
    with st.expander(_text(lang, "Capture registration location", "पंजीकरण स्थान प्राप्त करें"), expanded=False):
        gps = capture_browser_location("registration_gps", lang)
        st.caption(_text(lang, "GPS is optional at registration; manual verified coordinates can be used.", "पंजीकरण में GPS वैकल्पिक है; सत्यापित मैनुअल निर्देशांक भी उपयोग किए जा सकते हैं।"))
    with st.form("beneficiary_registration", clear_on_submit=False):
        c1, c2 = st.columns(2)
        full_name = c1.text_input(_text(lang, "Full name *", "पूरा नाम *"))
        age = c2.number_input(_text(lang, "Age *", "आयु *"), min_value=15, max_value=55, value=24, step=1)
        username = c1.text_input(f"{tr('username', lang)} *")
        password = c2.text_input(f"{tr('password', lang)} *", type="password", help=_text(lang,"Minimum 6 characters","कम से कम 6 अक्षर"))
        phone = c1.text_input(_text(lang, "Mobile number *", "मोबाइल नंबर *"), placeholder="9876543210")
        emergency = c2.text_input(_text(lang, "Emergency contact *", "आपातकालीन संपर्क *"), placeholder="9876543210")
        state = c1.text_input(_text(lang, "State *", "राज्य *"), value="Maharashtra")
        district = c2.text_input(_text(lang, "District *", "जिला *"), value="Mumbai")
        block = c1.text_input(_text(lang, "Block", "ब्लॉक"), value="Mumbai City")
        village = c2.text_input(_text(lang, "Village / ward *", "गाँव / वार्ड *"), value="Ward 3")
        pincode = c1.text_input(_text(lang, "PIN code", "पिन कोड"), placeholder="400001")
        address = c2.text_input(_text(lang, "Address", "पता"))
        week_unknown = st.checkbox(_text(lang, "Pregnancy week is not known", "गर्भावस्था सप्ताह ज्ञात नहीं है"), value=False)
        pregnancy_week = st.number_input(
            _text(lang, "Pregnancy week *", "गर्भावस्था सप्ताह *"), min_value=1, max_value=42, value=24, step=1, disabled=week_unknown
        )
        c3, c4 = st.columns(2)
        height = c3.number_input(_text(lang, "Height (cm), if known", "ऊँचाई (सेमी), यदि ज्ञात हो"), min_value=0.0, max_value=220.0, value=0.0, step=0.5)
        weight = c4.number_input(_text(lang, "Weight (kg), if known", "वजन (किग्रा), यदि ज्ञात हो"), min_value=0.0, max_value=200.0, value=0.0, step=0.5)
        preference = st.selectbox(
            _text(lang, "Food preference", "भोजन पसंद"),
            ["Vegetarian", "Egg-inclusive vegetarian", "Non-vegetarian", "No restriction"],
        )
        allergies = st.text_input(_text(lang, "Food allergies, if any", "खाद्य एलर्जी, यदि कोई हो"), placeholder=_text(lang,"Example: milk, groundnuts","उदाहरण: दूध, मूंगफली"))
        income = st.selectbox(_text(lang, "Income category", "आय वर्ग"), ["Not provided", "Poorest", "Poorer", "Middle", "Richer", "Richest"])
        social = st.selectbox(_text(lang, "Social category", "सामाजिक वर्ग"), ["Not provided", "SC", "ST", "OBC", "OTHER_GENERAL"])
        with st.expander(_text(lang, "Optional manual coordinates", "वैकल्पिक मैनुअल निर्देशांक")):
            lat = st.number_input("Latitude", value=None, format="%.6f")
            lon = st.number_input("Longitude", value=None, format="%.6f")
            location_confirmed = st.checkbox(_text(lang, "I confirm these coordinates", "मैं इन निर्देशांकों की पुष्टि करती हूँ"))
        with st.expander(_text(lang, "Bank and scheme details", "बैंक एवं योजना विवरण")):
            bank = st.checkbox(_text(lang, "Bank account available", "बैंक खाता उपलब्ध है"))
            aadhaar = st.selectbox(_text(lang, "Aadhaar availability", "आधार उपलब्धता"), ["Unknown", "yes", "no"])
        consent = st.checkbox(_text(lang, "I consent to secure storage of my health and confirmed location information. *", "मैं अपनी स्वास्थ्य और पुष्टि की गई स्थान जानकारी के सुरक्षित संग्रह की सहमति देती हूँ। *"))
        submitted = st.form_submit_button(tr("register", lang), type="primary", use_container_width=True)

    if not submitted:
        return
    missing = _missing({
        _text(lang,"Full name","पूरा नाम"): full_name,
        _text(lang,"Username","यूज़रनेम"): username,
        _text(lang,"Password","पासवर्ड"): password,
        _text(lang,"Mobile number","मोबाइल नंबर"): phone,
        _text(lang,"Emergency contact","आपातकालीन संपर्क"): emergency,
        _text(lang,"State","राज्य"): state,
        _text(lang,"District","जिला"): district,
        _text(lang,"Village / ward","गाँव / वार्ड"): village,
    })
    if len(password) < 6:
        missing.append(_text(lang,"Password must contain at least 6 characters","पासवर्ड कम से कम 6 अक्षर का होना चाहिए"))
    if not valid_phone(phone):
        missing.append(_text(lang,"Valid 10-digit mobile number","सही 10-अंकीय मोबाइल नंबर"))
    if not valid_phone(emergency):
        missing.append(_text(lang,"Valid 10-digit emergency contact","सही 10-अंकीय आपातकालीन संपर्क"))
    if not consent:
        missing.append(_text(lang,"Consent","सहमति"))
    if missing:
        st.error((_text(lang,"Please correct: ","कृपया सुधारें: ")) + ", ".join(missing))
        return
    try:
        location = None
        if gps:
            location = gps
        elif lat is not None or lon is not None:
            location = manual_location(lat, lon, location_confirmed)
            if not location or not location_confirmed:
                raise ValueError("INVALID_LOCATION")
        result = register_beneficiary({
            "full_name": full_name, "age": int(age), "username": username.strip(), "password": password,
            "phone": phone, "emergency_contact": emergency, "state": state, "district": district,
            "block": block, "village": village, "pincode": pincode, "address": address,
            "pregnancy_week": None if week_unknown else int(pregnancy_week),
            "latitude": location.get("latitude") if location else None,
            "longitude": location.get("longitude") if location else None,
            "location_source": location.get("source") if location else "Pending location verification",
            "location_accuracy_m": location.get("accuracy") if location else None,
            "location_captured_at": location.get("captured_at") if location else None,
            "location_confirmed": location.get("confirmed") if location else False,
            "height_cm": height or None, "weight_kg": weight or None, "food_preference": preference,
            "allergies": allergies or "None recorded", "income_category": income, "social_category": social,
            "bank_account_available": bank, "aadhaar_available": aadhaar, "preferred_language": lang, "consent": consent,
        })
        st.success(f"{tr('registration_success', lang)} ID: {result['entity_id']}")
    except ValueError as exc:
        if "DUPLICATE" in str(exc):
            st.error(tr("duplicate_username", lang))
        elif "LOCATION" in str(exc):
            st.error(_text(lang,"Enter and confirm both coordinates, or leave both blank.","दोनों निर्देशांक भरकर पुष्टि करें या दोनों खाली छोड़ें।"))
        else:
            st.error(_text(lang,"Registration could not be completed. Recheck the highlighted required fields.","पंजीकरण पूरा नहीं हुआ। आवश्यक फ़ील्ड दोबारा जाँचें।"))
    except Exception as exc:
        st.error(_text(lang, f"Registration failed safely: {exc}", f"पंजीकरण सुरक्षित रूप से पूरा नहीं हुआ: {exc}"))


def _worker_registration(lang: str) -> None:
    facility_ids, labels = _facility_options()
    with st.form("worker_registration"):
        c1, c2 = st.columns(2)
        name = c1.text_input(_text(lang,"Full name *","पूरा नाम *"))
        asha_id = c2.text_input(_text(lang,"ASHA worker ID *","आशा कार्यकर्ता आईडी *"))
        username = c1.text_input(f"{tr('username',lang)} *")
        password = c2.text_input(f"{tr('password',lang)} *", type="password")
        phone = c1.text_input(_text(lang,"Official mobile number *","आधिकारिक मोबाइल नंबर *"))
        supervisor = c2.text_input(_text(lang,"Supervisor ID","पर्यवेक्षक आईडी"))
        state = c1.text_input(_text(lang,"State *","राज्य *"), value="Maharashtra")
        district = c2.text_input(_text(lang,"District *","जिला *"), value="Mumbai")
        block = c1.text_input(_text(lang,"Block","ब्लॉक"))
        village = c2.text_input(_text(lang,"Service village","सेवा गाँव"))
        phc = st.selectbox(_text(lang,"Assigned verified facility *","निर्धारित सत्यापित सुविधा *"), facility_ids, format_func=lambda x: labels.get(x,x)) if facility_ids else st.text_input("Facility ID *")
        submitted = st.form_submit_button(tr("register",lang), type="primary", use_container_width=True)
    if submitted:
        missing = _missing({"Full name":name,"ASHA ID":asha_id,"Username":username,"Password":password,"Phone":phone,"State":state,"District":district,"Facility":phc})
        if missing or not valid_phone(phone) or len(password)<6:
            st.error(_text(lang,"Please correct: ","कृपया सुधारें: ") + ", ".join(missing + ([] if valid_phone(phone) else ["valid phone"]) + ([] if len(password)>=6 else ["password length"])))
            return
        try:
            result = register_field_worker({"full_name":name,"asha_id":asha_id,"username":username,"password":password,"phone":phone,"supervisor_id":supervisor,"state":state,"district":district,"block":block,"village":village,"assigned_phc":phc,"preferred_language":lang})
            st.success(f"{tr('registration_success',lang)} ID: {result['entity_id']}")
        except ValueError as exc:
            st.error(tr("duplicate_username",lang) if "DUPLICATE" in str(exc) else tr("required_fields",lang))


def _official_registration(lang: str) -> None:
    with st.form("official_registration"):
        c1,c2=st.columns(2)
        name=c1.text_input(_text(lang,"Full name *","पूरा नाम *")); employee=c2.text_input(_text(lang,"Employee ID *","कर्मचारी आईडी *"))
        username=c1.text_input(f"{tr('username',lang)} *"); password=c2.text_input(f"{tr('password',lang)} *",type="password")
        designation=c1.text_input(_text(lang,"Designation *","पदनाम *")); email=c2.text_input(_text(lang,"Official email *","आधिकारिक ईमेल *"))
        phone=c1.text_input(_text(lang,"Official mobile number *","आधिकारिक मोबाइल नंबर *")); level=c2.selectbox(_text(lang,"Jurisdiction level","अधिकार क्षेत्र स्तर"),["PHC","Block","District","State"])
        state=c1.text_input(_text(lang,"State *","राज्य *"),value="Maharashtra"); district=c2.text_input(_text(lang,"District *","जिला *"),value="Mumbai")
        submitted=st.form_submit_button(tr("register",lang),type="primary",use_container_width=True)
    if submitted:
        missing=_missing({"Full name":name,"Employee ID":employee,"Username":username,"Password":password,"Designation":designation,"Email":email,"Phone":phone,"State":state,"District":district})
        if missing or not valid_phone(phone) or not valid_email(email) or len(password)<6:
            issues=missing+([] if valid_phone(phone) else ["valid phone"])+([] if valid_email(email) else ["valid email"])+([] if len(password)>=6 else ["password length"])
            st.error(_text(lang,"Please correct: ","कृपया सुधारें: ")+", ".join(issues)); return
        try:
            result=register_health_official({"full_name":name,"employee_id":employee,"username":username,"password":password,"designation":designation,"official_email":email,"phone":phone,"jurisdiction_level":level,"state":state,"district":district,"preferred_language":lang})
            st.success(f"{tr('registration_success',lang)} ID: {result['entity_id']}")
        except ValueError as exc:
            st.error(tr("duplicate_username",lang) if "DUPLICATE" in str(exc) else tr("required_fields",lang))
