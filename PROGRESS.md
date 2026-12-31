# PROGRESS

Andamento do GII 2.0. O da versão 0.2.0 está em `docs/PROGRESS_0.2.0.md`.

| Entrega | Etapas | Estado |
|---|---|---|
| A | G0 a G2: base limpa, pacote, Skill, conferência da resposta | concluída |
| B | G3 a G6: Brasil, EUA e mundo, previsões, cenários | por fazer |
| C | G7 a G9: mercado inteiro, balanços, estratégias e evidência | por fazer |
| D | G10 a G12: ações dos EUA, servidor local, fechamento, versão 2.0.0 | por fazer |

## Entrega A (31/12/2026)

**Implementado:** catálogo de fontes, indicadores, alvos e cenários em `configs/`; 30 conectores; previsão com três réguas, combinação e faixa conferida; livro de previsões encadeado; pacote com fatos citáveis; Skill `gii-analista`; conferência da resposta e placar; quatro telas; um aceite para o grupo de fontes abertas. Saíram carteira, boletim, dossiê, laboratório antigo e detecção.
**Testado com dados sintéticos:** N01 a N20, N23, N43 e N44, no Linux com Python 3.12.
**Testado com dados reais:** a cópia dos arquivos já capturados pelo usuário (SGS, Focus, Tesouro, CVM, H.15, BLS, CFTC, Filadélfia): 47 capturas, 3,3 milhões de linhas, nenhum erro, pacote em 8,5 s. DFP, ITR e a planilha do GPR também foram lidos de arquivo real.
**NÃO testado com arquivo real:** FCA, IPE, VLMO, FII e CAD da CVM; OCDE, BIS, Banco Mundial, EIA, ONS, BEA, NY Fed e SEC. Os endereços foram conferidos, os formatos vieram da documentação.
**Como retomar:** Entrega B.
