# Start the project's private PostgreSQL (if it is not running), the API and the website.
#   powershell -ExecutionPolicy Bypass -File scripts/start.ps1
param([string]$Home2 = "$env:USERPROFILE\.nepal-constitution", [string]$PgBin = "C:\Program Files\PostgreSQL\18\bin")
$ErrorActionPreference = "Stop"
$root = Resolve-Path "$PSScriptRoot\.."
& "$PgBin\pg_ctl.exe" status -D "$Home2\pgdata" | Out-Null
if ($LASTEXITCODE -ne 0) { & "$PgBin\pg_ctl.exe" start -D "$Home2\pgdata" -l "$Home2\pg.log" -w }
$env:HF_HUB_OFFLINE = "1"
Start-Process -WorkingDirectory $root "$Home2\venv\Scripts\python.exe" "-m uvicorn backend.app.main:app --port 8765 --proxy-headers"
if (-not (Test-Path "$root\frontend\.next\BUILD_ID")) { npm run build --prefix "$root\frontend" }
Start-Process -WorkingDirectory "$root\frontend" "cmd.exe" "/c npm run start"
Write-Output "Website: http://localhost:3000   API documentation: http://localhost:8765/docs"
