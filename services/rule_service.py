from __future__ import annotations
from typing import Any

FOOD_LIBRARY = {
    'iron': {
        'vegetarian':['spinach','amaranth leaves','lentils','chickpeas','rajma','sesame seeds','dates','jaggery in moderation','guava','orange or lemon with meals'],
        'nonvegetarian':['eggs','lean meat where culturally acceptable','fish where medically appropriate']
    },
    'calcium': {
        'vegetarian':['milk','curd','paneer','ragi','sesame seeds','soybean','tofu','green leafy vegetables'],
        'nonvegetarian':['small fish with edible bones where locally available']
    },
    'protein': {
        'vegetarian':['moong dal','masoor dal','chana','rajma','soybean','groundnuts','milk','curd','paneer','whole grains'],
        'nonvegetarian':['eggs','fish','chicken where acceptable']
    },
    'balanced':['seasonal vegetables','seasonal fruits','whole grains','pulses','adequate safe water']
}


def emergency_override(payload: dict[str,Any]) -> list[str]:
    triggers=[]
    if payload.get('convulsion') or payload.get('seizure') or payload.get('unconscious'):
        triggers.append('Convulsion, seizure or unconsciousness danger-sign rule')
    if payload.get('vaginal_bleeding'):
        triggers.append('Antepartum/postpartum haemorrhage danger-sign rule')
    if (float(payload.get('systolic_bp') or 0)>=160 or float(payload.get('diastolic_bp') or 0)>=110) and (payload.get('severe_headache') or payload.get('blurred_vision')):
        triggers.append('Severe hypertension with neurological symptom rule')
    if payload.get('severe_abdominal_pain') and (payload.get('vaginal_bleeding') or payload.get('shock_symptoms') or payload.get('reduced_fetal_movement')):
        triggers.append('Severe abdominal pain emergency combination rule')
    if float(payload.get('haemoglobin') or 99)<7 and (payload.get('breathlessness') or payload.get('fainting') or payload.get('cardiac_symptoms')):
        triggers.append('Severe anaemia with clinical symptoms rule')
    if float(payload.get('spo2') or 100)<92:
        triggers.append('Low oxygen saturation emergency rule')
    return triggers


def nutrition_and_resources(payload: dict[str,Any]) -> dict[str,Any]:
    hb=payload.get('haemoglobin'); bmi=payload.get('bmi'); ferritin=payload.get('serum_ferritin'); week=payload.get('gestational_week'); glucose=payload.get('blood_glucose')
    preference=str(payload.get('food_preference') or 'No restriction').lower()
    allergies={x.strip().lower() for x in str(payload.get('allergies') or '').split(',') if x.strip() and 'none' not in x.lower()}
    if hb is None or week is None:
        return {'status':'Insufficient Data','message':'General pregnancy nutrition guidance only. Personalized deficiency recommendations will appear after assessment.','foods':FOOD_LIBRARY['balanced'],'focus':['balanced pregnancy diet'],'resource_priority':'Not evaluated'}
    hb=float(hb); bmi=float(bmi) if bmi is not None else None; ferritin=float(ferritin) if ferritin is not None else None
    focus=[]; foods=[]; reasons=[]; resources=[]
    if hb<7:
        anemia='Severe'; resources+=['Urgent clinical review','Verified haemoglobin repeat/management plan']; focus+=['iron','folate','vitamin C']; reasons.append(f'Haemoglobin {hb:.1f} g/dL is severely low')
    elif hb<10:
        anemia='Moderate'; resources+=['High-priority IFA adherence review','Nutrition support kit']; focus+=['iron','folate','vitamin C']; reasons.append(f'Haemoglobin {hb:.1f} g/dL requires attention')
    elif hb<11:
        anemia='Mild'; resources+=['IFA adherence support']; focus+=['iron','folate','vitamin C']; reasons.append(f'Haemoglobin {hb:.1f} g/dL is below the usual pregnancy screening threshold')
    else:
        anemia='No anaemia warning by Hb rule'; focus+=['balanced']; reasons.append('Routine balanced pregnancy nutrition')
    if ferritin is not None and ferritin<15 and 'iron' not in focus:
        focus+=['iron','vitamin C']; reasons.append(f'Ferritin {ferritin:.1f} ng/mL is low')
    if week>=14:
        focus.append('calcium'); resources.append('Calcium adherence reminder')
    if bmi is not None and bmi<18.5:
        focus.append('protein'); resources.append('Protein-energy nutrition support'); reasons.append(f'BMI {bmi:.1f} indicates low body weight')
    if glucose is not None and float(glucose)>=140:
        resources.append('Clinical glucose review'); reasons.append('Blood glucose requires clinical review'); foods += ['high-fibre whole grains','non-starchy vegetables','unsweetened curd where acceptable']
    veg = preference.startswith('veget')
    for key in focus:
        lib_key='balanced' if key in {'folate','vitamin C','balanced'} else key
        if lib_key in FOOD_LIBRARY:
            library = FOOD_LIBRARY[lib_key]
            if isinstance(library, dict):
                foods.extend(library.get('vegetarian', []))
                if not veg:
                    foods.extend(library.get('nonvegetarian', []))
            else:
                foods.extend(library)
    cleaned=[]
    for food in foods:
        if food.lower() not in allergies and food not in cleaned: cleaned.append(food)
    return {'status':'OK','anemia_level':anemia,'focus':list(dict.fromkeys(focus)),'foods':cleaned[:16],'resources':list(dict.fromkeys(resources)),'reason':'; '.join(reasons),'resource_priority':'Urgent' if hb<7 else ('High' if hb<10 else 'Routine'),'safety_note':'Food guidance complements medical advice and does not replace prescribed supplements.'}


def scheme_screening(payload: dict[str,Any]) -> dict[str,dict[str,str]]:
    """Transparent preliminary screening; never represents official approval."""
    order = int(payload.get('current_pregnancy_order') or 1)
    public = bool(payload.get('public_health_facility_planned'))
    institutional = bool(payload.get('institutional_delivery_planned'))
    trimester = str(payload.get('trimester') or 'UNKNOWN')
    pmmvy = (
        'Potentially Eligible - Official Verification Required'
        if order == 1
        else 'Additional Official Child-Order Verification Required'
        if order == 2
        else 'Not Eligible Under the Base Child-Order Screening Rule'
    )
    return {
        'PMMVY': {
            'status': pmmvy,
            'next': 'Upload pregnancy registration, identity and bank-supporting documents for ASHA verification.',
        },
        'JSY': {
            'status': 'Potentially Eligible - State and Category Verification Required' if institutional else 'Institutional Delivery Planning Required',
            'next': 'Confirm the institutional-delivery plan and applicable state criteria with the assigned ASHA worker.',
        },
        'JSSK': {
            'status': 'Service Entitlement May Apply at an Eligible Public Facility' if public else 'Public-Facility Linkage Required for Service Entitlement',
            'next': 'Confirm the selected public facility and the available zero-expense entitlement package.',
        },
        'PMSMA': {
            'status': 'Gestational Age Verification Required' if trimester == 'UNKNOWN' else ('Not Yet Due' if trimester == 'First' else 'ANC Service Due / Available'),
            'next': 'Confirm the nearest notified PMSMA clinic and service date with the care team.',
        },
        'SUMAN': {
            'status': 'Service Entitlement May Apply at an Eligible SUMAN Facility' if public else 'SUMAN Facility Linkage Required',
            'next': 'Verify the nearest SUMAN-compliant public facility with the care team.',
        },
    }


def anc_followup_priority(payload: dict[str,Any]) -> dict[str,Any]:
    matches=[]
    if str(payload.get('current_health_risk','')).lower()=='critical': matches.append(('Immediate','Notify assigned worker and health official and arrange urgent assessment'))
    if int(payload.get('previous_missed_visits') or 0)>=2: matches.append(('High','Phone contact followed by home visit if the beneficiary is not reached'))
    if not payload.get('transport_available',True) and float(payload.get('distance_to_facility_km') or 0)>=5: matches.append(('High','Arrange transport support or outreach visit'))
    if not payload.get('fare_affordable',True): matches.append(('High','Assess transport entitlement or financial assistance'))
    if not payload.get('reminder_acknowledged',True): matches.append(('Moderate','Worker call before the scheduled visit'))
    rank={'Routine':0,'Moderate':1,'High':2,'Immediate':3}
    priority=max((p for p,_ in matches),key=lambda p:rank[p],default='Routine')
    return {'priority':priority,'actions':[a for _,a in matches] or ['Routine reminder and scheduled follow-up']}
