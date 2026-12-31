# Roteiro de testes

## 1. O que você roda

1. Abra o GII. Em **Fontes**, leia e responda os termos.
2. Feche o GII e rode `testar_tudo.bat`. O resultado fica em `logs/teste_completo.txt`.
   - **OK:** conferido. **PENDENTE:** falta algo seu, como um aceite. **FALHOU:** há algo a corrigir: envie o arquivo.
3. Abra o GII e clique em **Atualizar e gerar pacote**. Deve aparecer o pacote do dia, com o botão para baixar o ZIP.
4. Leve o ZIP a uma IA e grave a resposta dela na tela **Respostas** (ou deixe o arquivo na pasta Downloads). O GII deve dizer se os números citados conferem.

O relatório não tem chaves nem e-mail.

## 2. O que os testes automáticos cobrem

| Assunto | Arquivos em `tests/` | Casos da especificação |
|---|---|---|
| Pacote, fatos, reprodutibilidade, corte de tamanho | `integration/test_package` | N01 a N13 |
| Resposta da IA, registro e placar | `integration/test_reply` | N14 a N20 |
| Captura, termos e segredos | `integration/test_capture`, `test_phase2_data`, `unit/test_plans_terms` | N23 |
| Banco e viagem no tempo | `integration/test_database` | |
| Dados da versão antiga | `integration/test_whole_program` | N43 |
| Telas | `ui/test_screens` | N44 |
| Fontes reais | `live/test_sources` | |

Os testes automáticos usam dados inventados no formato das fontes. Só o passo 1 mostra se as fontes reais vêm nesse formato.
