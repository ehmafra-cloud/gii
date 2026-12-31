@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto sem_ambiente
".venv\Scripts\python.exe" -m ruff check .
if errorlevel 1 goto falhou
".venv\Scripts\python.exe" -m ruff format --check .
if errorlevel 1 goto falhou
".venv\Scripts\python.exe" -m pytest -n auto --cov
if errorlevel 1 goto falhou
echo.
echo VERDE: todas as verificacoes passaram.
exit /b 0

:falhou
echo.
echo VERMELHO: alguma verificacao falhou. Veja as mensagens acima.
exit /b 1

:sem_ambiente
echo Ambiente nao encontrado. Siga o README, parte Preparar o ambiente.
exit /b 1
