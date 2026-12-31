# Dicionário

O arquivo `dicionario.csv` de cada pacote traz nome, unidade, sentido e fonte de todos os indicadores. Aqui ficam só as regras dos códigos.

- `br_`: Brasil. `us_`: Estados Unidos. `gl_`: mundo. `pos_`: apostas de fundos em futuros. `fun_`: dinheiro entrando ou saindo de fundos. `at_`: ativos e índices de mercado.
- Final `_12m`: acumulado em 12 meses. Final `_r3m`: ritmo de 3 meses ao ano.
- `prev_`: previsão. O final é o mês previsto. `ev_`: evento com probabilidade.
- `cen_br_` e `cen_us_`: cenários que somam 100%.
- `m03_br`, `m22_us` e outros `m` com número: diagnósticos por regra. A coluna `leitura` diz o que o número quer dizer.
- `mk_`: regime, volatilidade, perda possível e quedas da bolsa. `td_at_`: tendência de cada classe.
- `tes_pre_` e `tes_ipca_`: títulos do Tesouro, com o ano do vencimento.
- `e01` a `e36`: estratégias. `a_petr4`: ação do Brasil. `f_`: fundo imobiliário. `us_aapl`: ação dos EUA. `set_`: setor.
- `fam_`: combinação de trajetórias. `ese_`: choque do "e se". `imp_`: retorno de uma classe em cada cenário. `ia_`: o mesmo com as suas probabilidades. `ana_`: o que veio depois de épocas parecidas.
- O código citável é linha + ponto + coluna: `br_ipca_12m.valor`, `prev_br_dolar_202712.p90`.

Palavras que o usuário leigo precisa que você explique na primeira vez: Selic, IPCA, prefixado, IPCA+, juro real, curva de juros, volatilidade, percentil, BDR, ETF, spread, inadimplência, primário, déficit, recessão, regime, prêmio de risco.
