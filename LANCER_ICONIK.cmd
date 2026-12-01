@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>&1 || (echo Install Python 3.10 or newer. & pause & exit /b 1)
py -3 -m iconik.server
if errorlevel 1 pause
