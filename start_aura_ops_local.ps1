# AURA-Ops Local No-Docker Launcher (Windows 11, 8 GB RAM friendly)
# Starts FastAPI Backend (:8000) and React Vite Dashboard (:5173) WITHOUT Docker/Prometheus/Grafana.

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "Starting AURA-Ops Backend on http://127.0.0.1:8000 (Native No-Docker Probe Mode)..." -ForegroundColor Cyan
$env:HEALTH_NATIVE_PROBE_FALLBACK = "true"
$env:HEALTH_NATIVE_PROBE_HOST = "127.0.0.1"
$env:HEALTH_FRONTEND_URL = "http://localhost:80/"
$env:HEALTH_CHECK_INTERVAL_SECONDS = "5.0"
$env:DETECTION_ENABLED = "false"
$env:INVARIANT_SCHEDULER_ENABLED = "false"
$env:AUTO_LOW_RISK_SIMULATION_ENABLED = "true"

Start-Process powershell -ArgumentList @(
    "-NoExit",
    "-Command",
    "Set-Location '$RepoRoot'; " +
    "`$env:HEALTH_NATIVE_PROBE_FALLBACK='true'; " +
    "`$env:HEALTH_NATIVE_PROBE_HOST='127.0.0.1'; " +
    "`$env:HEALTH_FRONTEND_URL='http://localhost:80/'; " +
    "`$env:HEALTH_CHECK_INTERVAL_SECONDS='5.0'; " +
    "`$env:AUTO_LOW_RISK_SIMULATION_ENABLED='true'; " +
    ".\backend\.venv\Scripts\uvicorn.exe backend.app.main:app --host 127.0.0.1 --port 8000"
)

Write-Host "Starting AURA-Ops Dashboard on http://localhost:5173..." -ForegroundColor Green
Start-Process powershell -ArgumentList @(
    "-NoExit",
    "-Command",
    "Set-Location '$RepoRoot\frontend'; npm.cmd run dev"
)

Write-Host ""
Write-Host "Open in browser:" -ForegroundColor Yellow
Write-Host "  Dashboard : http://localhost:5173"
Write-Host "  API Docs  : http://127.0.0.1:8000/docs"
Write-Host "  Health    : http://127.0.0.1:8000/health"
