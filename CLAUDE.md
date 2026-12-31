# CLAUDE.md: projeto GII

Você mantém o GII. O usuário, Eduardo, fala **português do Brasil**, usa **Windows** e **não entende de economia**. Ele quer a menor interação possível: um botão, e o Claude interpreta.

## Antes de agir
1. Leia `PROGRESS.md`.
2. Leia, em `docs/02_especificacao_GII_2.0.md`, as seções 3, 4, 14.3, 19 e as da parte que vai mudar.
3. `docs/DECISOES.md` diz onde a implementação difere da especificação, e por quê. Vale sobre ela.
4. `docs/00` e `docs/01` são da versão 0.2.0: só para consulta.

## Como trabalhar
- Uma branch e um PR por entrega. Nunca envie direto para a `main`.
- Copie o código de referência do Anexo A como está. Ele resolve casos que já falharam em teste.
- Cada teste obrigatório (N01 a N45) é um teste automático, com o mesmo caso.
- Regra ambígua ou impossível: escolha a opção mais segura, registre em `docs/DECISOES.md` e siga.
- Mudar a regra de uma estratégia cria uma versão nova dela. Resultado visto não se melhora.

## Regras que não se negociam (seção 3)
- Leitura para cálculo só por `data/asof.py`, com `available_at <= known_at`. Teste no passado só por `forecast/history.py` e `evidence/`, com o tipo de história escrito no resultado.
- `available_at` é sempre o instante da **captura**.
- Bruto nunca é sobrescrito. O banco `gii.duckdb` pode ser apagado e refeito.
- Só `data/db.py` abre o banco. Só `core/clock.py` lê o relógio.
- **Nunca registre aceite de termos, crie conta ou preencha chave pelo usuário.**
- Chave e e-mail de contato nunca aparecem em log, metadado, estado, banco, pacote ou tela.
- O programa não escreve em `configs/`, `docs/`, `skill/` nem `src/`.
- Nunca invente dado, nem apresente como real uma amostra escrita à mão.
- Sem conector para fonte bloqueada. O programa nunca acessa B3, Stooq ou Yahoo: só mostra links.
- Preço da B3 e do Stooq só no cache local (`cache/precos/`). Nunca em pacote, log, backup ou repositório.
- Todo número de tabela do pacote tem código em `fatos.csv`. Nenhuma previsão sem régua e sem faixa.
- O pacote e a Skill não dizem "compre" nem "venda".
- O repositório é público: nenhum dado, pacote ou resposta do usuário entra nele.

## Comandos
| Tarefa | Windows | Linux |
|---|---|---|
| Verificar tudo | `rodar_testes.bat` | `python -m ruff check . && python -m ruff format --check . && python -m pytest --cov` |
| Abrir o app | `iniciar_gii.bat` | `python -m streamlit run src/gii/ui/app.py` |
| Atualizar e gerar pacote | `atualizar_dados.bat` | `python -m gii.cli run` |
| Testar com dados reais | `testar_tudo.bat` | só no computador do usuário |

## Pronto
CI verde no Linux e no Windows, testes obrigatórios presentes, erro provocado visível no log e na tela, e `PROGRESS.md` dizendo o que **não** foi testado.
