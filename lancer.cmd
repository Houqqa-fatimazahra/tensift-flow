@echo off
rem Tensift Flow sous Windows : memes commandes que lancer.py (installer, preparer, verifier, demarrer).
rem Python 3.11 : avec Python 3.12 et plus, PySpark 3.5 plante sous Windows (bug SPARK-53759).
setlocal
cd /d "%~dp0"
rem « installer » part toujours de Python 3.11, pour pouvoir recreer un backend\.venv de mauvaise version.
if /i "%~1"=="installer" goto systeme
if exist "backend\.venv\Scripts\python.exe" (
  "backend\.venv\Scripts\python.exe" lancer.py %*
  exit /b %errorlevel%
)
:systeme
where py >nul 2>nul
if %errorlevel%==0 (
  py -3.11 lancer.py %*
) else (
  python lancer.py %*
)
exit /b %errorlevel%
