from __future__ import annotations
import math
from typing import Any
from services.database_service import query, query_one


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2-lat1), math.radians(lon2-lon1)
    a = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2*r*math.asin(math.sqrt(a))


def suitability_score(h: dict[str, Any], complication: str = '') -> float:
    score = 0.0
    score += 5*int(h.get('obstetric_services_flag') or 0)
    score += 4*int(h.get('emergency_service_flag') or 0)
    score += 4*int(h.get('operation_theatre_flag') or 0)
    score += 4*int(h.get('blood_bank_flag') or 0)
    score += 2*int(h.get('icu_or_hdu_flag') or 0)
    score += 2*int(h.get('ambulance_flag') or 0)
    if h.get('primary_contact') or h.get('emergency_contact') or h.get('ambulance_contact'):
        score += 8
    text = complication.lower()
    if 'haemorrhage' in text or 'bleeding' in text:
        score += 6*int(h.get('blood_bank_flag') or 0) + 4*int(h.get('operation_theatre_flag') or 0)
    if 'preeclampsia' in text or 'eclampsia' in text:
        score += 4*int(h.get('emergency_service_flag') or 0) + 3*int(h.get('icu_or_hdu_flag') or 0)
    if 'anaemia' in text:
        score += 5*int(h.get('blood_bank_flag') or 0)
    return score


def nearest_suitable_hospital(patient_id: str, complication: str = '', latitude: float | None = None, longitude: float | None = None) -> dict[str, Any] | None:
    p = query_one('SELECT * FROM beneficiaries WHERE patient_id=?',(patient_id,))
    if not p:
        return None
    origin_lat = latitude if latitude is not None else p.get('latitude')
    origin_lon = longitude if longitude is not None else p.get('longitude')
    if origin_lat is None or origin_lon is None:
        return None
    rows = query('SELECT * FROM hospitals WHERE lower(state)=lower(?)',(p['state'],))
    if not rows:
        return None
    ranked=[]
    for h in rows:
        if h.get('latitude') is None or h.get('longitude') is None:
            continue
        d=haversine_km(float(origin_lat),float(origin_lon),float(h['latitude']),float(h['longitude']))
        s=suitability_score(h,complication)-min(d,250)/20
        h=dict(h); h['distance_km']=round(d,1); h['estimated_travel_minutes']=max(8,int(d*2.2)); h['ranking_score']=round(s,2)
        ranked.append(h)
    if not ranked:
        return None
    # Prefer a facility with a verified contact whenever the uploaded directory
    # provides one. No phone number is synthesized; the route remains based on
    # suitability and distance among contactable facilities.
    contactable = [h for h in ranked if h.get('primary_contact') or h.get('emergency_contact') or h.get('ambulance_contact')]
    pool = contactable or ranked
    return sorted(pool,key=lambda x:(-x['ranking_score'],x['distance_km']))[0]


def assigned_hospital(patient_id: str) -> dict[str, Any] | None:
    return query_one('''SELECT h.*,fa.distance_km,fa.estimated_travel_minutes,fa.assignment_reason
                        FROM facility_assignments fa JOIN hospitals h ON h.facility_id=fa.facility_id
                        WHERE fa.patient_id=?''',(patient_id,)) or nearest_suitable_hospital(patient_id)


def google_maps_url(lat: float, lon: float) -> str:
    return f'https://www.google.com/maps?q={lat},{lon}'


def directions_url(origin_lat: float, origin_lon: float, dest_lat: float, dest_lon: float) -> str:
    return f'https://www.google.com/maps/dir/?api=1&origin={origin_lat},{origin_lon}&destination={dest_lat},{dest_lon}'
