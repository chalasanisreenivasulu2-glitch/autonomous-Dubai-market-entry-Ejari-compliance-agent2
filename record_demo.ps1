# record_demo.ps1 — Automated demo recording for SettleDXB
# Works on Windows PowerShell 5.1 AND PowerShell 7+
# Run: powershell -ExecutionPolicy Bypass -File record_demo.ps1

$ErrorActionPreference = "Stop"
$ProjectRoot = $PSScriptRoot
Set-Location $ProjectRoot

$OutputVideo = "settledxb_demo.mp4"
$FrameDir    = "frames_tmp"
$FpsTarget   = 2
$Duration    = 90

Write-Host "=== SettleDXB Automated Demo Recording ===" -ForegroundColor Cyan
Write-Host ""

# --- 1. Cleanup ---
Write-Host "[1/6] Cleaning up..." -ForegroundColor Yellow
Remove-Item demo_compliance_packet.pdf -ErrorAction SilentlyContinue
Remove-Item $OutputVideo -ErrorAction SilentlyContinue
Remove-Item ffmpeg_log.txt -ErrorAction SilentlyContinue
if (Test-Path $FrameDir) { Remove-Item $FrameDir -Recurse -Force }
New-Item -ItemType Directory -Path $FrameDir | Out-Null

# --- 2. Confirm ffmpeg ---
Write-Host "[2/6] Checking ffmpeg..." -ForegroundColor Yellow
$ffmpeg = Get-Command ffmpeg -ErrorAction SilentlyContinue
if (-not $ffmpeg) {
    Write-Host "ERROR: ffmpeg not found on PATH." -ForegroundColor Red
    exit 1
}

# --- 3. Build ffmpeg capture (foreground, runs in parallel with demo) ---
Write-Host "[3/6] Starting ffmpeg screen capture for $Duration sec..." -ForegroundColor Yellow

$ffmpegArgs = @(
    "-f", "gdigrab",
    "-framerate", "$FpsTarget",
    "-i", "desktop",
    "-t", "$Duration",
    "-c:v", "libx264",
    "-preset", "medium",
    "-crf", "23",
    "-pix_fmt", "yuv420p",
    "-y",
    $OutputVideo
)

$ffmpegProc = Start-Process -FilePath "ffmpeg" `
    -ArgumentList $ffmpegArgs `
    -NoNewWindow `
    -PassThru `
    -RedirectStandardError "ffmpeg_log.txt"

Write-Host "   ffmpeg PID: $($ffmpegProc.Id)"
Start-Sleep -Seconds 2

# --- 4. Run the demo (auto-approve) ---
Write-Host "[4/6] Running SettleDXB demo..." -ForegroundColor Yellow
Write-Host ""
"y" | python run_demo.py

# --- 5. Open the generated PDF for capture ---
Write-Host ""
Write-Host "[5/6] Opening PDF for capture..." -ForegroundColor Yellow
if (Test-Path "demo_compliance_packet.pdf") {
    Start-Process "demo_compliance_packet.pdf"
}

# --- 6. Wait for ffmpeg to finish ---
Write-Host ""
Write-Host "[6/6] Waiting for ffmpeg capture to complete..." -ForegroundColor Yellow
while (-not $ffmpegProc.HasExited) {
    Start-Sleep -Seconds 2
    Write-Host "   ..."
}

Write-Host ""
if (Test-Path $OutputVideo) {
    $sizeMB = [math]::Round((Get-Item $OutputVideo).Length / 1MB, 2)
    Write-Host "=== Recording complete ===" -ForegroundColor Green
    Write-Host "Output: $((Resolve-Path $OutputVideo).Path)"
    Write-Host "Size:   $sizeMB MB"
    Write-Host ""
    Write-Host "Review with: Start-Process $OutputVideo" -ForegroundColor Cyan
} else {
    Write-Host "=== ERROR: $OutputVideo not created ===" -ForegroundColor Red
    Write-Host "Check ffmpeg_log.txt for details."
    if (Test-Path "ffmpeg_log.txt") {
        Write-Host "--- ffmpeg log (last 20 lines) ---" -ForegroundColor Yellow
        Get-Content ffmpeg_log.txt -Tail 20
    }
}