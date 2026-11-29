# JobPilot setup for Windows. Safe to run again any time.
# Usage:  powershell -ExecutionPolicy Bypass -File setup.ps1 [-WithLatex] [-WithLibreOffice]
param([switch]$WithLatex, [switch]$WithLibreOffice)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Step($m) { Write-Host "`n==> $m" -ForegroundColor Cyan }

# 1. uv (installs and manages Python for us - no separate Python install needed)
Step "Checking uv (Python manager)"
$uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
if (-not $uv) { $uv = "$env:USERPROFILE\.local\bin\uv.exe" }
if (-not (Test-Path $uv)) {
    Write-Host "Installing uv..."
    powershell -ExecutionPolicy Bypass -c "irm https://astral.sh/uv/install.ps1 | iex"
    $uv = "$env:USERPROFILE\.local\bin\uv.exe"
}
& $uv --version

# 2. Python + libraries
Step "Installing Python libraries"
& $uv sync

# 3. Chromium (PDF rendering + browser-based job sources)
Step "Installing Chromium for PDFs"
& $uv run playwright install chromium

# 4. Word -> PDF: Microsoft Word if present, else LibreOffice
Step "Checking Word/LibreOffice (needed for .docx resumes)"
$hasWord = Test-Path "Registry::HKEY_CLASSES_ROOT\Word.Application"
$hasLO = (Test-Path "C:\Program Files\LibreOffice\program\soffice.exe")
if ($hasWord) { Write-Host "Microsoft Word found." }
elseif ($hasLO) { Write-Host "LibreOffice found." }
elseif ($WithLibreOffice) {
    Write-Host "Installing LibreOffice (free, ~350 MB)..."
    winget install --id TheDocumentFoundation.LibreOffice -e --accept-package-agreements --accept-source-agreements
} else { Write-Host "Neither Word nor LibreOffice found. Re-run with -WithLibreOffice if your resume is .docx." -ForegroundColor Yellow }

# 5. Tectonic (LaTeX) - only if asked or a .tex resume exists
$texResume = (Test-Path "profile\resumes") -and (Get-ChildItem "profile\resumes" -Filter *.tex -ErrorAction SilentlyContinue)
if ($WithLatex -or $texResume) {
    Step "Installing Tectonic (LaTeX compiler)"
    New-Item -ItemType Directory -Force .tools | Out-Null
    if (-not (Test-Path ".tools\tectonic.exe")) {
        $ver = "0.15.0"
        $zip = ".tools\tectonic.zip"
        Invoke-WebRequest "https://github.com/tectonic-typesetting/tectonic/releases/download/tectonic%40$ver/tectonic-$ver-x86_64-pc-windows-msvc.zip" -OutFile $zip
        Expand-Archive $zip -DestinationPath .tools -Force
        Remove-Item $zip
    }
    Write-Host "Tectonic ready."
}

# 6. Profile folders
Step "Preparing your profile folder"
& $uv run jobpilot init-profile

Step "Checking everything"
& $uv run jobpilot doctor
Write-Host "`nSetup finished. Back in Claude Code, type /job-setup to continue." -ForegroundColor Green
