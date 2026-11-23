@echo off
REM Double-click to open the job review page (no Claude needed). Close this window to stop it.
cd /d "%~dp0"
set UV=uv
where uv >nul 2>nul || set UV=%USERPROFILE%\.local\bin\uv.exe
"%UV%" run jobpilot review
