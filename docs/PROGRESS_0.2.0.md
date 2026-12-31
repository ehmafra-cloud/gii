# PROGRESS da versão 0.2.0 (só para consulta)

Atualize ao fim de cada etapa, com o modelo da seção 12 da especificação.

## Resumo

| Fase | Etapa | Nome | Estado |
|---|---|---|---|
| 1 | E0 | Fundação | na `main`; o CI ainda não rodou |
| 1 | E1 | Cofre, termos e primeiras capturas | na `main`, com captura real; o CI ainda não rodou |
| 1 | E2 | Rotina diária, CVM e backup | na `main`; o CI ainda não rodou |
| 1 | E3 | Banco e Explorador | na `main`; o CI ainda não rodou |
| 1 | E4 | Boletim semanal | na `main`; o CI ainda não rodou |
| 1 | E5 | Preços | em espera (especificação, seção 18) |
| 1 | E6 | Carteira | na `main`; CI e testes do usuário verdes |
| 1 | E7 | Dossiê e fechamento da fase 1 | na `main`; CI e testes do usuário verdes |
| | | **Ponto de decisão** | |
| 2 | E8 | Fatores e tela Sinais | na `main`; CI e testes do usuário verdes |
| 2 | E9 | Laboratório | na `main`; CI e testes do usuário verdes |
| 2 | E10 | Brasil: juros e fundos | na `main`; CI e testes do usuário verdes |
| 2 | E11 | EUA e posicionamento | na `main`; CI e testes do usuário verdes |
| 2 | E12 | Detecção e teses | na `main`; CI e testes do usuário verdes |
| 2 | E13 | Acompanhamento e fechamento da fase 2 | na `main`; CI e testes do usuário verdes |

## Kit inicial (30/12/2026)
**Testado no Linux, Python 3.12:** instalação com `requirements.lock`, `ruff`, os quatro testes do esqueleto e os dois temas num app de exemplo.
**Conferido:** todos os pacotes fixados têm versão para Windows de 64 bits.
**NÃO testado:** execução no Windows (instalação e arquivos `.bat`) e qualquer fonte real.

## E0: Fundação (30/12/2026)
**Status:** parcial. O código está completo; faltam o CI nos dois sistemas e o aceite do usuário.
**Implementado:** `core/` (caminhos, configuração, relógio, log, segredos, diagnóstico), comandos `version`, `diagnose` e `logs --last-error`, telas Início e Ajuda e auditoria, temas claro e escuro.
**Testado com dados sintéticos:** os seis testes obrigatórios da E0, com T13 e T14 (parte do relógio), no Linux com Python 3.12.
**Testado com amostras escritas à mão:** não se aplica.
**Testado com amostras reais:** não se aplica.
**Testado ao vivo:** não se aplica, a etapa não usa a internet.
**Testado no navegador (Chrome, Linux):** as duas telas nos dois temas, o botão de diagnóstico e um erro provocado em `configs/app.yaml`.
**Testado no Windows:** pelo usuário, no Windows 10 com Python 3.12.10: instalação e `rodar_testes.bat` verde (54 testes); `iniciar_gii.bat` iniciou o servidor. O CI ainda não rodou.
**NÃO testado:** aparência das telas e botão de diagnóstico no Windows (aguardam o usuário), `atualizar_dados.bat`, tempo de abertura das telas, Streamlit 1.52 (só a versão fixada, 1.69).
**Decisões e dúvidas:** ver docs/DECISOES.md
**Pendências para o usuário:** seguir o roteiro de aceite da E0.
**Como retomar:** conferir o CI do PR, fazer o merge e pedir a E1.

## E1: Cofre, termos e primeiras capturas (30/12/2026)
**Status:** concluída, com merge antes do CI por decisão do usuário (o CI do GitHub ficou parado na fila).
**Implementado:** cofre, registros em `dados/estado/`, termos, conectores de `bcb_sgs`, `bcb_focus`, `tesouro_direto` e `nefin_factors` (só captura), rotina com periodicidade por recurso, comandos `terms`, `fetch` e `update`, telas Fontes e termos e Saúde dos dados.
**Testado com dados sintéticos:** os dez testes obrigatórios da E1, com T3 (cofre), T6, T12 e T16, no Linux com Python 3.12.
**Testado com amostras escritas à mão:** respostas mínimas simuladas para as quatro fontes.
**Testado com amostras reais:** NÃO.
**Testado ao vivo:** sim, pelo usuário, em 30/12/2026: todas as fontes que aceitou ficaram "Em dia", e os 4 testes `live` passaram. Eles conferem uma consulta por fonte: campos do SGS e do Focus; no Tesouro e no NEFIN, só que veio um CSV.
**Testado no navegador (Chrome, Linux):** aceite, atualização com andamento, falha de uma fonte e download do bruto, com um servidor local de mentira.
**Testado no Windows:** pelo usuário, `rodar_testes.bat` verde (114 testes).
**NÃO testado:** nomes das colunas do Tesouro e do NEFIN; conteúdo dos demais arquivos capturados.
**Decisões e dúvidas:** ver docs/DECISOES.md
**Pendências para o usuário:** nenhuma.
**Como retomar:** seguir para a E2.

## E2: Rotina diária, CVM e backup (30/12/2026)
**Status:** concluída, com merge antes do CI por decisão do usuário.
**Implementado:** captura da CVM (informe diário e cadastro; DFP, ITR e CDA desligados por padrão), `gii backup`, `gii restore` e `gii purge`, backup diário automático, limite de disco, faixa de avisos em todas as telas, passo a passo do Agendador no `README.md`.
**Testado com dados sintéticos:** os oito testes obrigatórios da E2, no Linux com Python 3.12.
**Testado com amostras escritas à mão:** respostas mínimas simuladas da CVM.
**Testado com amostras reais:** NÃO.
**Testado ao vivo:** pelo usuário, em parte: o backup em `C:\Backup_GII` tem os mesmos 192 arquivos de `dados/brutos`. O total é compatível com a captura da CVM; falta a confirmação na tela.
**Testado no navegador (Chrome, Linux):** aceite, atualização, backup automático e pelo botão, com um servidor local de mentira.
**Testado no Windows:** pelo usuário. A primeira rodada deu VERMELHO: 136 passaram e 1 falhou, por um defeito real em gravações simultâneas. Corrigido: `rodar_testes.bat` verde (142 testes) e o teste que falhou passou em 20 repetições.
**NÃO testado:** Agendador de Tarefas (o usuário não quer agendar por enquanto); OneDrive e HD externo. A reconstrução do banco depois de `restore` e `purge` entra na E3.
**Decisões e dúvidas:** ver docs/DECISOES.md
**Pendências para o usuário:** confirmar na tela se as fontes da CVM estão "Em dia".
**Como retomar:** seguir para a E3.

## E3: Banco e Explorador (30/12/2026)
**Status:** concluída, com merge antes do CI por decisão do usuário.
**Implementado:** banco DuckDB derivado dos brutos, leitura de SGS, Focus e Tesouro, viagem no tempo, avisos de qualidade, `gii rebuild`, banco atualizado pela rotina, por `restore` e por `purge`, tela Explorador.
**Testado com dados sintéticos:** T1 a T5, T7 a T9, T11, T14 e os sete testes da etapa, no Linux com Python 3.12. T1, T2, T4, T5 e T7 são testes de propriedade contra uma segunda implementação em Python puro. Arquivo do Tesouro com 250 mil linhas: primeira leitura em 4 s, segunda em 2 s.
**Testado com amostras escritas à mão:** respostas no formato das três fontes.
**Testado com amostras reais:** NÃO.
**Testado ao vivo:** pelo usuário: banco montado com os arquivos reais e roteiro do Explorador seguido. Ele informou que "tudo funcionou", sem detalhar valores.
**Testado no navegador (Chrome, Linux):** Explorador nos dois temas, com viagem no tempo; abriu em cerca de 1 segundo com dados de exemplo.
**Testado no Windows:** pelo usuário: 170 de 171 passaram. A falha era do teste, que esperava o arquivo de trava, apagado pelo Windows. Corrigido e repetido com sucesso.
**NÃO testado:** reconstrução com um ano de capturas.
**Decisões e dúvidas:** ver docs/DECISOES.md
**Pendências para o usuário:** nenhuma.
**Como retomar:** seguir para a E4.

## E4: Boletim semanal (30/12/2026)
**Status:** concluída, com merge antes do CI por decisão do usuário.
**Implementado:** boletim por semana ISO em HTML, Markdown e manifesto, com SVG próprio; geração pela rotina e por `gii bulletin`; nova edição com `--republish`; semanas perdidas; tela Boletins com leitura, conferência do SHA-256 e comparação.
**Testado com dados sintéticos:** os sete testes obrigatórios da E4, com T12 e T15, no Linux com Python 3.12.
**Testado com amostras escritas à mão:** duas semanas simuladas de SGS e Tesouro.
**Testado com amostras reais:** NÃO.
**Testado ao vivo:** NÃO. O primeiro boletim real sai na primeira atualização a partir de 04/01/2027.
**Testado no navegador (Chrome, Linux):** tela Boletins e o HTML aberto fora do app, sem internet, no tema escuro.
**Testado no Windows:** pelo usuário, `rodar_testes.bat` verde (202 testes).
**NÃO testado:** dados reais, impressão.
**Decisões e dúvidas:** ver docs/DECISOES.md
**Pendências para o usuário:** atualizar numa segunda-feira e conferir dois números com os sites de origem.
**Como retomar:** conferir o primeiro boletim real.

## E6: Carteira (30/12/2026)
**Status:** parcial. O código está completo; faltam o CI e o aceite do usuário.
**Implementado:** carteira em CSV ou numa tabela na tela, com versões por data; valor em reais, exposições, concentração, simulação de aporte; preço da B3 consultado na hora, sem gravar; leitura dos arquivos da B3 e do Stooq baixados pelo usuário, com links na tela; variação, volatilidade, maior queda e correlação; seção Carteira no boletim, só com percentuais; especificação 1.3.
**Testado com dados sintéticos:** os oito testes obrigatórios da E6 e os cinco da seção 18.5, no Linux com Python 3.12. Leitura de um arquivo de 590 MB, tamanho aproximado de um ano da B3: 1 segundo.
**Testado com amostras escritas à mão:** arquivos no formato da B3 e do Stooq e resposta no formato da brapi.
**Testado com amostras reais:** NÃO.
**Testado ao vivo:** NÃO. Há um teste `live` para a lista da brapi. O link direto da B3 não foi aberto daqui.
**Testado no navegador (Chrome, Linux):** as cinco abas da Carteira e Fontes e termos, com um servidor local de mentira.
**Testado no Windows:** NÃO.
**NÃO testado:** arquivos reais da B3 e do Stooq, envio de CSV pelo navegador, tempo de leitura no computador do usuário.
**Decisões e dúvidas:** ver docs/DECISOES.md
**Pendências para o usuário:** baixar o arquivo do Stooq até 31/12/2026; responder os termos da lista da brapi; preencher a carteira e comparar com a corretora.
**Como retomar:** conferir o aceite e pedir a E7.

## E7 a E13 (31/12/2026)
**Status:** na `main`. CI verde nos dois sistemas e `testar_tudo.bat` verde no Windows do usuário em 31/12/2026: 332 testes, 13 fontes reais, 24 conferências sem falha.
**Implementado:** dossiê; sinal A0, registro, execução, abertura única, portões, decisão e acompanhamento; leitura do NEFIN e da CVM; juros do Brasil e fundos; BLS, BEA, Fed, Fed da Filadélfia e CFTC; detecções; teses; oito telas novas; novas seções do boletim; `gii verify`, `gii exp` e `testar_tudo.bat`.
**Testado com dados sintéticos:** todos os testes obrigatórios da E7 à E13, no Linux com Python 3.12, mais um percurso inteiro, da pasta vazia à restauração do backup. A lista está em `docs/ROTEIRO_DE_TESTES.md`.
**Testado com amostras escritas à mão:** arquivos no formato de cada fonte.
**Testado com amostras reais:** NÃO.
**Testado ao vivo:** NÃO. Formatos conferidos em páginas oficiais: Fed, CFTC, BLS e nomes de arquivo do Fed da Filadélfia. Conferidos só por terceiros: colunas do cadastro da CVM e do NEFIN.
**Testado no navegador (Chrome, Linux):** as oito telas novas, com dados de exemplo.
**Testado no Windows:** NÃO.
**NÃO testado:** qualquer fonte nova com internet; endereço das planilhas da Filadélfia sem o código que a página acrescenta; BEA, que exige chave; tempo de leitura da CVM no computador do usuário.
**Decisões e dúvidas:** ver docs/DECISOES.md
**Pendências para o usuário:** aceitar os termos das fontes novas, rodar `testar_tudo.bat` e enviar `logs/teste_completo.txt`; escolher a regra do experimento.
**Como retomar:** corrigir o que o relatório apontar. A tag `v0.2.0` só depois do aceite.

## Instalador (31/12/2026)
**Implementado:** `GII-Setup.exe`, com Python próprio, janela para abrir e encerrar, e publicação em Releases a partir de uma tag `v*`.
**Testado no Windows do GitHub:** instalar, abrir todas as telas, atualizar, reinstalar e desinstalar, sem outro Python no caminho.
**NÃO testado:** a instalação à mão, com cliques, no computador do usuário. O instalador não tem assinatura digital, e o Windows avisa.

## Pendências do usuário
Ver a seção 14 da especificação.
