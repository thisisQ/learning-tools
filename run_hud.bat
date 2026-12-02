@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
title newtools HUD
cd /d "%~dp0"

rem ===============================================================
rem  Opens IDLE: nothing is captured until you click START.
rem  START = take over combat (needs the Pico board plugged in).
rem  No board = start refuses and says why (no silent read-only).
rem
rem  Combat modes (tab "功能面板" -> "战斗"). Choosing a mode also
rem  resets the map selection; press 确定 on the map page to apply
rem  (works while running: no restart needed).
rem    hold      定点：left map, click a platform = stand point; it
rem              walks there and holds, knocked away -> walk back
rem              first (no attacking while returning)
rem    platform  平台：left map, click platforms to add/remove
rem              (right list is read-only), closed-loop patrol 04 5.2
rem    full      全图：every platform in this map, unreachable skipped
rem
rem  Map is detected by OCR from the minimap title bar. First
rem  detection needs 2 agrees (about 1s), switching maps needs 3.
rem
rem  Tabs:
rem    STATE   live numbers (fps / map / platform snap / timing)
rem    功能面板 MAP    left click = select / set hold point, right = read-only
rem             COMBAT mode + hold radius factor (k x body width)
rem             TEMPLATE upload name-tag & facing templates
rem
rem  Optional args:
rem    --map 104010000   skip OCR and force a map
rem ===============================================================

set "PYBASE=C:\Users\43432\.workbuddy\binaries\python\versions"
set "PY="
if exist "%PYBASE%\current\python.exe" set "PY=%PYBASE%\current\python.exe"
if not defined PY for /d %%d in ("%PYBASE%\*") do if exist "%%d\python.exe" set "PY=%%d\python.exe"
if not defined PY set "PY=python"

echo Interpreter: %PY%
echo.
"%PY%" ui\hud.py %*

echo.
echo === closed (exit code %errorlevel%) ===
pause >nul
