$BaseUrl = if ($env:BASE_URL) { $env:BASE_URL } else { "http://127.0.0.1:8000" }

Write-Host "=== 1. Health Check ==="
Invoke-RestMethod "$BaseUrl/health" | ConvertTo-Json

Write-Host "=== 2. Register Student ==="
$student = Invoke-RestMethod -Method Post -Uri "$BaseUrl/students" `
  -ContentType "application/json" `
  -Body '{"name": "Ananya Sharma", "email": "ananya@college.edu"}'
$student | ConvertTo-Json

Write-Host "=== 3. Mark Day D012 Done ==="
Invoke-RestMethod -Method Post -Uri "$BaseUrl/students/$($student.id)/progress" `
  -ContentType "application/json" `
  -Body '{"day": "D012"}' | ConvertTo-Json

Write-Host "=== 4. Get Progress ==="
Invoke-RestMethod "$BaseUrl/students/$($student.id)/progress" | ConvertTo-Json -Depth 4

Write-Host "=== 5. Get Streak ==="
Invoke-RestMethod "$BaseUrl/students/$($student.id)/streak" | ConvertTo-Json

Write-Host "=== 6. Get Leaderboard ==="
Invoke-RestMethod "$BaseUrl/leaderboard" | ConvertTo-Json -Depth 4
