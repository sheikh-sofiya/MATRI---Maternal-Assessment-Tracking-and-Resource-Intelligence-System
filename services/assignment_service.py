from __future__ import annotations
from datetime import date
from services.database_service import query, query_one, execute
from services.hospital_service import nearest_suitable_hospital


def assign_care_team(patient_id: str) -> dict:
    p=query_one('SELECT * FROM beneficiaries WHERE patient_id=?',(patient_id,))
    if not p:
        raise ValueError('Patient not found')
    workers=query('''SELECT fw.*, COALESCE(COUNT(a.patient_id),0) AS workload
                     FROM field_workers fw LEFT JOIN assignments a ON a.worker_id=fw.worker_id
                     WHERE fw.work_status='Active' AND lower(fw.state)=lower(?)
                     GROUP BY fw.worker_id''',(p['state'],))
    if workers:
        for w in workers:
            w['match_rank']=0 if str(w.get('district','')).lower()==str(p.get('district','')).lower() else 1
        worker=sorted(workers,key=lambda x:(x['match_rank'],x['workload']))[0]
        worker_id=worker['worker_id']
    else:
        worker_id=None
    officials=query('SELECT * FROM health_officials WHERE lower(state)=lower(?)',(p['state'],))
    if officials:
        official=sorted(officials,key=lambda x:0 if str(x.get('district','')).lower()==str(p.get('district','')).lower() else 1)[0]
        official_id=official['official_id']
    else:
        official_id=None
    hospital=nearest_suitable_hospital(patient_id)
    facility_id=hospital['facility_id'] if hospital else None
    status='Assigned' if worker_id and official_id and facility_id else 'Pending'
    execute('''INSERT OR REPLACE INTO assignments(patient_id,worker_id,official_id,facility_id,assignment_status,assigned_at)
               VALUES(?,?,?,?,?,?)''',(patient_id,worker_id,official_id,facility_id,status,date.today().isoformat()))
    if hospital:
        execute('''INSERT OR REPLACE INTO facility_assignments(patient_id,facility_id,distance_km,estimated_travel_minutes,assignment_reason,assigned_at,status)
                   VALUES(?,?,?,?,?,?,?)''',(patient_id,facility_id,hospital['distance_km'],hospital['estimated_travel_minutes'],'Maternal-care suitability and distance score',date.today().isoformat(),'Assigned'))
    return {'worker_id':worker_id,'official_id':official_id,'facility_id':facility_id,'status':status}
