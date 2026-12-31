@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto sem_ambiente
".venv\Scripts\python.exe" -X utf8 "scripts\testar_tudo.py"
set CODIGO=%errorlevel%
echo.
if "%CODIGO%"=="0" echo VERDE: todas as verificacoes passaram.
if not "%CODIGO%"=="0" echo HA ITENS A CORRIGIR: envie o arquivo logs\teste_completo.txt
if exist "logs\teste_completo.txt" start "" notepad "logs\teste_completo.txt"
exit /b %CODIGO%

:sem_ambiente
echo Ambiente nao encontrado. Siga o README, parte Preparar o ambiente.
exit /b 1
