from __future__ import annotations
from datetime import datetime
from services import database_service as db


def list_notifications(role: str, entity_id: str, limit: int=30):
    return db.query('''SELECT * FROM notifications WHERE recipient_type=? AND recipient_id=?
                       ORDER BY is_read ASC, created_at DESC LIMIT ?''',(role,entity_id,limit))


def unread_count(role: str, entity_id: str) -> int:
    row=db.query_one('SELECT COUNT(*) AS n FROM notifications WHERE recipient_type=? AND recipient_id=? AND is_read=0',(role,entity_id))
    return int(row['n']) if row else 0


def mark_read(notification_id: str):
    db.execute('UPDATE notifications SET is_read=1 WHERE notification_id=?',(notification_id,))


def create_notification(recipient_type: str, recipient_id: str, patient_id: str|None, notification_type: str, title: str, message: str):
    nid=f"NTF-{recipient_type}-{recipient_id}-{datetime.now().strftime('%Y%m%d%H%M%S%f')}"
    db.execute('''INSERT INTO notifications(notification_id,recipient_type,recipient_id,patient_id,notification_type,title,message,created_at,is_read,action_status)
                  VALUES(?,?,?,?,?,?,?,?,?,?)''',(nid,recipient_type,recipient_id,patient_id,notification_type,title,message,datetime.now().isoformat(timespec='seconds'),0,'Open'))
    return nid
