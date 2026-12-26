# Consistency.AI — Daily Practice Tracker API (Assignment A6)

Repository: https://github.com/MohammadAbraransar/a6-practice-tracker-api

A clean, tested REST API built with **FastAPI**, **Pydantic v2**, and **SQLite** for tracking student completions across course days **`D001`–`D084`**, consecutive calendar-day streaks (grouped in `Asia/Kolkata` timezone; timestamps stored as timezone-aware ISO-8601), and the top-10 leaderboard.

## Endpoints

| Method | Path | Purpose | Status Codes |
| --- | --- | --- | --- |
| `POST` | `/students` | Register a student (`name`, `email`); normalizes email and rejects duplicates | `201`, `409`, `422` |
| `POST` | `/students/{id}/progress` | Mark a course day done (e.g. `{"day": "D012"}`); rejects days outside `D001`–`D084`, duplicates, and future dates | `201`, `404`, `409`, `422` |
| `GET` | `/students/{id}/progress` | List completed course days (sorted ascending) and completion percentage out of 84 | `200`, `404` |
| `GET` | `/students/{id}/streak` | Return `current_streak`, `longest_streak`, `completed_today`, and `last_active_date` | `200`, `404` |
| `GET` | `/leaderboard` | Return top 10 students by days completed (no emails exposed) | `200` |
| `POST` | `/auth/register` | Create user account (PBKDF2-SHA256 salted hash), link student ID, issue Bearer token | `201`, `409`, `422` |
| `POST` | `/auth/login` | Authenticate with email + password and issue signed HMAC Bearer token | `200`, `401`, `422` |
| `GET` | `/auth/me` | Verify `Authorization: Bearer <token>` and return authenticated user profile | `200`, `401` |
| `GET` | `/health` | Service health check for Render / Railway | `200` |

Interactive OpenAPI docs are available at **`/docs`** (Swagger UI) and **`/redoc`**, plus a lightweight live **Practice Tracker Console** at **`/dashboard`** wired directly to the 5 REST endpoints (register students, click `D001`–`D084` tiles, inspect streaks, and view the live top-10 leaderboard).

## Streak Logic

- Course days (`D001`–`D084`) are separate from **calendar days** (`YYYY-MM-DD`, default timezone `Asia/Kolkata`).
- Completing multiple course days on the same calendar date counts as **1 active calendar day**.
- **Current streak grace rule:**
  - If the student completed a task **today**, count consecutive active days ending **today**.
  - If the student completed a task **yesterday** (and has not logged today yet), the streak stays active (counting backward from **yesterday**) with `completed_today: false`.
  - If the last active date is 2+ days ago (or there are no completions), `current_streak` is `0`.
- `longest_streak` is always preserved separately.
- `POST /students/{id}/progress` accepts an optional `completed_date` (`YYYY-MM-DD`) for deterministic testing/backfills; future dates are rejected with `422`.

## Setup & Run Locally

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload
```

Server starts at `http://127.0.0.1:8000` (Swagger UI at `http://127.0.0.1:8000/docs`).

## Run Automated Tests

```bash
pytest -v
```

Includes **27 automated pytest test cases** (covering auth register/login/Bearer verification, registration, email normalization, duplicate rejection, `D001`–`D084` bounds validation, duplicate day `409`, future-date rejection, `404` unknown student, completion percentage math, same-day deduplication, grace-period streak, broken Dec 22–26 gap streak, longest streak, empty/zero-progress leaderboard, top-10 ordering, email privacy, and `/dashboard`).

## Postman & curl Examples

- Import [`postman_collection.json`](postman_collection.json) into Postman (`baseUrl` and `studentId` variables are preconfigured).
- Bash / macOS / Linux: `bash curl_examples.sh`
- Windows PowerShell: `.\curl_examples.ps1`

## Deploy (Render / Railway)

- **Render (Free, no card):** **New → Web Service** (do **not** pick Blueprint) → Python 3 → Build: `pip install -r requirements.txt` → Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT` → Instance Type: **Free ($0/mo)**. Health check path: `/health`.
- **Hugging Face Spaces / Docker (Free, no card):** Uses the included [`Dockerfile`](Dockerfile) (port `7860`).
- **Railway:** Push this repo to GitHub → **New Project → Deploy from GitHub repo** (uses [`Procfile`](Procfile) automatically).

> **Note:** On free ephemeral hosting tiers, SQLite data resets on container restart. For persistent production storage, mount a persistent disk or swap `app/db.py` to Postgres using `DATABASE_URL`.

## AI Disclosure

Built with assistance from Antigravity (AI coding assistant) for FastAPI scaffolding, test fixtures, and Postman/curl scripts; API contract validation, streak rules, and final review completed by Mohammad Abrar Ansar.
