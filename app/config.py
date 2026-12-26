"""Application configuration and timezone helpers."""

from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = ROOT_DIR / "data" / "practice_tracker.db"
TOTAL_COURSE_DAYS = 84
LEADERBOARD_LIMIT = 10
TIMEZONE_NAME = os.getenv("APP_TIMEZONE", "Asia/Kolkata")


def get_timezone():
    """Return configured ZoneInfo, falling back safely to fixed IST (+05:30)."""
    try:
        return ZoneInfo(TIMEZONE_NAME)
    except ZoneInfoNotFoundError:
        return timezone(timedelta(hours=5, minutes=30), name="IST")


def get_db_path() -> Path:
    """Resolve the SQLite database path from env or default location."""
    return Path(os.getenv("DB_PATH", str(DEFAULT_DB_PATH)))


def get_today() -> date:
    """Return today's calendar date in the configured application timezone."""
    return datetime.now(get_timezone()).date()


def get_now_iso() -> str:
    """Return current timezone-aware ISO-8601 timestamp string."""
    return datetime.now(get_timezone()).isoformat(timespec="seconds")
