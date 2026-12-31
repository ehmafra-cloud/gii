@echo off
rem Baixa a versao nova do GII e abre o programa. Seus dados nao sao tocados.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto sem_ambiente
rem Tudo numa linha so: este arquivo pode mudar durante a atualizacao.
git checkout main && git pull && ".venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -e ".[dev]" -c requirements.lock && echo PRONTO: o GII foi atualizado. Abrindo... && call iniciar_gii.bat && exit /b 0
echo.
echo NAO DEU: copie as mensagens acima e envie na conversa.
pause
exit /b 1

:sem_ambiente
echo Ambiente nao encontrado. Siga o README, parte Preparar o ambiente.
pause
exit /b 1
