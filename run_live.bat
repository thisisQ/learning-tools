@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
title newtools live probe - map 104010000
cd /d "%~dp0"

rem ===============================================================
rem  Double-click = LIVE run on Pico board (real HID key presses).
rem  The board must be plugged in and handshake OK (COMx), otherwise
rem  the probe prints "Pico not ready" and exits without sending keys.
rem
rem  Edit the line below to change parameters:
rem    --frames 300       run 300 frames (~30s)
rem    --map 104010000    current map (Triway). Must match, otherwise
rem                       the minimap will not match canvas and
rem                       [di] prints "wei ding" (unresolved).
rem    --stops 24,17      patrol platforms (P24 = where you stand now,
rem                       P17 = one JUMP_RIGHT away).
rem    --send             REAL key presses via Pico. Remove it to get a
rem                       read-only drill that sends ZERO keys.
rem ===============================================================

set "PYBASE=C:\Users\43432\.workbuddy\binaries\python\versions"
set "PY="
if exist "%PYBASE%\current\python.exe" set "PY=%PYBASE%\current\python.exe"
if not defined PY for /d %%d in ("%PYBASE%\*") do if exist "%%d\python.exe" set "PY=%%d\python.exe"
if not defined PY set "PY=python"

echo Interpreter: %PY%
echo.
"%PY%" tools\probe_combat.py --live --frames 300 --map 104010000 --stops 24,17 --log logs --send

echo.
echo === finished (exit code %errorlevel%) ===
echo   Output is also saved to logs\live_YYYYMMDD_HHMMSS.txt
echo   [shi] vision fps + player coords
echo   [di]  world pos + snapped platform + canvas score
echo   [zhan] combat FSM decision
echo   [dong] motion controller state
echo.
pause >nul
