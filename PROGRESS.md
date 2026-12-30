# PROGRESS

Atualize ao fim de cada etapa, com o modelo da seção 12 da especificação.

## Resumo

| Fase | Etapa | Nome | Estado |
|---|---|---|---|
| 1 | E0 | Fundação | parcial: verde no Windows; faltam o CI e o fim do aceite |
| 1 | E1 | Cofre, termos e primeiras capturas | não iniciada |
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

## Pendências do usuário
Ver a seção 14 da especificação.
