@echo off
cd /d "%~dp0"
echo Installation du detourage open source (CPU / Windows)...
py -3 -m pip install "rembg[cpu]"
if errorlevel 1 (
  echo Installation Python echouee. Verifiez Python 3.11 a 3.13 et votre connexion.
  pause
  exit /b 1
)
py -3 PREPARER_DETOURAGE_LOCAL.py
pause
