# CLAUDE.md: projeto GII

Você implementa o GII. O usuário, Eduardo, fala **português do Brasil** e usa **Windows** (VS Code, PowerShell ou CMD).

## Antes de agir
1. Leia `PROGRESS.md`.
2. Leia, em `docs/00_especificacao_implementacao.md` (versão 1.4), as seções 0.2, 2, 4, 8, 9 e as indicadas para a etapa na tabela da seção 0.2.
3. Consulte `docs/01_base_conhecimento_V0.3.md` só para conceito. Onde divergir, **vale a especificação** (seção 16). As seções 18 e 19 da especificação valem sobre o resto dela.

## Como trabalhar
- **Uma etapa por vez**, na ordem, na branch `etapa/E<n>-<nome>`, com um PR. Nunca envie direto para a `main`.
- Comece com um plano de até 10 linhas e espere o "ok".
- **Copie o código de referência da especificação como está.** Ele resolve casos que já falharam em teste.
- Transforme **cada teste obrigatório** da etapa em teste automático, com o mesmo caso.
- Regra ambígua, errada ou impossível: **pare e pergunte**. Registre em `docs/DECISOES.md`.
- Não faça nada fora da etapa.

## Regras que não se negociam (seção 2)
- Leitura de dados para cálculo só por `data/asof.py`, com `available_at <= known_at`.
- `available_at` é sempre o instante da **captura**, mesmo que a leitura venha meses depois.
- Bruto nunca é sobrescrito. O banco `gii.duckdb` pode ser apagado e refeito.
- Só `data/db.py` abre o banco. Só `core/clock.py` lê o relógio.
- **Nunca registre aceite de termos, crie conta ou preencha chave pelo usuário.**
- Chave nunca aparece em log, metadado, estado, banco, boletim, dossiê ou tela.
- O programa não escreve em `configs/`, `docs/` nem `src/`.
- Nunca invente dado, nem apresente como real uma amostra escrita à mão.
- Amostra real só de fonte com `redistribuicao: livre`.
- Sem conector para fonte bloqueada ou fora do escopo (seção 6.3). O programa nunca acessa B3, Stooq ou Yahoo: só mostra links (seção 18).
- Preço consultado na hora ou lido de arquivo do usuário nunca é gravado (seção 18).

## Comandos
| Tarefa | Windows | Linux |
|---|---|---|
| Verificar tudo | `rodar_testes.bat` | `python -m ruff check . && python -m ruff format --check . && python -m pytest --cov` |
| Abrir o app | `iniciar_gii.bat` | `python -m streamlit run src/gii/ui/app.py` |
| Testar tudo, com dados reais | `testar_tudo.bat` | só no computador do usuário |
| Testes ao vivo | `.venv\Scripts\python -m pytest -m live -o addopts=""` | só no computador do usuário |

## Etapa pronta
CI verde no Linux e no Windows, testes obrigatórios presentes, erro provocado visível no log e na tela, `PROGRESS.md` atualizado dizendo o que **não** foi testado, e PR com o roteiro de "Aceite" para o usuário.
