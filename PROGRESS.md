# PROGRESS

Atualize ao fim de cada etapa, com o modelo da seção 12 da especificação.

## Resumo

| Fase | Etapa | Nome | Estado |
|---|---|---|---|
| 1 | E0 | Fundação | parcial: verde no Windows; faltam o CI e o fim do aceite |
| 1 | E1 | Cofre, termos e primeiras capturas | parcial: faltam o CI e a primeira captura real |
| 1 | E2 | Rotina diária, CVM e backup | não iniciada |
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
**Status:** parcial. O código está completo; faltam o CI e o aceite do usuário, com as fontes reais.
**Implementado:** cofre, registros em `dados/estado/`, termos, conectores de `bcb_sgs`, `bcb_focus`, `tesouro_direto` e `nefin_factors` (só captura), rotina com periodicidade por recurso, comandos `terms`, `fetch` e `update`, telas Fontes e termos e Saúde dos dados.
**Testado com dados sintéticos:** os dez testes obrigatórios da E1, com T3 (cofre), T6, T12 e T16, no Linux com Python 3.12.
**Testado com amostras escritas à mão:** respostas mínimas simuladas para as quatro fontes.
**Testado com amostras reais:** NÃO.
**Testado ao vivo:** NÃO. O ambiente de desenvolvimento não acessa as fontes, e o aceite dos termos cabe ao usuário. Há testes `live` em `tests/live/`.
**Testado no navegador (Chrome, Linux):** aceite, atualização com andamento, falha de uma fonte e download do bruto, com um servidor local de mentira.
**Testado no Windows:** NÃO.
**NÃO testado:** endereços, filtros e tamanhos das fontes reais; a consulta do Focus com `$orderby` de três campos; Windows.
**Decisões e dúvidas:** ver docs/DECISOES.md
**Pendências para o usuário:** ler e aceitar os termos, fazer a primeira captura e seguir o roteiro de aceite.
**Como retomar:** conferir a primeira captura real, corrigir o que ela mostrar, fazer o merge da E0 e depois o da E1.

## Pendências do usuário
Ver a seção 14 da especificação.
