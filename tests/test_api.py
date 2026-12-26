"""Automated pytest suite for the Consistency.AI Daily Practice Tracker API."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

import app.config as config
import app.main as main_module
from app.db import init_db
from app.services import compute_streaks


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """Provide a fresh isolated SQLite database and fixed date per test."""
    db_file = tmp_path / "test_tracker.db"
    monkeypatch.setenv("DB_PATH", str(db_file))
    fixed_today = date(2026, 12, 26)
    monkeypatch.setattr(main_module, "get_today", lambda: fixed_today)
    monkeypatch.setattr(config, "get_today", lambda: fixed_today)
    init_db()
    with TestClient(main_module.app) as test_client:
        yield test_client, fixed_today


def _register(test_client: TestClient, name: str, email: str) -> dict:
    res = test_client.post("/students", json={"name": name, "email": email})
    assert res.status_code == 201, res.text
    return res.json()


def test_health_and_root(client):
    test_client, _ = client
    assert test_client.get("/health").status_code == 200
    root_res = test_client.get("/")
    assert root_res.status_code == 200
    assert "POST /students" in root_res.json()["endpoints"]
    assert root_res.json()["dashboard"] == "/dashboard"


def test_dashboard_serves_html(client):
    test_client, _ = client
    res = test_client.get("/dashboard")
    assert res.status_code == 200
    assert "text/html" in res.headers["content-type"]
    assert "Daily Practice Tracker" in res.text
    assert "Live API Request Inspector" in res.text


def test_create_student_normalizes_email_and_name(client):
    test_client, _ = client
    res = test_client.post(
        "/students",
        json={"name": "  Ananya Sharma  ", "email": "  ANANYA@College.EDU "},
    )
    assert res.status_code == 201
    data = res.json()
    assert data["name"] == "Ananya Sharma"
    assert data["email"] == "ananya@college.edu"
    assert isinstance(data["id"], int)


def test_create_student_rejects_duplicate_email_case_insensitive(client):
    test_client, _ = client
    _register(test_client, "Rohan", "rohan@example.com")
    dup = test_client.post(
        "/students",
        json={"name": "Rohan Copy", "email": "ROHAN@example.com"},
    )
    assert dup.status_code == 409
    assert "already registered" in dup.json()["detail"].lower()


@pytest.mark.parametrize(
    "payload",
    [
        {"name": "A", "email": "valid@example.com"},
        {"name": "   ", "email": "valid@example.com"},
        {"name": "Priya", "email": "not-an-email"},
        {"name": "Priya", "email": "missing@domain"},
    ],
)
def test_create_student_validation_errors(client, payload):
    test_client, _ = client
    res = test_client.post("/students", json=payload)
    assert res.status_code == 422


def test_mark_progress_and_get_progress_percentage(client):
    test_client, today = client
    student = _register(test_client, "Abrar", "abrar@example.com")
    sid = student["id"]

    # Mark out of order to confirm sorting on GET
    r1 = test_client.post(f"/students/{sid}/progress", json={"day": "D012"})
    r2 = test_client.post(f"/students/{sid}/progress", json={"day": "D001"})
    r3 = test_client.post(f"/students/{sid}/progress", json={"day": "D084"})
    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r3.status_code == 201
    assert r3.json()["completed_date"] == today.isoformat()

    prog = test_client.get(f"/students/{sid}/progress")
    assert prog.status_code == 200
    body = prog.json()
    assert body["completed_days"] == ["D001", "D012", "D084"]
    assert body["completed_count"] == 3
    assert body["total_days"] == 84
    assert body["completion_percentage"] == round((3 / 84) * 100, 2)


@pytest.mark.parametrize("bad_day", ["D000", "D085", "D999", "D12", "d012", "DAY1", ""])
def test_mark_progress_rejects_invalid_day_codes(client, bad_day):
    test_client, _ = client
    student = _register(test_client, "Kiran", "kiran@example.com")
    res = test_client.post(f"/students/{student['id']}/progress", json={"day": bad_day})
    assert res.status_code == 422


def test_mark_progress_rejects_duplicate_day(client):
    test_client, _ = client
    student = _register(test_client, "Meera", "meera@example.com")
    sid = student["id"]
    assert test_client.post(f"/students/{sid}/progress", json={"day": "D005"}).status_code == 201
    dup = test_client.post(f"/students/{sid}/progress", json={"day": "D005"})
    assert dup.status_code == 409


def test_mark_progress_rejects_future_date(client):
    test_client, today = client
    student = _register(test_client, "Vikram", "vikram@example.com")
    tomorrow = (today + timedelta(days=1)).isoformat()
    res = test_client.post(
        f"/students/{student['id']}/progress",
        json={"day": "D001", "completed_date": tomorrow},
    )
    assert res.status_code == 422


def test_unknown_student_returns_404(client):
    test_client, _ = client
    assert test_client.post("/students/999/progress", json={"day": "D001"}).status_code == 404
    assert test_client.get("/students/999/progress").status_code == 404
    assert test_client.get("/students/999/streak").status_code == 404


def test_streak_empty_is_zero(client):
    test_client, _ = client
    student = _register(test_client, "Fresh", "fresh@example.com")
    res = test_client.get(f"/students/{student['id']}/streak")
    assert res.status_code == 200
    body = res.json()
    assert body["current_streak"] == 0
    assert body["longest_streak"] == 0
    assert body["completed_today"] is False
    assert body["last_active_date"] is None


def test_streak_counts_consecutive_calendar_days_and_dedupes_same_day(client):
    test_client, today = client
    student = _register(test_client, "Streaker", "streaker@example.com")
    sid = student["id"]

    # 3 consecutive calendar days ending today, with 2 course days completed today
    day_minus_2 = (today - timedelta(days=2)).isoformat()
    day_minus_1 = (today - timedelta(days=1)).isoformat()
    day_0 = today.isoformat()

    test_client.post(f"/students/{sid}/progress", json={"day": "D001", "completed_date": day_minus_2})
    test_client.post(f"/students/{sid}/progress", json={"day": "D002", "completed_date": day_minus_1})
    test_client.post(f"/students/{sid}/progress", json={"day": "D003", "completed_date": day_0})
    test_client.post(f"/students/{sid}/progress", json={"day": "D004", "completed_date": day_0})

    res = test_client.get(f"/students/{sid}/streak")
    assert res.status_code == 200
    body = res.json()
    assert body["current_streak"] == 3
    assert body["longest_streak"] == 3
    assert body["completed_today"] is True
    assert body["last_active_date"] == day_0


def test_streak_grace_rule_when_yesterday_done_but_not_today(client):
    test_client, today = client
    student = _register(test_client, "Grace", "grace@example.com")
    sid = student["id"]

    test_client.post(
        f"/students/{sid}/progress",
        json={"day": "D001", "completed_date": (today - timedelta(days=2)).isoformat()},
    )
    test_client.post(
        f"/students/{sid}/progress",
        json={"day": "D002", "completed_date": (today - timedelta(days=1)).isoformat()},
    )

    body = test_client.get(f"/students/{sid}/streak").json()
    assert body["current_streak"] == 2
    assert body["longest_streak"] == 2
    assert body["completed_today"] is False


def test_streak_resets_after_gap_but_preserves_longest(client):
    today = date(2026, 12, 26)
    dates = [
        (today - timedelta(days=10)).isoformat(),
        (today - timedelta(days=9)).isoformat(),
        (today - timedelta(days=8)).isoformat(),
        (today - timedelta(days=7)).isoformat(),
        # Gap of 5 days -> broken streak
        (today - timedelta(days=2)).isoformat(),
    ]
    result = compute_streaks(dates, today=today)
    assert result["current_streak"] == 0
    assert result["longest_streak"] == 4
    assert result["completed_today"] is False


def test_streak_blueprint_dec22_to_dec26_gap_scenario(client):
    """Exact blueprint scenario: Dec 22-24 done, Dec 25 missed, Dec 26 done => current streak = 1."""
    test_client, _ = client
    student = _register(test_client, "Gap Check", "gapcheck@example.com")
    sid = student["id"]
    for day_code, d_str in [
        ("D001", "2026-12-22"),
        ("D002", "2026-12-23"),
        ("D003", "2026-12-24"),
        ("D004", "2026-12-26"),
    ]:
        res = test_client.post(
            f"/students/{sid}/progress",
            json={"day": day_code, "completed_date": d_str},
        )
        assert res.status_code == 201
    streak = test_client.get(f"/students/{sid}/streak").json()
    assert streak["current_streak"] == 1
    assert streak["longest_streak"] == 3
    assert streak["completed_today"] is True


def test_leaderboard_handles_empty_and_zero_progress_safely(client):
    test_client, _ = client
    empty_lb = test_client.get("/leaderboard")
    assert empty_lb.status_code == 200
    assert empty_lb.json()["leaders"] == []

    student = _register(test_client, "Zero Progress", "zero@example.com")
    lb = test_client.get("/leaderboard").json()["leaders"]
    assert len(lb) == 1
    assert lb[0]["student_id"] == student["id"]
    assert lb[0]["completed_count"] == 0
    assert lb[0]["completion_percentage"] == 0.0
    assert lb[0]["current_streak"] == 0


def test_leaderboard_top_10_sorted_and_omits_email(client):
    test_client, today = client
    # Register 12 students with 0..11 completed days
    for i in range(12):
        student = _register(test_client, f"Student {i:02d}", f"s{i}@example.com")
        for day_num in range(1, i + 1):
            test_client.post(
                f"/students/{student['id']}/progress",
                json={"day": f"D{day_num:03d}", "completed_date": today.isoformat()},
            )

    res = test_client.get("/leaderboard")
    assert res.status_code == 200
    leaders = res.json()["leaders"]
    assert len(leaders) == 10
    assert leaders[0]["name"] == "Student 11"
    assert leaders[0]["completed_count"] == 11
    assert leaders[0]["rank"] == 1
    assert leaders[9]["name"] == "Student 02"
    assert leaders[9]["completed_count"] == 2
    assert leaders[9]["rank"] == 10
    # Privacy check: email must not be exposed publicly
    for entry in leaders:
        assert "email" not in entry


def test_auth_register_login_and_me_token_flow(client):
    test_client, _ = client

    # 1. Unauthenticated /auth/me fails with 401
    assert test_client.get("/auth/me").status_code == 401

    # 2. Register user -> creates linked student profile and returns Bearer token
    reg = test_client.post(
        "/auth/register",
        json={"name": "Ananya Sharma", "email": "Ananya@Auth.EDU", "password": "StrongPassword1"},
    )
    assert reg.status_code == 201, reg.text
    reg_body = reg.json()
    assert reg_body["token_type"] == "bearer"
    assert reg_body["user"]["email"] == "ananya@auth.edu"
    student_id = reg_body["user"]["student_id"]
    token = reg_body["access_token"]

    # 3. Duplicate registration returns 409
    dup = test_client.post(
        "/auth/register",
        json={"name": "Ananya Copy", "email": "ananya@auth.edu", "password": "StrongPassword1"},
    )
    assert dup.status_code == 409

    # 4. Wrong password fails with 401
    bad_login = test_client.post(
        "/auth/login",
        json={"email": "ananya@auth.edu", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401

    # 5. Valid login returns token and /auth/me verifies it
    login = test_client.post(
        "/auth/login",
        json={"email": "ananya@auth.edu", "password": "StrongPassword1"},
    )
    assert login.status_code == 200
    me = test_client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["student_id"] == student_id

    # 6. Tampered token rejected with 401
    tampered = token[:-2] + ("AA" if not token.endswith("AA") else "BB")
    assert (
        test_client.get("/auth/me", headers={"Authorization": f"Bearer {tampered}"}).status_code
        == 401
    )
