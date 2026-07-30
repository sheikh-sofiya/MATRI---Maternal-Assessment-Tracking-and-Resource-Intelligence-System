from __future__ import annotations
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from services.database_service import DB_PATH, initialize_database

if __name__ == "__main__":
    initialize_database(force=False)
    print(f"MATRI database ready: {DB_PATH}")
