#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${BASE_URL:-http://127.0.0.1:8000}"

echo "=== 1. Health Check ==="
curl -sS "$BASE_URL/health"; echo

echo "=== 2. Register Student ==="
curl -sS -X POST "$BASE_URL/students" \
  -H "Content-Type: application/json" \
  -d '{"name": "Ananya Sharma", "email": "ananya@college.edu"}'; echo

echo "=== 3. Reject Duplicate Email (409) ==="
curl -sS -i -X POST "$BASE_URL/students" \
  -H "Content-Type: application/json" \
  -d '{"name": "Ananya Copy", "email": "ananya@college.edu"}'; echo

echo "=== 4. Mark Day D012 Done ==="
curl -sS -X POST "$BASE_URL/students/1/progress" \
  -H "Content-Type: application/json" \
  -d '{"day": "D012"}'; echo

echo "=== 5. Reject Out-of-Range Day D085 (422) ==="
curl -sS -i -X POST "$BASE_URL/students/1/progress" \
  -H "Content-Type: application/json" \
  -d '{"day": "D085"}'; echo

echo "=== 6. Get Progress ==="
curl -sS "$BASE_URL/students/1/progress"; echo

echo "=== 7. Get Streak ==="
curl -sS "$BASE_URL/students/1/streak"; echo

echo "=== 8. Get Leaderboard ==="
curl -sS "$BASE_URL/leaderboard"; echo
