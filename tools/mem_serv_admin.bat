@echo off
chcp 65001 >nul
cd /d "%~dp0.."
set "PY=C:\Users\43432\.workbuddy\binaries\python\versions\3.13.12\python.exe"
if not exist "%PY%" set "PY=python"

echo ==========================================
echo  memread local service (needs admin)
echo  keep this window open, close = stop
echo ==========================================
echo.

"%PY%" tools\memread.py serve

echo.
echo service stopped.
pause
