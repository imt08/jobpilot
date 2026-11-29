#!/usr/bin/env bash
# JobPilot setup for macOS / Linux. Safe to run again any time.
# Usage: bash setup.sh [--with-latex]
set -e
cd "$(dirname "$0")"
step(){ printf "\n==> %s\n" "$1"; }

step "Checking uv (Python manager)"
if ! command -v uv >/dev/null 2>&1; then
  [ -x "$HOME/.local/bin/uv" ] || curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi
uv --version

step "Installing Python libraries"; uv sync
step "Installing Chromium for PDFs"; uv run playwright install chromium

step "Checking Word/LibreOffice (needed for .docx resumes)"
if [ -d "/Applications/Microsoft Word.app" ] || command -v soffice >/dev/null || [ -d "/Applications/LibreOffice.app" ]; then
  echo "Converter found."
else
  echo "Install LibreOffice (free) from https://www.libreoffice.org/download/ if your resume is .docx"
fi

if [ "$1" = "--with-latex" ] || ls profile/resumes/*.tex >/dev/null 2>&1; then
  step "Installing Tectonic (LaTeX compiler)"
  mkdir -p .tools
  if [ ! -x .tools/tectonic ]; then (cd .tools && curl --proto '=https' --tlsv1.2 -fsSL https://drop-sh.fullyjustified.net | sh); fi
fi

step "Preparing your profile folder"; uv run jobpilot init-profile
step "Checking everything"; uv run jobpilot doctor
echo; echo "Setup finished. Back in Claude Code, type /job-setup to continue."
