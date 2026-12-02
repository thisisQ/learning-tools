@echo off
chcp 65001 >nul
cd /d "%~dp0.."
set "PY=C:\Users\43432\.workbuddy\binaries\python\versions\3.13.12\python.exe"
if not exist "%PY%" set "PY=python"

echo ==========================================
echo  BeiDou memory probe (needs admin)
echo ==========================================
echo.

if not exist "logs" mkdir "logs"
"%PY%" tools\memread.py probe > "logs\mem_probe.txt" 2>&1
type "logs\mem_probe.txt"

echo.
echo ------------------------------------------
echo  saved to: %CD%\logs\mem_probe.txt
echo ------------------------------------------
pause
