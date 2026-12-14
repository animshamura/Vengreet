"""Run one monitoring pass for every active org (suitable for cron / a scheduled container).

    DATABASE_URL=... python scripts/run_monitor.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from app.core.db import SessionLocal  # noqa: E402
from app.services import monitoring  # noqa: E402

if __name__ == "__main__":
    with SessionLocal() as db:
        for r in monitoring.run_all(db):
            print(r)
