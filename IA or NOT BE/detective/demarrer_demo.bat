@echo off
rem Double-clic : lance le serveur et ouvre le musee dans le navigateur.
cd /d "%~dp0"
set "PY=..\..\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" -m backend.main --open
pause
