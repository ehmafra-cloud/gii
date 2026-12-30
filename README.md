# GII: Global Investment Intelligence

Programa local e pessoal que guarda **o que se sabia em cada data**, resume a semana num boletim e mostra os riscos da sua carteira.

> **Estado:** etapa E1. O GII captura e guarda dados do Banco Central, do Tesouro e do NEFIN, depois do seu aceite, mas **ainda não mostra os valores** (E3) **nem faz backup** (E2). O andamento está em `PROGRESS.md`.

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
| `gii terms list` | Mostra o estado de cada fonte |
| `gii terms ack <fonte>` | Registra o seu aceite dos termos |
| `gii update` | Captura o que está na hora, de todas as fontes liberadas |
| `gii fetch <fonte>` | Captura uma fonte agora, sem olhar a periodicidade |

## Primeira captura

1. Abra `iniciar_gii.bat` e vá em **Fontes e termos**. Leia os termos de cada fonte e responda às três perguntas.
2. Em **Saúde dos dados**, clique em **Atualizar agora**. A primeira vez pode levar alguns minutos.
3. Repita **Atualizar agora** nos outros dias: o que o GII não captura num dia, e a fonte muda depois, se perde.

## Onde ficam seus dados

`dados/`, `resultados/`, `logs/` e `.env` ficam só no seu computador e nunca vão para o GitHub. O passo a passo do agendamento e do backup entra aqui na etapa E2.
