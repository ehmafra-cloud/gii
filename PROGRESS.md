# PROGRESS

Atualize ao fim de cada etapa, com o modelo da seção 12 da especificação.

## Resumo

| Fase | Etapa | Nome | Estado |
|---|---|---|---|
| 1 | E0 | Fundação | na `main`; o CI ainda não rodou |
| 1 | E1 | Cofre, termos e primeiras capturas | na `main`, com captura real; o CI ainda não rodou |
| 1 | E2 | Rotina diária, CVM e backup | parcial: faltam o CI e o aceite no Windows |
| 1 | E3 | Banco e Explorador | não iniciada |
| 1 | E4 | Boletim semanal | não iniciada |
| 1 | E5 | Preços | não iniciada |
| 1 | E6 | Carteira | não iniciada |
| 1 | E7 | Dossiê e fechamento da fase 1 | não iniciada |
| | | **Ponto de decisão** | |
| 2 | E8 | Fatores e tela Sinais | não iniciada |
| 2 | E9 | Laboratório | não iniciada |
| 2 | E10 | Brasil: juros e fundos | não iniciada |
| 2 | E11 | EUA e posicionamento | não iniciada |
| 2 | E12 | Detecção e teses | não iniciada |
| 2 | E13 | Acompanhamento e fechamento da fase 2 | não iniciada |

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
**Status:** parcial. O código está completo; faltam o CI e o aceite do usuário.
**Implementado:** captura da CVM (informe diário e cadastro; DFP, ITR e CDA desligados por padrão), `gii backup`, `gii restore` e `gii purge`, backup diário automático, limite de disco, faixa de avisos em todas as telas, passo a passo do Agendador no `README.md`.
**Testado com dados sintéticos:** os oito testes obrigatórios da E2, no Linux com Python 3.12.
**Testado com amostras escritas à mão:** respostas mínimas simuladas da CVM.
**Testado com amostras reais:** NÃO.
**Testado ao vivo:** pelo usuário, em parte: o backup em `C:\Backup_GII` tem os mesmos 192 arquivos de `dados/brutos`. O total é compatível com a captura da CVM; falta a confirmação na tela.
**Testado no navegador (Chrome, Linux):** aceite, atualização, backup automático e pelo botão, com um servidor local de mentira.
**Testado no Windows:** pelo usuário. A primeira rodada deu VERMELHO: 136 passaram e 1 falhou, por um defeito real em gravações simultâneas. Corrigido; falta repetir.
**NÃO testado:** Agendador de Tarefas (o usuário não quer agendar por enquanto); OneDrive e HD externo. A reconstrução do banco depois de `restore` e `purge` entra na E3.
**Decisões e dúvidas:** ver docs/DECISOES.md
**Pendências para o usuário:** repetir `rodar_testes.bat`.
**Como retomar:** conferir a primeira captura da CVM e o primeiro backup, fazer o merge e pedir a E3.

## Pendências do usuário
Ver a seção 14 da especificação.
