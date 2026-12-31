@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto sem_ambiente
if not exist "src\gii\ui\app.py" goto sem_programa
".venv\Scripts\python.exe" -m streamlit run "src\gii\ui\app.py"
exit /b %errorlevel%

:sem_ambiente
echo Ambiente nao encontrado. Siga o README, parte Preparar o ambiente.
pause
exit /b 1

:sem_programa
echo O programa ainda nao foi criado.
pause
exit /b 1
