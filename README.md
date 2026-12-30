# GII: Global Investment Intelligence

Programa local e pessoal que guarda **o que se sabia em cada data**, resume a semana num boletim e mostra os riscos da sua carteira.

> **Estado:** kit inicial. O programa ainda não foi criado. Ele nasce a partir da etapa E0 de `docs/00_especificacao_implementacao.md`.

## Preparar o ambiente (Windows)

Precisa de Python 3.12 e Git. No PowerShell ou no CMD:

```powershell
cd C:\dev\gii
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -e ".[dev]" -c requirements.lock
copy .env.example .env
.\rodar_testes.bat
```

O último comando deve terminar com **VERDE**.

## Uso (a partir da etapa indicada)

| Arquivo | O que faz | Desde |
|---|---|---|
| `iniciar_gii.bat` | Abre a interface | E0 |
| `atualizar_dados.bat` | Captura os dados do dia | E1 |
| `rodar_testes.bat` | Confere o programa | já funciona |

## Onde ficam seus dados

`dados/`, `resultados/`, `logs/` e `.env` ficam só no seu computador e nunca vão para o GitHub. O passo a passo do agendamento e do backup entra aqui na etapa E2.
