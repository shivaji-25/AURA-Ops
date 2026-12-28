# Booking_backend Local No-Docker Launcher (Windows 11, 8 GB RAM friendly)
# Builds JARs once using cached Maven 3.9.16 and starts selected services with capped JVM heaps.
# Usage:
#   .\start_booking_services_local.ps1                        # builds & starts api-gateway only (lightest)
#   .\start_booking_services_local.ps1 -Services api-gateway,auth-service,catalog-service,booking-service

param(
    [string[]]$Services = @("api-gateway"),
    [switch]$SkipBuild
)

$ErrorActionPreference = "Stop"
$BookingRoot = "C:\Users\SUMITH KUMAR\Desktop\Desktop\Booking_backend"
$MvnCmd = "C:\Users\SUMITH KUMAR\.m2\wrapper\dists\apache-maven-3.9.16\0daed3be3ebd1c706f0e69e8b07c6b73f5cc4ea3dfce72a8d0ec2e849ca2ddb0\bin\mvn.cmd"

if (-not (Test-Path $BookingRoot)) {
    throw "Booking_backend folder not found at $BookingRoot"
}

foreach ($svc in $Services) {
    $svcDir = Join-Path $BookingRoot $svc
    $jarPath = Join-Path $svcDir "target\$svc-1.0.0.jar"

    if (-not $SkipBuild -or -not (Test-Path $jarPath)) {
        Write-Host "Building $svc..." -ForegroundColor Cyan
        Push-Location $svcDir
        try {
            & $MvnCmd package -DskipTests -q
            if ($LASTEXITCODE -ne 0) { throw "Build failed for $svc" }
        } finally {
            Pop-Location
        }
    }

    Write-Host "Starting $svc (heap capped: -Xms64m -Xmx160m -XX:+UseSerialGC)..." -ForegroundColor Green
    Start-Process powershell -ArgumentList @(
        "-NoExit",
        "-Command",
        "Set-Location '$svcDir'; java -Xms64m -Xmx160m -XX:+UseSerialGC -jar target\$svc-1.0.0.jar"
    )
    Start-Sleep -Seconds 2
}

Write-Host ""
Write-Host "Note: On 8 GB RAM, avoid running all 7 Java services at once (recommended: 2-4 services at a time)." -ForegroundColor Yellow
Write-Host "AURA-Ops auto-detects each service UP/DOWN on ports 8080-8086 every ~5 seconds."
