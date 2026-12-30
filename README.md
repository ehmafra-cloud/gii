# GII: Global Investment Intelligence

Programa local e pessoal que guarda **o que se sabia em cada data**, resume a semana num boletim e mostra os riscos da sua carteira.

> **Estado:** etapa E0 (Fundação). O app abre, se explica e gera diagnóstico, mas **ainda não captura dados**. O andamento está em `PROGRESS.md`.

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

Para trocar entre claro e escuro, use o menu de três pontos, no alto à direita.

## Comandos

Rode com `.venv\Scripts\gii <comando>`:

| Comando | O que faz |
|---|---|
| `gii version` | Mostra a versão |
| `gii diagnose` | Grava em `logs/` um diagnóstico sem chaves, para colar quando pedir ajuda |
| `gii logs --last-error` | Mostra o último erro completo |

## Onde ficam seus dados

`dados/`, `resultados/`, `logs/` e `.env` ficam só no seu computador e nunca vão para o GitHub. O passo a passo do agendamento e do backup entra aqui na etapa E2.
