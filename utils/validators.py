from __future__ import annotations
import re
from datetime import date

PHONE = re.compile(r'^[6-9]\d{9}$')
EMAIL = re.compile(r'^[^\s@]+@[^\s@]+\.[^\s@]+$')
IFSC = re.compile(r'^[A-Z]{4}0[A-Z0-9]{6}$')

def valid_phone(value: str) -> bool:
    return bool(PHONE.fullmatch(str(value).strip()))

def valid_email(value: str) -> bool:
    return bool(EMAIL.fullmatch(str(value).strip()))

def valid_age(age: int) -> bool:
    return 15 <= int(age) <= 55

def valid_week(week: float) -> bool:
    return 0 <= float(week) <= 42

def required_text(value: str, minimum: int = 2) -> bool:
    return len(str(value).strip()) >= minimum

def safe_filename(name: str) -> str:
    return re.sub(r'[^A-Za-z0-9._-]+', '_', name)[:120]
