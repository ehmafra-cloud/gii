@echo off
rem Comandos do GII. Exemplo: gii update
setlocal
set PYTHONHOME=
set PYTHONPATH=
set PYTHONNOUSERSITE=1
cd /d "%~dp0"
"%~dp0python\python.exe" -X utf8 -m gii.cli %*
exit /b %errorlevel%
