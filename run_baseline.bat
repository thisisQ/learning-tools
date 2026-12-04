@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
title newtools baseline - READ ONLY, zero keys
cd /d "%~dp0"

rem ===============================================================
rem  只读基线：30 秒，一个按键都不发。
rem
rem  和 run_live.bat 的区别只有三点：
rem    * 没有 --send         => 只打印决策，不发任何键（角色不会动）
rem    * 没有 --map          => 让 OCR 自己识图，顺便验证地图识别
rem    * 没有 --stops        => 不巡航，纯观察
rem
rem  要看的三件事：
rem    [视] 人物的「分0.xx / 色0.xx / 代价0.xx」= 名字牌模板匹配分
rem         出现「人物：未找到」的秒数占比 = 识别丢失率
rem    [地] 世界(x,y) 逐秒差分 = 实际走速；吸附/平台/画布分 = 定位是否抖
rem    [动] 走位指令与实际位移是否对得上
rem
rem  日志自动存到 logs\live_YYYYMMDD_HHMMSS.txt
rem ===============================================================

set "PYBASE=C:\Users\43432\.workbuddy\binaries\python\versions"
set "PY="
if exist "%PYBASE%\current\python.exe" set "PY=%PYBASE%\current\python.exe"
if not defined PY for /d %%d in ("%PYBASE%\*") do if exist "%%d\python.exe" set "PY=%%d\python.exe"
if not defined PY set "PY=python"

echo Interpreter: %PY%
echo.
echo 请先切到游戏窗口、走到安全平台、站着别动。3 秒后开始抓屏...
echo.
timeout /t 3 >nul

"%PY%" tools\probe_combat.py --live --frames 300 --log logs

echo.
echo === finished (exit code %errorlevel%) ===
echo   日志在 logs\live_*.txt，双击最新的那个就能看。
pause >nul
