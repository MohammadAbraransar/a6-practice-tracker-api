"""FastAPI application for the Consistency.AI Daily Practice Tracker."""

from __future__ import annotations

import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path as FilePath

from fastapi import Depends, FastAPI, Header, HTTPException, Path, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from app.auth import (
    TOKEN_TTL_SECONDS,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.config import (
    LEADERBOARD_LIMIT,
    TIMEZONE_NAME,
    TOTAL_COURSE_DAYS,
    get_now_iso,
    get_today,
)
from app.db import get_connection, init_db
from app.schemas import (
    AuthLoginRequest,
    AuthRegisterRequest,
    AuthTokenResponse,
    AuthUserResponse,
    LeaderboardEntry,
    LeaderboardResponse,
    ProgressCreate,
    ProgressEntry,
    ProgressListResponse,
    ProgressMarkResponse,
    StreakResponse,
    StudentCreate,
    StudentResponse,
)
from app.services import compute_completion_percentage, compute_streaks

STREAK_RULE_TEXT = (
    "Consecutive calendar days with at least one task completed. "
    "If yesterday is complete and today is not logged yet, the streak stays active until end of today."
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Consistency.AI — Daily Practice Tracker API",
    description=(
        "REST API for tracking student progress across course days D001–D084, "
        "consecutive calendar-day streaks, and the top-10 leaderboard."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _require_student(conn: sqlite3.Connection, student_id: int) -> sqlite3.Row:
    row = conn.execute(
        "SELECT id, name, email, created_at FROM students WHERE id = ?",
        (student_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Student with id={student_id} not found.",
        )
    return row


DASHBOARD_FILE = FilePath(__file__).resolve().parent / "static" / "dashboard.html"


@app.get("/", tags=["meta"])
def root() -> dict:
    return {
        "service": "Consistency.AI Daily Practice Tracker API",
        "dashboard": "/dashboard",
        "docs": "/docs",
        "health": "/health",
        "endpoints": [
            "POST /students",
            "POST /students/{id}/progress",
            "GET /students/{id}/progress",
            "GET /students/{id}/streak",
            "GET /leaderboard",
            "POST /auth/register",
            "POST /auth/login",
            "GET /auth/me",
        ],
    }


def _get_current_user(
    authorization: str | None = Header(default=None),
) -> AuthUserResponse:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer token in Authorization header.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = authorization.split(" ", 1)[1].strip()
    payload = decode_access_token(token)
    user_id = int(payload["sub"])
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, name, email, student_id, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account no longer exists.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return AuthUserResponse(
        id=row["id"],
        name=row["name"],
        email=row["email"],
        student_id=row["student_id"],
        created_at=row["created_at"],
    )


@app.post(
    "/auth/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["auth"],
)
def auth_register(payload: AuthRegisterRequest) -> AuthTokenResponse:
    """Create a user account (salted PBKDF2-SHA256) linked to a student profile."""
    created_at = get_now_iso()
    salt_hex, pwd_hash = hash_password(payload.password)

    with get_connection() as conn:
        existing_user = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            (payload.email,),
        ).fetchone()
        if existing_user is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"An account with email '{payload.email}' already exists.",
            )

        student_row = conn.execute(
            "SELECT id FROM students WHERE email = ?",
            (payload.email,),
        ).fetchone()
        if student_row is not None:
            student_id = int(student_row["id"])
        else:
            cur_s = conn.execute(
                "INSERT INTO students (name, email, created_at) VALUES (?, ?, ?)",
                (payload.name, payload.email, created_at),
            )
            student_id = int(cur_s.lastrowid)

        cur_u = conn.execute(
            """
            INSERT INTO users (name, email, password_hash, salt, student_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (payload.name, payload.email, pwd_hash, salt_hex, student_id, created_at),
        )
        user_id = int(cur_u.lastrowid)

    user_dict = {
        "id": user_id,
        "name": payload.name,
        "email": payload.email,
        "student_id": student_id,
        "created_at": created_at,
    }
    token = create_access_token(user_dict)
    return AuthTokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=TOKEN_TTL_SECONDS,
        user=AuthUserResponse(**user_dict),
    )


@app.post(
    "/auth/login",
    response_model=AuthTokenResponse,
    tags=["auth"],
)
def auth_login(payload: AuthLoginRequest) -> AuthTokenResponse:
    """Authenticate with email and password and issue a Bearer access token."""
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT id, name, email, password_hash, salt, student_id, created_at
            FROM users
            WHERE email = ?
            """,
            (payload.email,),
        ).fetchone()

    if row is None or not verify_password(payload.password, row["salt"], row["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_dict = {
        "id": int(row["id"]),
        "name": row["name"],
        "email": row["email"],
        "student_id": int(row["student_id"]),
        "created_at": row["created_at"],
    }
    token = create_access_token(user_dict)
    return AuthTokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=TOKEN_TTL_SECONDS,
        user=AuthUserResponse(**user_dict),
    )


@app.get(
    "/auth/me",
    response_model=AuthUserResponse,
    tags=["auth"],
)
def auth_me(current_user: AuthUserResponse = Depends(_get_current_user)) -> AuthUserResponse:
    """Return the currently authenticated user profile verified via Bearer token."""
    return current_user


@app.get("/dashboard", response_class=HTMLResponse, include_in_schema=False)
def dashboard() -> HTMLResponse:
    """Serve a lightweight interactive console for trying the REST endpoints."""
    return HTMLResponse(content=DASHBOARD_FILE.read_text(encoding="utf-8"))


@app.get("/health", tags=["meta"])
def health() -> dict:
    return {"status": "ok", "timezone": TIMEZONE_NAME}


@app.post(
    "/students",
    response_model=StudentResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["students"],
)
def create_student(payload: StudentCreate) -> StudentResponse:
    """Register a new student. Rejects duplicate emails with 409 Conflict."""
    created_at = get_now_iso()
    with get_connection() as conn:
        try:
            cur = conn.execute(
                "INSERT INTO students (name, email, created_at) VALUES (?, ?, ?)",
                (payload.name, payload.email, created_at),
            )
            student_id = cur.lastrowid
        except sqlite3.IntegrityError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"A student with email '{payload.email}' is already registered.",
            ) from exc

    return StudentResponse(
        id=student_id,
        name=payload.name,
        email=payload.email,
        created_at=created_at,
    )


@app.post(
    "/students/{student_id}/progress",
    response_model=ProgressMarkResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["progress"],
)
def mark_progress(
    payload: ProgressCreate,
    student_id: int = Path(..., gt=0, description="Numeric ID of the student"),
) -> ProgressMarkResponse:
    """Mark a course day (D001–D084) done for a student."""
    today = get_today()
    completed_date = payload.completed_date or today
    if completed_date > today:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"completed_date ({completed_date.isoformat()}) cannot be in the future (today is {today.isoformat()}).",
        )

    completed_at = get_now_iso()
    with get_connection() as conn:
        _require_student(conn, student_id)
        try:
            conn.execute(
                """
                INSERT INTO progress (student_id, course_day, completed_date, completed_at)
                VALUES (?, ?, ?, ?)
                """,
                (student_id, payload.day, completed_date.isoformat(), completed_at),
            )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Day {payload.day} is already marked as done for student {student_id}.",
            ) from exc

        completed_count = conn.execute(
            "SELECT COUNT(*) FROM progress WHERE student_id = ?",
            (student_id,),
        ).fetchone()[0]

    return ProgressMarkResponse(
        student_id=student_id,
        day=payload.day,
        completed_date=completed_date.isoformat(),
        completed_at=completed_at,
        completed_count=completed_count,
        total_days=TOTAL_COURSE_DAYS,
        completion_percentage=compute_completion_percentage(completed_count),
    )


@app.get(
    "/students/{student_id}/progress",
    response_model=ProgressListResponse,
    tags=["progress"],
)
def get_progress(
    student_id: int = Path(..., gt=0, description="Numeric ID of the student"),
) -> ProgressListResponse:
    """List completed course days and completion percentage for a student."""
    with get_connection() as conn:
        _require_student(conn, student_id)
        rows = conn.execute(
            """
            SELECT course_day, completed_date, completed_at
            FROM progress
            WHERE student_id = ?
            ORDER BY course_day ASC
            """,
            (student_id,),
        ).fetchall()

    completed_days = [r["course_day"] for r in rows]
    completed_count = len(completed_days)
    entries = [
        ProgressEntry(
            day=r["course_day"],
            completed_date=r["completed_date"],
            completed_at=r["completed_at"],
        )
        for r in rows
    ]

    return ProgressListResponse(
        student_id=student_id,
        completed_days=completed_days,
        completed_count=completed_count,
        total_days=TOTAL_COURSE_DAYS,
        completion_percentage=compute_completion_percentage(completed_count),
        entries=entries,
    )


@app.get(
    "/students/{student_id}/streak",
    response_model=StreakResponse,
    tags=["streak"],
)
def get_streak(
    student_id: int = Path(..., gt=0, description="Numeric ID of the student"),
) -> StreakResponse:
    """Calculate the student's current and longest consecutive calendar-day streaks."""
    with get_connection() as conn:
        _require_student(conn, student_id)
        rows = conn.execute(
            "SELECT completed_date FROM progress WHERE student_id = ?",
            (student_id,),
        ).fetchall()

    streak_info = compute_streaks([r["completed_date"] for r in rows], today=get_today())
    return StreakResponse(
        student_id=student_id,
        timezone=TIMEZONE_NAME,
        rule=STREAK_RULE_TEXT,
        **streak_info,
    )


@app.get(
    "/leaderboard",
    response_model=LeaderboardResponse,
    tags=["leaderboard"],
)
def get_leaderboard() -> LeaderboardResponse:
    """Return top 10 students ordered by number of completed course days."""
    today = get_today()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT
                s.id AS student_id,
                s.name AS name,
                s.created_at AS created_at,
                COUNT(p.id) AS completed_count
            FROM students s
            LEFT JOIN progress p ON p.student_id = s.id
            GROUP BY s.id
            ORDER BY completed_count DESC, s.created_at ASC, s.id ASC
            LIMIT ?
            """,
            (LEADERBOARD_LIMIT,),
        ).fetchall()

        leaders: list[LeaderboardEntry] = []
        for rank, row in enumerate(rows, start=1):
            date_rows = conn.execute(
                "SELECT completed_date FROM progress WHERE student_id = ?",
                (row["student_id"],),
            ).fetchall()
            streak_info = compute_streaks(
                [dr["completed_date"] for dr in date_rows], today=today
            )
            leaders.append(
                LeaderboardEntry(
                    rank=rank,
                    student_id=row["student_id"],
                    name=row["name"],
                    completed_count=row["completed_count"],
                    completion_percentage=compute_completion_percentage(
                        row["completed_count"]
                    ),
                    current_streak=streak_info["current_streak"],
                )
            )

    return LeaderboardResponse(
        total_days=TOTAL_COURSE_DAYS,
        timezone=TIMEZONE_NAME,
        leaders=leaders,
    )
