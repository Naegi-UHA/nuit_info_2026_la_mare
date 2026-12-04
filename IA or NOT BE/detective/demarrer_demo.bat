@echo off
rem Double-clic : installe ce qui manque la premiere fois, lance le serveur et ouvre le musee.
cd /d "%~dp0"
set "VENV=..\..\.venv"
set "PY=%VENV%\Scripts\python.exe"
if exist "%PY%" goto verifier
echo Premiere fois sur ce PC : installation, une a deux minutes...
py -3 -m venv "%VENV%" 2>nul || python -m venv "%VENV%"
if not exist "%PY%" goto sans_python
>"%VENV%\.gitignore" echo *
:verifier
"%PY%" -c "import openai, dotenv, pydantic, fastapi, uvicorn, spylls, yaml" 2>nul && goto lancer
echo Installation des composants...
"%PY%" -m pip install --disable-pip-version-check -r requirements-web.txt || goto echec
:lancer
echo Laisse cette fenetre ouverte tant que tu visites le musee.
"%PY%" -m backend.main --open
pause
exit /b
:sans_python
echo Python est introuvable. Installe-le depuis python.org en cochant "Add python.exe to PATH", puis relance.
pause
exit /b 1
:echec
echo L'installation a echoue. Verifie la connexion internet, puis relance.
pause
exit /b 1
