# GII: Global Investment Intelligence

Programa local e pessoal que transforma dados públicos do Brasil, dos EUA e do mundo num **pacote de contexto para uma IA interpretar**. Você aperta um botão, leva o arquivo ao Claude e pergunta o que quiser, em português simples.

O GII não recomenda comprar nem vender. Ele entrega fatos com código, previsões com a margem de erro que tiveram no passado, cenários, contradições e o que falta. Depois confere se a IA citou os números certos e guarda as previsões dela para dar nota mais tarde.

> O que está pronto e o que ainda não foi testado com dados reais está em `PROGRESS.md`.

## Usar

1. Abra o **GII** (ícone na área de trabalho, ou `iniciar_gii.bat`).
2. Só na primeira vez: em **Fontes**, leia os termos e responda. Há um aceite único para as fontes abertas.
3. Clique em **Atualizar e gerar pacote**. A primeira vez demora, porque baixa anos de história.
4. Baixe o **ZIP** do pacote e arraste para uma conversa no Claude. Peça: *"Analise este pacote."*
5. Só na primeira vez: baixe também a **Skill** `gii-analista` e adicione ao Claude, se a sua conta permitir. Ela ensina a IA a ler o pacote.
6. Salve a resposta da IA na pasta Downloads com o nome que ela indicar. O GII acha sozinho e confere.

**Sem arrastar nada (opcional).** Com o aplicativo do Claude neste computador, instale a extensão que está no **Painel**, em *Opcional: ligar o Claude direto ao GII*. Depois é só pedir: *"Analise o último pacote do GII."* Ela também registra a resposta e, se você pedir, atualiza os dados.

**Preços das ações (opcional).** Na tela **Fontes** há um link para a página oficial da B3. Baixe os arquivos anuais e deixe na pasta Downloads, sem descompactar. O GII não acessa a B3, o Stooq nem o Yahoo: os botões abrem no seu navegador.

## Instalar sem Python nem Git

Baixe `GII-Setup.exe` em [Releases](https://github.com/ehmafra-cloud/gii/releases/latest) e avance até o fim. O programa fica em `C:\GII`. Instalar uma versão nova ou desinstalar não apaga `dados/`, `pacotes/`, `respostas/`, `.env` nem `configs/app.yaml`. Os comandos abaixo funcionam ali como `C:\GII\gii.bat <comando>`.

## Preparar o ambiente (pasta do repositório, Windows)

Precisa de Python 3.12 e Git. No CMD:

```bat
cd /d C:\dev\gii
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -e ".[dev]" -c requirements.lock
copy .env.example .env
rodar_testes.bat
```

O último comando deve terminar com **VERDE**.

| Arquivo | O que faz |
|---|---|
| `iniciar_gii.bat` | Abre a interface |
| `atualizar_programa.bat` | Baixa a versão nova do GII e abre o programa |
| `atualizar_dados.bat` | Atualiza e gera o pacote, sem abrir a tela |
| `rodar_testes.bat` | Confere o programa |
| `testar_tudo.bat` | Confere o programa, as fontes e os seus dados, e grava `logs/teste_completo.txt` |

## Comandos

Rode com `.venv\Scripts\gii <comando>`:

| Comando | O que faz |
|---|---|
| `gii run` | Atualiza, gera o pacote e lê as respostas novas |
| `gii update`, `gii package` | Só atualiza; só gera o pacote |
| `gii reply <arquivo>`, `gii score` | Confere uma resposta; mostra o placar das previsões |
| `gii terms list`, `gii terms ack <fonte>` | Estado das fontes; registra o seu aceite |
| `gii fetch <fonte>` | Captura uma fonte agora |
| `gii rebuild` | Refaz o banco a partir das capturas |
| `gii backup`, `gii restore <pasta>`, `gii purge <fonte>` | Cópia de segurança; volta dela; apaga uma fonte |
| `gii prices scan`, `gii prices clear` | Lê os arquivos da B3 baixados; apaga os preços guardados |
| `gii extension`, `gii mcp` | Grava a extensão do Claude; servidor local que ela usa |
| `gii verify`, `gii diagnose`, `gii logs --last-error` | Confere seus dados; diagnóstico sem segredos; último erro |

## Backup

Escreva no `.env`, na pasta do GII, o caminho de uma pasta **fora** dela, de preferência em outro disco:

```
GII_BACKUP_DIR=D:\Backup_GII
```

A cópia é feita sozinha uma vez por dia, no fim da atualização. O `.env` e os preços da B3 não entram nela. **Se o computador falhar:** instale o GII em outro, sem capturar nada, e rode `gii restore D:\Backup_GII`.

## Onde ficam seus dados

`dados/`, `pacotes/`, `respostas/`, `cache/`, `logs/` e `.env` ficam só no seu computador e nunca vão para o GitHub. A atualização automática fica desligada: o GII só trabalha quando você pede.
