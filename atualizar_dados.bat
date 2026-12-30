@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto sem_ambiente
if not exist "src\gii\sources\runner.py" goto sem_programa
".venv\Scripts\python.exe" -m gii.cli update
set CODIGO=%errorlevel%
if "%CODIGO%"=="3" echo Ja existe uma atualizacao em andamento.
if "%CODIGO%"=="1" echo Houve falhas. Abra o GII e veja a tela Saude dos dados.
exit /b %CODIGO%

:sem_ambiente
echo Ambiente nao encontrado. Siga a secao 13.1 da especificacao.
exit /b 1

:sem_programa
echo A captura ainda nao foi criada. Ela nasce na etapa E1.
exit /b 1
