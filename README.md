# GII: Global Investment Intelligence

Programa local e pessoal que guarda **o que se sabia em cada data**, resume a semana num boletim e mostra os riscos da sua carteira.

> **Estado:** todas as etapas implementadas, menos a E5, em espera. Falta o teste com dados reais. O andamento está em `PROGRESS.md`.

## Instalar sem Python nem Git

Baixe `GII-Setup.exe` em [Releases](https://github.com/ehmafra-cloud/gii/releases/latest) e avance até o fim. O programa fica em `C:\GII`. Instalar uma versão nova ou desinstalar não apaga `dados/`, `resultados/`, `.env`, `configs/app.yaml` nem `configs/experimento.yaml`. Os comandos abaixo funcionam ali como `C:\GII\gii.bat <comando>`.

O resto deste arquivo é para quem usa a pasta do repositório.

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
| `testar_tudo.bat` | Confere o programa, as fontes e os seus dados, e grava `logs/teste_completo.txt` | E13 |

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
| `gii rebuild` | Refaz o banco a partir das capturas guardadas |
| `gii bulletin` | Gera os boletins que faltam. Com `--republish 2027-S03`, cria uma nova edição ao lado da original |
| `gii dossier` | Grava um texto para você levar a uma IA. Com `--valores`, inclui totais em reais |
| `gii verify` | Confere cada etapa com os seus dados |
| `gii exp list`, `register`, `run`, `open` | Experimentos do Laboratório |
| `gii backup` | Copia seus dados para a pasta de backup |
| `gii restore <pasta>` | Traz um backup de volta, só numa instalação sem capturas |
| `gii purge <fonte>` | Apaga os dados de uma fonte, aqui e no backup, quando a licença termina |

## Primeira captura

1. Abra `iniciar_gii.bat` e vá em **Fontes e termos**. Leia os termos de cada fonte e responda às três perguntas.
2. Em **Saúde dos dados**, clique em **Atualizar agora**. A primeira vez pode levar alguns minutos.
3. Repita **Atualizar agora** nos outros dias: o que o GII não captura num dia, e a fonte muda depois, se perde.

## Boletim semanal

Sai sozinho na primeira **atualização** feita depois do domingo que encerra a semana, no horário de São Paulo. Semana sem nenhuma atualização vira **semana perdida**, sem boletim. Os arquivos ficam em `resultados/boletins/` e abrem sem internet.

## Carteira e preços

Tudo na tela **Carteira**. Nenhum cadastro é necessário.

1. **Editar ou enviar:** preencha a tabela, ou envie um CSV, e grave. Cada gravação é uma versão nova.
2. **Arquivos de preço:** abra a página oficial, leia os termos e clique em **Baixar** nos anos que quiser. Deixe os arquivos na pasta Downloads ou em `C:\dados_bolsa`, sem descompactar. Para usar outra pasta, escreva `GII_PRICES_DIR=` no `.env`.
3. **EUA:** o Stooq encerra a oferta em 01/01/2027. Baixe o arquivo antes disso.
4. **Preço de hoje:** em **Fontes e termos**, leia e responda os termos de "brapi.dev, último preço da B3".

O GII não acessa os sites da B3, do Stooq nem do Yahoo: os botões abrem no seu navegador. Os preços ficam só na memória e não são gravados.

## Backup

1. Escolha uma pasta **fora** da pasta do GII: um HD externo ou uma pasta do OneDrive.
2. Abra o arquivo `.env`, na pasta do GII, e escreva o caminho completo:

   ```
   GII_BACKUP_DIR=D:\Backup_GII
   ```

3. Em **Saúde dos dados**, clique em **Fazer backup agora**. Depois disso, a cópia é feita sozinha uma vez por dia, ao fim da atualização.

O `.env` **não** entra no backup: guarde suas chaves em outro lugar.

**Se o computador falhar:** instale o GII em outro, sem capturar nada, e rode `.venv\Scripts\gii restore D:\Backup_GII`.

## Atualizar sozinho todo dia às 20h

**Jeito rápido.** Troque a pasta se a sua não for `C:\dev\gii` e cole no PowerShell:

```powershell
Register-ScheduledTask -TaskName "GII" -Action (New-ScheduledTaskAction -Execute "C:\dev\gii\atualizar_dados.bat") -Trigger (New-ScheduledTaskTrigger -Daily -At "20:00") -Settings (New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries)
```

**Pela janela do Agendador**

1. Tecla Windows, digite **Agendador de Tarefas** e abra.
2. À direita, **Criar Tarefa...**. Em **Geral**, nome `GII`.
3. **Disparadores**, **Novo...**: Diariamente, 20:00:00.
4. **Ações**, **Novo...**: Iniciar um programa, `C:\dev\gii\atualizar_dados.bat`.
5. **Condições**: desmarque "Iniciar a tarefa somente se o computador estiver ligado à rede elétrica".
6. **Configurações**: marque "Executar a tarefa o mais cedo possível após uma inicialização agendada ter sido perdida".
7. **OK**.

Uma janela preta abre às 20h e fecha sozinha. A tarefa só roda com o computador ligado e você conectado ao Windows; se ele estava desligado, roda depois que você entrar. Para conferir, veja **Saúde dos dados** no dia seguinte. Para parar, exclua a tarefa `GII` no Agendador.

## Onde ficam seus dados

`dados/`, `resultados/`, `logs/` e `.env` ficam só no seu computador e nunca vão para o GitHub.
