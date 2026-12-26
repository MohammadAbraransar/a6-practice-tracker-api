"""Domain logic for completion percentages and consecutive calendar-day streaks."""

from __future__ import annotations

from datetime import date, timedelta

from app.config import TOTAL_COURSE_DAYS


def compute_completion_percentage(completed_count: int, total_days: int = TOTAL_COURSE_DAYS) -> float:
    """Return completion percentage rounded to 2 decimal places."""
    if total_days <= 0:
        return 0.0
    return round((completed_count / total_days) * 100, 2)


def compute_streaks(raw_dates: list[str], today: date) -> dict:
    """Compute current and longest streaks of consecutive calendar days.

    Multiple course days finished on the same calendar date count as 1 active day.
    Grace rule: if the student completed yesterday and has not logged today yet,
    their current streak remains active (counting backward from yesterday).
    If the most recent active date is 2+ days before `today`, current_streak is 0.
    """
    unique_dates = sorted({date.fromisoformat(d) for d in raw_dates})
    if not unique_dates:
        return {
            "current_streak": 0,
            "longest_streak": 0,
            "completed_today": False,
            "last_active_date": None,
        }

    # Longest historical streak
    longest = 1
    running = 1
    for prev_day, curr_day in zip(unique_dates, unique_dates[1:]):
        if curr_day == prev_day + timedelta(days=1):
            running += 1
            if running > longest:
                longest = running
        else:
            running = 1

    date_set = set(unique_dates)
    completed_today = today in date_set
    last_active = unique_dates[-1]

    if completed_today:
        cursor = today
    elif (today - timedelta(days=1)) in date_set:
        cursor = today - timedelta(days=1)
    else:
        return {
            "current_streak": 0,
            "longest_streak": longest,
            "completed_today": False,
            "last_active_date": last_active.isoformat(),
        }

    current = 0
    while cursor in date_set:
        current += 1
        cursor -= timedelta(days=1)

    return {
        "current_streak": current,
        "longest_streak": longest,
        "completed_today": completed_today,
        "last_active_date": last_active.isoformat(),
    }
