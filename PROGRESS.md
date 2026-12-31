# PROGRESS

Andamento do GII 2.0. O da versão 0.2.0 está em `docs/PROGRESS_0.2.0.md`.

| Entrega | Etapas | Estado |
|---|---|---|
| A | G0 a G2: base limpa, pacote, Skill, conferência da resposta | concluída |
| B | G3 a G6: Brasil, EUA e mundo, previsões, cenários | concluída |
| C | G7 a G9: mercado inteiro, balanços, estratégias e evidência | concluída |
| D | G10 a G12: ações dos EUA, servidor local, fechamento, versão 2.0.0 | código pronto; falta a tag `v2.0.0`, criada pelo usuário |

## Entrega A (31/12/2026)

**Implementado:** catálogo de fontes, indicadores, alvos e cenários em `configs/`; 30 conectores; previsão com três réguas, combinação e faixa conferida; livro de previsões encadeado; pacote com fatos citáveis; Skill `gii-analista`; conferência da resposta e placar; quatro telas; um aceite para o grupo de fontes abertas. Saíram carteira, boletim, dossiê, laboratório antigo e detecção.
**Testado com dados sintéticos:** N01 a N20, N23, N43 e N44, no Linux com Python 3.12.
**Testado com dados reais:** a cópia dos arquivos já capturados pelo usuário (SGS, Focus, Tesouro, CVM, H.15, BLS, CFTC, Filadélfia): 47 capturas, 3,3 milhões de linhas, nenhum erro, pacote em 8,5 s. DFP, ITR e a planilha do GPR também foram lidos de arquivo real.
**NÃO testado com arquivo real:** FCA, IPE, VLMO, FII e CAD da CVM; OCDE, BIS, Banco Mundial, EIA, ONS, BEA, NY Fed e SEC. Os endereços foram conferidos, os formatos vieram da documentação.

## Entrega B (31/12/2026)

**Implementado:** PIB em tempo real com a contribuição de cada dado novo; modelo conjunto de 11 variáveis; regressão direta; crescimento e inflação em risco; 20 diagnósticos da economia; cenários que somam 100% no Brasil e nos EUA; famílias de trajetórias; oito choques; épocas parecidas; efeito dos cenários nas classes de ativo, também com as probabilidades da IA; 26 regras de contradição; comunicados do Copom e do Fed comparados frase a frase; segunda fonte para conferir IPCA, desemprego dos EUA e petróleo.
**Testado com dados sintéticos:** N21 a N31, mais o formato de cada fonte nova. 312 testes no Linux.
**Testado com dados reais:** o modelo conjunto com 6 das 11 variáveis (as que o usuário já tinha capturado), de 2000 a 2026. As outras dependem da primeira atualização dele.
**NÃO testado com dados reais:** PIB em tempo real, diagnósticos de crédito, contas públicas, setor externo e mundo; comunicados dos bancos centrais.
**Tempo:** pacote completo em 22 s na máquina de teste, cerca de 2 minutos no computador do usuário.

## Entregas C e D (31/12/2026)

As duas saíram no mesmo PR: a D usa quase todo o código da C.

**Implementado (C):** leitura do arquivo anual da B3, com cache em `cache/precos/`; desdobramentos, bonificações e proventos; mapa de 34 classes de ativo; regime, volatilidade, perda possível, quedas, opções, dependência e tendência; títulos do Tesouro com folga e cenários; balanços de 12 meses; características de ações e fundos imobiliários; 36 estratégias com nota, teste depois de custos, candidatos e livro de acompanhamento ao vivo.
**Implementado (D):** ações dos EUA com Stooq, BDR e SEC; servidor local com 11 ferramentas e extensão de um clique; comandos `gii prices` e `gii extension`; `atualizar_programa.bat`; limites de tempo.
**Testado com dados sintéticos:** N32 a N42 e N45.
**Testado com dados reais (arquivos do usuário):**
- B3 de 2022 a 2026, 1,6 milhão de linhas: 20 s para ler, 8 s para montar. O arquivo de 2026 tem um nome gravado em UTF-8 que desalinhava as linhas seguintes: corrigido.
- Desdobramentos e grupamentos conhecidos achados com o tamanho certo: Banco do Brasil (2 por 1, 2024), Magazine Luiza (1 por 10, 2024), Kepler Weber (2023), SLC (2023 e 12,5% em 2026), Sabesp (2026), Engie, Cyrela, Itaú, Marisa, Casas Bahia, Hapvida, IRB e Oi.
- Opções: volatilidade embutida de seis papéis, entre 18% e 36% ao ano, perto da observada.
- Balanços de 26 empresas em 2025 e 2026: 12 meses, preço sobre lucro e sobre patrimônio plausíveis. Vale e Ambev informam as ações em milhares, e as outras em unidades: o programa descobre a escala.
- Pacote completo com esses arquivos: 34 s.
**NÃO testado com arquivo real:** a ligação entre empresa e papel (FCA), setores, fatos relevantes, administradores e fundos imobiliários da CVM; Stooq (o arquivo é grande demais para ser trazido) e SEC; a extensão dentro do aplicativo do Claude (o servidor foi testado por outro processo, com o protocolo real).
**Critérios:** S1 a S6 da especificação dependem do primeiro uso do usuário.
**Como retomar:** ler `logs/teste_completo.txt` do usuário e corrigir o que as fontes novas mostrarem.

## Versão 2.0.1: primeira atualização no computador do usuário (31/12/2026)

**Testado com dados reais:** 424 capturas em 11 minutos, sem falha de rede, das fontes novas todas (IBGE, CVM, EIA, ONS, BEA, NY Fed, OCDE, BIS, Banco Mundial, Copom, FOMC); B3 de 2008 a 2026; Stooq de 640 MB; banco de 12 milhões de valores. O cálculo foi repetido com esse banco na máquina de teste: pacote completo, 6.500 números.
**Corrigido:** empresa sem setor derrubava ações e mercados; gargalos do NY Fed com data em texto; ações em recuperação fora da história; ETFs sem quatro meses de 2019, o que parava o modelo conjunto; fundos imobiliários com ISIN emprestado; só 40 BDRs ligados (agora 100); captação de fundos em feriado; tela sem andamento ao voltar.
**NÃO testado com dados reais:** SEC (desligada, exige e-mail de contato); extensão dentro do aplicativo do Claude.
