from __future__ import annotations
from datetime import date, datetime, timedelta
from services import database_service as db
from services.assignment_service import assign_care_team
from utils.validators import valid_phone, valid_email, valid_age, valid_week, required_text


def login(username: str, password: str, role: str):
    return db.authenticate(username,password,role)


def _optional_coordinate(value, low: float, high: float):
    if value in (None, ''):
        return None
    try:
        number=float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError('INVALID_LOCATION') from exc
    if not low <= number <= high:
        raise ValueError('INVALID_LOCATION')
    return number


def _next_id(prefix: str, table: str, column: str) -> str:
    row=db.query_one(f'SELECT {column} FROM {table} ORDER BY {column} DESC LIMIT 1')
    n=int(str(row[column]).replace(prefix,'')) + 1 if row else 1
    return f'{prefix}{n:05d}' if prefix=='BEN' else f'{prefix}{n:03d}'


def register_beneficiary(data: dict) -> dict:
    required=[data.get('full_name'),data.get('username'),data.get('password'),data.get('phone'),data.get('emergency_contact'),data.get('state'),data.get('district'),data.get('village')]
    week_value = data.get('pregnancy_week')
    if not all(required) or not data.get('consent') or not valid_phone(data['phone']) or not valid_phone(data['emergency_contact']) or not valid_age(int(data['age'])):
        raise ValueError('INVALID_FIELDS')
    if week_value not in (None, '') and not valid_week(float(week_value)):
        raise ValueError('INVALID_FIELDS')
    if db.username_exists(data['username']):
        raise ValueError('DUPLICATE_USERNAME')
    latitude=_optional_coordinate(data.get('latitude'),-90,90)
    longitude=_optional_coordinate(data.get('longitude'),-180,180)
    if (latitude is None) != (longitude is None):
        raise ValueError('INVALID_LOCATION')
    pid=_next_id('BEN','beneficiaries','patient_id')
    week=float(data.get('pregnancy_week') or 0)
    trimester='First' if week<14 else ('Second' if week<28 else 'Third')
    edd=(date.today()+timedelta(weeks=max(0,40-week))).isoformat() if week else None
    bmi=None
    if data.get('height_cm') and data.get('weight_kg'):
        bmi=round(float(data['weight_kg'])/((float(data['height_cm'])/100)**2),2)
    location_source=data.get('location_source') or ('Beneficiary-confirmed manual coordinates' if latitude is not None else 'Pending location verification')
    location_verified=1 if latitude is not None and longitude is not None and data.get('location_confirmed',False) else 0
    location_updated_at=data.get('location_captured_at') or (datetime.now().isoformat(timespec='seconds') if latitude is not None else None)
    db.execute("""INSERT INTO beneficiaries(patient_id,patient_name,age_years,gestational_week,trimester,gravida,parity,contact_number,
                  emergency_contact,address,state,district,block,village,pincode,latitude,longitude,location_source,location_accuracy_m,
                  location_verified,location_updated_at,estimated_delivery_date,pregnancy_status,clinical_status,registration_date,height_cm,
                  weight_kg,bmi,food_preference,allergies,income_category,social_category,bank_account_available,aadhaar_available,
                  preferred_language,consent_status,record_origin,created_at)
                  VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",(
        pid,data['full_name'].strip(),int(data['age']),week or None,trimester if week else None,int(data.get('gravida') or 0),int(data.get('parity') or 0),data['phone'],
        data['emergency_contact'],data.get('address',''),data['state'],data['district'],data.get('block',''),data['village'],data.get('pincode',''),
        latitude,longitude,location_source,data.get('location_accuracy_m'),location_verified,location_updated_at,edd,'Active','Awaiting First Assessment',
        date.today().isoformat(),float(data['height_cm']) if data.get('height_cm') else None,float(data['weight_kg']) if data.get('weight_kg') else None,
        bmi,data.get('food_preference','Not specified'),data.get('allergies','None recorded'),data.get('income_category','Not provided'),
        data.get('social_category','Not provided'),1 if data.get('bank_account_available') else 0,data.get('aadhaar_available','Unknown'),
        data.get('preferred_language','en'),1,'new_registered_operational_record',datetime.now().isoformat(timespec='seconds')
    ))
    db.create_user(data['username'],data['password'],'beneficiary',pid,data['full_name'])
    assignment=assign_care_team(pid)
    if assignment.get('worker_id'):
        db.execute("""INSERT INTO notifications(notification_id,recipient_type,recipient_id,patient_id,notification_type,title,message,created_at,is_read,action_status)
                      VALUES(?,?,?,?,?,?,?,?,?,?)""",(f'NTF-NEW-{pid}','field_worker',assignment['worker_id'],pid,'New Registration','New beneficiary registered in your service area',f"{data['full_name']} ({pid}) is awaiting first assessment.",datetime.now().isoformat(timespec='seconds'),0,'Open'))
        db.execute("""INSERT INTO tasks(task_id,worker_id,patient_id,task_type,due_date,priority,status) VALUES(?,?,?,?,?,?,?)""",(f'TSK-FIRST-{pid}',assignment['worker_id'],pid,'Complete first assessment',(date.today()+timedelta(days=3)).isoformat(),'High' if week>=28 else 'Routine','Pending'))
    db.audit(pid,'REGISTER','beneficiary',pid,{**assignment,'location_source':location_source,'location_verified':bool(location_verified)})
    return {'entity_id':pid,'assignment':assignment}

def register_field_worker(data: dict) -> dict:
    if not all([data.get('full_name'),data.get('username'),data.get('password'),data.get('asha_id'),data.get('phone'),data.get('state'),data.get('district'),data.get('assigned_phc')]) or not valid_phone(data['phone']):
        raise ValueError('INVALID_FIELDS')
    if db.username_exists(data['username']): raise ValueError('DUPLICATE_USERNAME')
    wid=_next_id('FW','field_workers','worker_id')
    db.execute('''INSERT INTO field_workers(worker_id,worker_name,contact_number,state,district,block,village,assigned_facility_id,asha_id,supervisor_id,work_status,max_workload,preferred_language,record_origin)
                  VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',(wid,data['full_name'],data['phone'],data['state'],data['district'],data.get('block',''),data.get('village',''),data['assigned_phc'],data['asha_id'],data.get('supervisor_id',''), 'Active',int(data.get('max_workload') or 40),data.get('preferred_language','en'),'new_registered_operational_record'))
    db.create_user(data['username'],data['password'],'field_worker',wid,data['full_name'])
    db.audit(wid,'REGISTER','field_worker',wid,{})
    return {'entity_id':wid}


def register_health_official(data: dict) -> dict:
    if not all([data.get('full_name'),data.get('username'),data.get('password'),data.get('employee_id'),data.get('designation'),data.get('official_email'),data.get('phone'),data.get('state'),data.get('district')]) or not valid_phone(data['phone']) or not valid_email(data['official_email']):
        raise ValueError('INVALID_FIELDS')
    if db.username_exists(data['username']): raise ValueError('DUPLICATE_USERNAME')
    oid=_next_id('HO','health_officials','official_id')
    db.execute('''INSERT INTO health_officials(official_id,official_name,designation,state,district,contact_number,employee_id,official_email,jurisdiction_level,preferred_language,record_origin)
                  VALUES(?,?,?,?,?,?,?,?,?,?,?)''',(oid,data['full_name'],data['designation'],data['state'],data['district'],data['phone'],data['employee_id'],data['official_email'],data.get('jurisdiction_level','District'),data.get('preferred_language','en'),'new_registered_operational_record'))
    db.create_user(data['username'],data['password'],'health_official',oid,data['full_name'])
    db.audit(oid,'REGISTER','health_official',oid,{})
    return {'entity_id':oid}
