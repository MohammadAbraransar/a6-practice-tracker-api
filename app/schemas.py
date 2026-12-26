"""Pydantic request and response schemas with strict validation."""

from __future__ import annotations

import re
from datetime import date
from typing import Optional

from pydantic import BaseModel, Field, field_validator

EMAIL_REGEX = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")
DAY_REGEX = re.compile(r"^D(\d{3})$")


class StudentCreate(BaseModel):
    name: str = Field(..., examples=["Ananya Sharma"])
    email: str = Field(..., examples=["ananya@college.edu"])

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Name must be at least 2 non-space characters.")
        if len(cleaned) > 100:
            raise ValueError("Name must be at most 100 characters.")
        return cleaned

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not EMAIL_REGEX.match(cleaned):
            raise ValueError("Please provide a valid email address.")
        return cleaned


class StudentResponse(BaseModel):
    id: int
    name: str
    email: str
    created_at: str


class ProgressCreate(BaseModel):
    day: str = Field(..., examples=["D012"])
    completed_date: Optional[date] = Field(
        default=None,
        description="Optional ISO calendar date (YYYY-MM-DD). Defaults to today in IST; future dates are rejected.",
    )

    @field_validator("day")
    @classmethod
    def validate_day(cls, value: str) -> str:
        cleaned = value.strip()
        match = DAY_REGEX.match(cleaned)
        if not match:
            raise ValueError(
                "Invalid day format. Use D001 through D084 (e.g. 'D012')."
            )
        day_num = int(match.group(1))
        if not (1 <= day_num <= 84):
            raise ValueError("Course day must be between D001 and D084 inclusive.")
        return cleaned


class ProgressEntry(BaseModel):
    day: str
    completed_date: str
    completed_at: str


class ProgressMarkResponse(BaseModel):
    student_id: int
    day: str
    completed_date: str
    completed_at: str
    completed_count: int
    total_days: int
    completion_percentage: float


class ProgressListResponse(BaseModel):
    student_id: int
    completed_days: list[str]
    completed_count: int
    total_days: int
    completion_percentage: float
    entries: list[ProgressEntry]


class StreakResponse(BaseModel):
    student_id: int
    current_streak: int
    longest_streak: int
    completed_today: bool
    last_active_date: Optional[str]
    timezone: str
    rule: str


class LeaderboardEntry(BaseModel):
    rank: int
    student_id: int
    name: str
    completed_count: int
    completion_percentage: float
    current_streak: int


class LeaderboardResponse(BaseModel):
    total_days: int
    timezone: str
    leaders: list[LeaderboardEntry]


class AuthRegisterRequest(BaseModel):
    name: str = Field(..., examples=["Ananya Sharma"])
    email: str = Field(..., examples=["ananya@college.edu"])
    password: str = Field(..., min_length=6, max_length=128, examples=["SecurePass123"])

    @field_validator("name")
    @classmethod
    def validate_auth_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Name must be at least 2 non-space characters.")
        return cleaned

    @field_validator("email")
    @classmethod
    def validate_auth_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not EMAIL_REGEX.match(cleaned):
            raise ValueError("Please provide a valid email address.")
        return cleaned


class AuthLoginRequest(BaseModel):
    email: str = Field(..., examples=["ananya@college.edu"])
    password: str = Field(..., min_length=1, examples=["SecurePass123"])

    @field_validator("email")
    @classmethod
    def normalize_login_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not EMAIL_REGEX.match(cleaned):
            raise ValueError("Please provide a valid email address.")
        return cleaned


class AuthUserResponse(BaseModel):
    id: int
    name: str
    email: str
    student_id: int
    created_at: str


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: AuthUserResponse
