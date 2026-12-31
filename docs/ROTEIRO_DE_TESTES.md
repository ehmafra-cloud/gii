# Roteiro de testes de todas as etapas

## 1. Preparar

1. Abra o GII e, em **Fontes e termos**, leia e responda as fontes novas: BLS, Federal Reserve Board, Fed da Filadélfia, CFTC e a lista da brapi. O BEA exige chave: pode deixar.
2. Em **Carteira**, aba **Arquivos de preço**, baixe os arquivos da B3 e do Stooq.
3. Em **Carteira**, aba **Editar ou enviar**, preencha a carteira.

## 2. Rodar

Feche o GII e rode `testar_tudo.bat`. Ele faz, em ordem: estilo, testes automáticos, atualização, teste das fontes reais e conferência dos seus dados. O resultado fica em `logs/teste_completo.txt`.

- **OK:** conferido. **PENDENTE:** falta algo seu, como um aceite. **FALHOU:** inconsistência a corrigir.
- O relatório não tem chaves nem valores da carteira.

## 3. Olhar as telas

| Etapa | O que fazer | O que deve acontecer |
|---|---|---|
| E0 | Trocar claro e escuro; Ajuda, **Gerar diagnóstico** | Tudo legível; arquivo em `logs/` |
| E1 | Saúde dos dados, **Atualizar agora**, duas vezes | Na segunda, nada é baixado de novo |
| E2 | **Fazer backup agora** | "Concluído", com arquivos na sua pasta |
| E3 | Explorador, meta Selic; mover a data para 2020 | Valor igual ao do Banco Central; depois, a tela explica que não capturava |
| E4 | Boletins | Primeiro boletim só a partir de 04/01/2027 |
| E6 | Carteira | Total igual ao da corretora, posição por posição |
| E7 | Boletins ou Carteira, **Gerar dossiê** | Texto sem preços de ações |
| E8 | Sinais | Nenhum número de retorno |
| E9 | Laboratório | Pede a regra antes de tudo |
| E10 | Juros do Brasil e Fundos | Taxas iguais às do site do Tesouro; percentual sem classificação baixo |
| E11 | Macro EUA e Posicionamento | Juro de 10 anos igual ao do site do Fed; duas datas no Posicionamento |
| E12 | O que mudou e Teses | Movimentos ou "nada fora do padrão"; tese gravada com versão |
| E13 | Laboratório | Só aparece depois de abrir o período reservado |

**Não abra o período reservado só para testar.** Ele abre uma vez por família e não volta.

## 4. O que os testes automáticos cobrem

| Etapa | Arquivos em `tests/` |
|---|---|
| E0 | `unit/test_config`, `test_logs`, `test_paths_clock`, `test_theme`, `test_architecture`, `ui/test_screens` |
| E1 | `unit/test_vault_state`, `test_plans_terms`, `test_health`, `integration/test_capture`, `ui/test_capture_screens` |
| E2 | `integration/test_backup`, `unit/test_cvm_alerts` |
| E3 | `integration/test_database`, `unit/test_parsers`, `ui/test_explorer` |
| E4 | `integration/test_bulletin`, `unit/test_weeks_text`, `ui/test_bulletin_screen` |
| E6 | `unit/test_portfolio`, `test_price_files`, `integration/test_valuation`, `ui/test_portfolio_screen` |
| E7 | `integration/test_whole_program` |
| E8, E9 e E13 | `unit/test_experiment`, `integration/test_laboratory`, `ui/test_phase2_screens` |
| E10 a E12 | `unit/test_phase2_parsers`, `test_detect_curve`, `integration/test_phase2_data`, `ui/test_phase2_screens` |
| Fontes reais | `live/test_sources` |

Os testes automáticos usam dados inventados no formato das fontes. Só os passos 2 e 3 mostram se as fontes reais vêm nesse formato.
