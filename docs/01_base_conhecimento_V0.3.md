# Global Investment Intelligence (GII)

## Documento-base reorganizado: visão, arquitetura em camadas, protocolos e roteiro único

| Campo | Valor |
|---|---|
| **Versão** | V0.3 (V0.2 + mosaico de fontes gratuitas pesquisado em 30/12/2026) |
| **Data** | 30/12/2026 |
| **Proponente** | Eduardo Henrique Mafra |
| **Estado** | Conceito e arquitetura preliminar. **Nada foi implementado, testado em dados reais ou validado em backtest.** |
| **Origem** | `Global_Investment_Intelligence_Memoria_Completa_v3.md` (seções 1 a 42) |
| **Finalidade** | Base única e coerente para retomar o projeto e alimentar a especificação de implementação (`00_especificacao_implementacao.md`) |

> **Aviso de natureza.** Este arquivo reorganiza e refina conteúdo já discutido. As propostas (nome, módulos, stack, fornecedores) **não foram formalmente aprovadas**. Números de fontes externas descrevem a fonte, não o desempenho esperado do GII. O GII não garante rentabilidade e não substitui a decisão e a responsabilidade do investidor.

---

## Índice

- [Como ler este documento](#como-ler-este-documento)
- [Parte I. Visão](#parte-i-visão)
- [Parte II. Arquitetura em camadas](#parte-ii-arquitetura-em-camadas)
  - [Camada 0. Governança](#camada-0-governança)
  - [Camada 1. Dados](#camada-1-dados)
  - [Camada 2. Cálculo determinístico](#camada-2-cálculo-determinístico)
  - [Camada 3. Detecção](#camada-3-detecção)
  - [Camada 4. Investigação por IA](#camada-4-investigação-por-ia)
  - [Camada 5. Validação (portão)](#camada-5-validação-portão)
  - [Camada 6. Decisão e carteira](#camada-6-decisão-e-carteira)
  - [Camada 7. Interface e rotina operacional](#camada-7-interface-e-rotina-operacional)
  - [Camada 8. Memória e aprendizado](#camada-8-memória-e-aprendizado)
- [Parte III. Execução](#parte-iii-execução)
- [Parte IV. Apêndices](#parte-iv-apêndices)

---

## Como ler este documento

- **Parte I** explica *o que* se quer construir e *por quê*.
- **Parte II** descreve o sistema em nove camadas encadeadas. Cada camada só consome o que a anterior entrega. O que falha na validação (Camada 5) não chega à decisão (Camada 6).
- **Parte III** diz *em que ordem* fazer, *o que precisa ser decidido antes* e *onde guardar* cada coisa.
- **Parte IV** reúne referências, o registro das inconsistências corrigidas e o mapa das seções antigas.

**Convenções de status usadas no texto**

| Marca | Significado |
|---|---|
| **Diretriz** | Foi expressa explicitamente pelo proponente |
| **Proposta** | Sugerida pelo assistente, ainda não aprovada |
| **Resolução desta reorganização** | Ajuste feito para eliminar contradição ou lacuna da v3; precisa de confirmação |

---

# Parte I. Visão

## 1. Propósito

Criar um **ecossistema pessoal de inteligência econômica, financeira e patrimonial**, apoiado por uma IA contratada e por dados preferencialmente gratuitos ou muito baratos.

**Sentido central:** o GII trata investimento como **hipótese testável**, não como previsão de preços nem como recomendação opaca. Ele deve responder a quatro perguntas:

1. **O que mudou?**
2. **O que já estava precificado?**
3. **Quais explicações competem entre si?**
4. **Que decisão mudaria se a tese estivesse correta?**

A primeira entrega útil não precisa recomendar ativos. Pode mostrar que uma hipótese perdeu sustentação, que uma rotação se concentra em poucos instrumentos ou que a carteira já carrega a exposição em questão.

### 1.1 O que o sistema deve fazer (Diretriz)

- Entender para onde caminham a economia mundial e as economias de **EUA e Brasil** (prioritárias), com China, Europa, Japão e Índia como influências relevantes.
- Observar o que ocorre **efetivamente** nos mercados, e não apenas notícias, opiniões ou projeções.
- Investigar indiretamente para onde os **grandes capitais** estão migrando, sem confundir sinal com certeza sobre identidade ou intenção dos operadores.
- Identificar tendências estruturais, mudanças de regime, rotações setoriais, divergências e oportunidades ainda não plenamente precificadas.
- Apresentar **opções para estratégias diferentes**, cada uma com horizonte, risco, liquidez, fundamentos, cenário, custos e impacto na carteira.
- Ser sistemático, quantitativo, explicável, auditável, atualizável e economicamente viável.
- Manter a **decisão final sob controle humano**. A primeira versão não executa ordens.

### 1.2 Como o produto e o laboratório se relacionam (Proposta)

A v3 carrega duas ambições:

| Ambição | Conteúdo | Origem na v3 |
|---|---|---|
| **Produto** | Painéis, estratégias por horizonte, carteira, centro de decisão | Seções 1 a 24 |
| **Laboratório** | Dados com data de disponibilidade, validação rigorosa, baselines, portões de aprovação | Seções 25 a 42 |

**Regra de ligação:** *o laboratório decide o que tem o direito de aparecer no produto.* Sem o laboratório, o produto vira narrativa convincente sem prova. Sem o produto, o laboratório vira exercício acadêmico.

## 2. Origem e evolução da ideia

A conversa partiu de "como a IA pode ajudar de forma eficiente nos investimentos" e evoluiu por estas perguntas, nesta ordem:

1. Quais aplicações de IA geram mais valor (análise de ações, seleção, carteira, monitoramento, macro, previsão, trading, planejamento patrimonial)?
2. Qual seria a melhor fonte de dados para um ecossistema com IA contratada, incluindo Brasil/B3 e EUA/NYSE/Nasdaq?
3. Quais fontes são mais amplas, completas e atualizadas, gratuitas ou muito baratas, e quais bases gratuitas fornecem macro mundial?
4. Como articular macro, micro, documentos e mercados para detectar tendências globais e oportunidades por bolsa, especialmente nos EUA?
5. É possível inferir indiretamente o que os grandes capitais fazem a partir de preços, volumes, derivativos, fundos e movimentos entre classes de ativos?
6. Já existem produtos comerciais ou sistemas internos de gestoras com capacidades semelhantes?
7. Como integrar tudo numa plataforma pessoal com clareza sobre movimentos grandes e pequenos?
8. Guardar **completamente** as ideias em Markdown para retomada futura.
9. (30/12/2026) Quais fontes gratuitas (Yahoo, Google etc.) servem, aceitando fontes distintas que atendam ao máximo possível?
10. (30/12/2026) Especificar a implementação em etapas testáveis, com interface bonita, amigável e interativa.

## 3. Escopo

### 3.1 Geografias (Diretriz)

| Prioridade | Economias |
|---|---|
| 1 | EUA e Brasil |
| 2 | China e União Europeia |
| 3 | Japão e Índia |
| Demais | Entram por relevância em comércio, commodities, câmbio ou risco global |

### 3.2 Estratégias e horizontes (Diretriz)

O sistema trata várias estratégias **sem nota universal**. Cada uma tem critérios, horizonte, benchmark e orçamento de risco próprios.

| Estratégia | Horizonte ilustrativo | Critérios específicos |
|---|---|---|
| Preservação/segurança | Conforme a necessidade | Crédito, liquidez, inflação, duration, garantias, custos, impostos, moeda |
| Renda recorrente | Longo | Dividendos, geração de caixa, sustentabilidade, concentração |
| Qualidade e crescimento | 3–10 anos | ROIC, margens, vantagens competitivas, crescimento, preço |
| Value | 1–5 anos | Valor intrínseco, margem de segurança, catalisadores, riscos |
| Small caps emergentes | 2–7 anos | Mercado endereçável, receita, margens, caixa, dívida, liquidez, diluição |
| Momentum | Semanas–meses | Força relativa, persistência, volatilidade, liquidez |
| Swing trading | Dias–semanas | Tendência, catalisadores, execução, stop/risco, custos, slippage |
| Macro | Meses–anos | Regimes, taxas, moedas, commodities, relações cross-asset |
| Defensiva/proteção | Depende do cenário | Exposição a fatores, hedges, custos, cenários adversos |
| Eventos especiais | Variável | Resultados, fusões, cisões, mudanças regulatórias, distorções |

### 3.3 Horizontes de análise simultâneos

| Horizonte | Foco |
|---|---|
| Intradiário | Liquidez, volatilidade, negócios relevantes (só se houver dados adequados) |
| Semanal | Momentum, rotação, posicionamento |
| Mensal | Macro, fluxos, expectativas |
| Trimestral | Resultados, revisões, regimes |
| Anual | Crescimento, valuation, ciclos |
| Plurianual | Transformações tecnológicas, econômicas e demográficas |

### 3.4 Fora do escopo da primeira versão

- Execução automática de ordens.
- Previsão direta de preços como objetivo principal (risco elevado de sobreajuste e instabilidade).
- Dados tick-by-tick pagos, opções e notícias em grande volume, antes que exista uma hipótese que dependa deles.
- Trading automatizado, só após validação rigorosa e controle de execução.

## 4. Valor esperado por aplicação de IA

| Aplicação | Valor esperado | Observação |
|---|---|---|
| Análise fundamentalista | Muito alto | Receita, lucro, margem, dívida, ROIC, fluxo de caixa, múltiplos, valuation, dividendos, balanços, transcrições |
| Seleção/screening | Muito alto | Filtrar ações, FIIs, ETFs e renda fixa por critérios objetivos e depois investigar |
| Gestão de carteira | Muito alto | Concentração, correlação, diversificação, câmbio, risco, rebalanceamento, aportes |
| Monitoramento de notícias, resultados e eventos | Muito alto | Resumos rastreáveis e mudanças relevantes |
| Macroeconomia global | Alto | Juros, inflação, atividade, crédito, liquidez, câmbio, cenários |
| Identificação de oportunidades | Alto | Divergências e empresas potencialmente favorecidas |
| Planejamento patrimonial | Alto | Aportes, saques, metas, risco de perda, preservação real |
| Previsão direta de preços | Incerto | Não é prioridade inicial |
| Trading automatizado | Potencial alto, risco alto | Só após validação rigorosa |

---

# Parte II. Arquitetura em camadas

## Visão geral

| # | Camada | Função | Entregável principal |
|---|---|---|---|
| 0 | **Governança** | Regras válidas para tudo | Políticas e registro de fontes |
| 1 | **Dados** | Catálogo de fontes, contrato bitemporal, snapshots | Base rastreável por `available_at` |
| 2 | **Cálculo determinístico** | Indicadores, fatores, nowcast, curvas, fluxo e posicionamento | Séries e métricas versionadas |
| 3 | **Detecção** | Regimes, rotações, divergências, anomalias | Lista do que mudou |
| 4 | **Investigação por IA** | Hipótese principal e concorrente, evidência contrária | Ficha de tese com fonte e trecho |
| 5 | **Validação (portão)** | CPCV, DSR, custos, modo sombra | Promover, manter como contexto ou descartar |
| 6 | **Decisão e carteira** | Alternativas por estratégia, risco, impacto de aportes | Opções por objetivo, sem nota única |
| 7 | **Interface e rotina** | Boletim, painéis, alertas | Relatório reabrível |
| 8 | **Memória e aprendizado** | Registro somente-acréscimo de teses e resultados | Histórico de acerto e erro |

**Auditoria** (logs, `run_id`, versão de código, modelo e dados, custo por fonte) atravessa todas as camadas.

### Fluxo de uma tese

```
dado novo (1) → métrica (2) → mudança/divergência (3) → hipótese + contraditório (4)
   → passa no portão? (5) → decisão e carteira (6) → boletim (7) → avaliação no vencimento (8)
```

**Papéis**

| Quem | Faz | Não faz |
|---|---|---|
| Fontes e APIs | Entregam os dados | |
| Python e código determinístico | Calculam indicadores e modelos | |
| IA contratada | Formula, investiga, extrai fatos com trecho de origem, critica, sintetiza | Não é fonte de números; não gera sinal validado em histórico anterior ao seu corte |
| Investidor | Decide | |

---

## Camada 0. Governança

### 0.1 Princípios fundamentais (Diretriz)

1. **A IA não é a fonte dos números.** Fontes entregam dados, Python calcula, a IA investiga e explica.
2. **Fato, inferência e hipótese são categorias distintas.** Toda conclusão mostra categoria, evidências, fontes, data, limitações e confiança calibrada.
3. **Preços não revelam intenções diretamente.** Toda negociação tem comprador e vendedor; volume alto não prova compra institucional; opções podem ser hedge; o 13F é parcial e atrasado.
4. **Tendência favorável não significa ação barata.** Considerar o que já está no preço.
5. **Estratégias diferentes exigem critérios diferentes.** Sem nota única.
6. **Buscar evidências contrárias.** Testar explicações alternativas e definir critérios de invalidação.
7. **Nada de dados do futuro em backtest.** Registrar data de referência, divulgação, revisão e vintage; considerar sobrevivência, eventos societários, custos, spreads, slippage, impostos e liquidez.
8. **Complexidade só se justifica se agregar valor.** Comparar com S&P 500, Nasdaq-100, Ibovespa, CDI, ETFs setoriais e estratégias simples de fatores.
9. **Independência do fornecedor de IA.** Base, modelos, cálculos, logs e histórico são próprios; o modelo de IA é substituível.
10. **Baixo custo primeiro.** Provar o conceito com fontes gratuitas antes de comprar intradiário ou licenças comerciais.
11. **Resultado honesto é válido.** "Movimento detectado, causa indeterminada" é uma saída legítima quando nada discrimina as hipóteses.

### 0.2 Regra de look-ahead para LLM

Um modelo de linguagem treinado até uma data já "conhece" parte do que aconteceu antes dela. Evidências levantadas:

- Em um estudo com o GPT-4, os erros absolutos de previsão foram cerca de 18% menores para índices diários, 16% menores para preços mensais de ações e 11% menores para lucros trimestrais quando o alvo era anterior ao corte de treinamento (30/09/2021) do que quando era posterior ([Liang, SSRN](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=6772819)).
- O [Look-Ahead-Bench](https://arxiv.org/abs/2601.13770) mede o viés pelo decaimento de desempenho entre regimes de mercado e compara LLMs comuns com modelos *point-in-time*.
- Há mitigações em tempo de inferência, ainda de pesquisa: [ajuste de logits com modelos auxiliares](https://arxiv.org/abs/2512.06607) e [FinCAD](https://aclanthology.org/2026.emnlp-main.510/).

**Regra proposta:**

- O LLM entra como **extrator de fatos com trecho de origem** e assistente de leitura.
- Qualquer avaliação de sinal que dependa de LLM é **prospectiva** (modo sombra, com data e versão do modelo registradas) ou usa modelo *point-in-time* com corte anterior ao período testado.
- Índices que usam LLM na construção (por exemplo, o AI-GPR) recebem o mesmo tratamento.
- Cada execução registra modelo, versão, data de corte conhecida e prompt. Uma pergunta com datas passadas é uma consulta potencialmente contaminada.

### 0.3 Termos de uso antes da automação

| Fonte | Restrição |
|---|---|
| **B3** | A página de cotações históricas informa que os dados são de propriedade da B3, **veda coleta automatizada, inclusive por ferramentas de IA**, e que as cotações vêm sem ajuste de proventos. **Não automatizar sem autorização ou licença.** |
| **SEC EDGAR** | Sem chave de API; limite atual de 10 requisições por segundo; user-agent declarado; proibição de rastreadores fora da política |
| **NEFIN** | Citar o conjunto de dados e declarar a versão dos fatores (valor-ponderado ou igual-ponderado) |
| **Yahoo Finance (yfinance)** | A biblioteca declara a API do Yahoo como de uso pessoal e os termos do Yahoo proíbem coleta automatizada sem permissão. Sem SLA. **Somente exploração manual, fora de rotinas** |
| **Tiingo (gratuito)** | Termos atualizados em 05/11/2026 proíbem armazenamento persistente de dados e derivados |

**Regra do projeto:** cada fonte registra `license_class`, `terms_url`, `terms_status` e `terms_checked_at`. **Fonte sem termos verificados não entra em rotina automática.** A verificação é um ato do usuário, registrado no sistema.

### 0.4 Rigor estatístico

- Com microcaps mitigadas por pontos de corte da NYSE e retornos valor-ponderados, 65% das 452 anomalias replicadas por Hou, Xue e Zhang não passam de |t| = 1,96, e 82% falham no limiar de 2,78 ([JSTOR](https://www.jstor.org/stable/pdf/48574457.pdf)).
- Harvey, Liu e Zhu sugerem **t > 3,0** para novos fatores ([NBER](https://www.nber.org/papers/w20592)).
- Custos reduzem lucratividade e significância. Novy-Marx e Velikov encontram que estratégias com giro unilateral mensal abaixo de 50% tendem a manter spreads líquidos significativos, e poucas com giro maior sobrevivem ([NBER](https://www.nber.org/papers/w20721)).

**Consequência:** o radar de small caps e qualquer sinal de anomalia só são promovidos com limiar ajustado ao número de testes e com custos incluídos (Camada 5).

### 0.5 Riscos, limitações e salvaguardas

- Não inferir intenção de investidores a partir de volume, opções ou fluxos isolados.
- 13F é fotografia parcial e defasada; COT é agregado e não identifica motivos; *short interest* difere de *short-sale volume*.
- Fontes gratuitas podem falhar, atrasar ou proibir usos automatizados ou comerciais.
- Modelos sofrem com overfitting, mudança de regime, correlação espúria e *data leakage*.
- Probabilidades e retornos devem ser calibrados e nunca apresentados como certeza.
- Valuation e oportunidade dependem de preço, risco e cenário, não só de crescimento.
- Small caps exigem cautela com liquidez, spreads, diluição, governança e qualidade dos dados.
- Operações de curto prazo são muito sensíveis a custos, execução e latência.
- Proteção patrimonial exige considerar moeda, inflação, crédito, duration, liquidez e tributação. **Não existe investimento seguro em todos os aspectos.**
- A IA registra evidências contraditórias e declara quando a informação é insuficiente.
- O sistema não garante rentabilidade.

---

## Camada 1. Dados

### 1.1 Fontes de mercado (preços, fundamentos)

| Fonte | Perfil | Vantagem | Cautela |
|---|---|---|---|
| **Yahoo Finance (yfinance)** | Gratuito, não oficial | Ações B3 e EUA, ETFs, índices, preços, dividendos, splits, parte dos fundamentos | Sem SLA, cobertura irregular, quebras; uso pessoal; **fora de rotinas automáticas** |
| **brapi.dev** | API para o Brasil, gratuita com limites | Complemento para B3 | Verificar plano, limites e licença vigentes |
| **EODHD** | API internacional de baixo custo | Preços, fundamentos, ETFs, índices, câmbio, notícias, opções em alguns mercados; REST/SDK/MCP | Cobertura varia por endpoint, bolsa e plano; conferir B3 |
| **Financial Modeling Prep (FMP)** | Fundamentos e mercados | Balanços, fluxo de caixa, indicadores, estimativas, transcrições, screening, download em massa | Cobertura global só no plano Ultimate; testar B3 |
| **Alpha Vantage** | API gratuita limitada | Séries, fundamentos, técnicos, macro | 25 requisições por dia e 100 pregões no plano gratuito |
| **Massive (antiga Polygon.io)** | Especialista no mercado americano | Trades, quotes, opções, intradiário, WebSockets | Não substitui cobertura B3/global; custos por categoria |
| **Bloomberg, FactSet, LSEG** | Institucional | Dados globais, normalização, estimativas, analytics | Custo e licenciamento elevados |

**Símbolos de teste:** PETR4.SA, VALE3.SA, ITUB4.SA, WEGE3.SA, IVVB11.SA, BOVA11.SA; AAPL, MSFT, NVDA, GOOGL, AMZN, JPM, SPY, QQQ.

**Preferência provisória (Proposta, atualizada em V0.3):**

| Cenário | Escolha |
|---|---|
| Custo zero | Fontes oficiais brasileiras e americanas + mosaico da seção 1.1.1 |
| Primeira API paga a testar | EODHD (cerca de US$ 19,99/mês, plano EOD All World), após teste gratuito de cobertura da B3 |
| Trading americano mais profundo | Avaliar Massive e dados específicos de opções/ordens |
| Orçamento institucional | FactSet, Bloomberg ou LSEG, com justificativa econômica |

**Teste comparativo obrigatório (Brasil e EUA):** cobertura de tickers, histórico de preços, demonstrações históricas, atualização de fundamentos, dividendos e ajustes, FIIs/ETFs, estimativas, deslistadas, limite de API, download em massa, armazenamento local, uso por IA e termos comerciais. A amostra de teste deve conter ativos deslistados, mudanças de ticker, splits, dividendos e balanços reapresentados. Diferenciar **amplitude nominal** de **riqueza real e consistência por mercado**.

### 1.1.1 Mosaico de fontes gratuitas (pesquisa de 30/12/2026)

Nenhuma fonte gratuita atende, ao mesmo tempo, histórico de ações da B3, ajuste por proventos, coleta automatizável e permissão de guardar os dados. A estratégia é **combinar fontes distintas** e aceitar lacunas explícitas. Limites e preços abaixo vêm das páginas dos fornecedores e de comparativos consultados nessa data; **confirmar antes de depender deles**.

**Alertas de calendário**

- **Stooq:** avisa que, a partir de 01/01/2027, os dados deixam de ser disponibilizados; além disso, a lista de ações não traz o Brasil.
- **BCB SGS:** a interface SOAP (WSDL) será desativada a partir de 15/01/2027. Usar API JSON/OData.

**Mosaico adotado**

| Necessidade | Fonte principal (gratuita) | Cobre? | Lacuna ou cuidado |
|---|---|---|---|
| Fundamentos, fundos, juros e expectativas do Brasil | CVM (DFP, ITR, Informe Diário, CDA), ANBIMA ETTJ, BCB (SGS e Focus), NEFIN | Sim | Vintages só existem se os snapshots forem capturados (1.4) |
| Títulos públicos (taxas e preços) | [Tesouro Transparente](https://www.tesourotransparente.gov.br/ckan/dataset/taxas-dos-titulos-ofertados-pelo-tesouro-direto) (CSV diário desde 01/2002) | Sim | Um espelho indica licença ODbL; confirmar na fonte oficial |
| Macro dos EUA com vintages | FRED/ALFRED | Sim | Chave gratuita |
| Documentos e fundamentos dos EUA | SEC EDGAR | Sim | 10 req/s, User-Agent declarado |
| Posicionamento | CFTC (COT), SEC 13F | Sim | Defasagem; ver Camada 2.4 |
| Fluxo agregado de ETFs dos EUA | ICI | Parcial | Agregado e revisável; não é por ETF |
| Preços dos EUA (histórico curto) | Massive (ex-Polygon), plano gratuito: 2 anos de histórico, 5 req/min; o resumo diário do mercado traz todas as ações dos EUA numa requisição | Parcial | Só 2 anos |
| Preços dos EUA (alternativa) | Alpaca: 200 req/min no plano gratuito | Parcial | Profundidade de histórico e termos **não verificados** |
| Preços da B3, histórico sem ajuste | Repositório comunitário que republica a B3 (b3-api-dados-historicos) | Parcial | A B3 veda coleta automatizada dos seus dados; **não verificado se a veda alcança o repositório. Bloqueado até revisão** |
| Preços da B3, ajustados e diários | brapi.dev gratuito: 15.000 req/mês, 1 ativo por requisição, 3 meses de histórico | Parcial | Termos de armazenamento a verificar; **confirmar por teste** que o preço vem ajustado |
| Preços da B3, teste e eventual compra | EODHD: gratuito com 20 chamadas/dia e 1 ano de histórico, uso pessoal; pago EOD All World a cerca de US$ 19,99/mês (30+ anos, deslistadas, download em massa) | Teste | As fontes divergem sobre a cobertura gratuita (só EUA ou mundial): **testar PETR4.SA e VALE3.SA** |
| Consenso macro dos EUA | Nenhuma fonte gratuita com API | **Não** | Investing.com não tem API oficial; Trading Economics é pago. Usar a "expectativa anterior do modelo" (declarada) ou capturar consenso prospectivamente após verificar termos |
| Fluxo por ETF setorial | Nenhuma série gratuita confirmada | **Não** | Emissores publicam carteiras diárias, mas carteira não é fluxo. Usar ICI agregado e Informe Diário (Brasil) |

**Descartadas ou restritas**

| Fonte | Motivo |
|---|---|
| Stooq | Encerra em 01/01/2027; sem ações do Brasil |
| Tiingo gratuito | Termos de 05/11/2026 proíbem armazenamento persistente de dados e derivados |
| Alpha Vantage gratuito | 25 req/dia e só os últimos 100 pregões de preços diários |
| Finnhub gratuito | Sem histórico de preços; bolsas internacionais pagas não incluem a B3 |
| FMP gratuito | 250 chamadas/dia e 5 anos; cobertura global só no plano Ultimate |
| Google Finance | Sem API; `GOOGLEFINANCE` do Sheets tem atraso, falha em histórico e em FIIs |
| Yahoo Finance (yfinance) | Uso pessoal; termos proíbem coleta automatizada sem permissão. **Somente exploração manual, fora de qualquer rotina** |

### 1.2 Fontes macroeconômicas

| Fonte | Foco | Uso |
|---|---|---|
| **FRED / ALFRED** | EUA e séries internacionais | Juros, inflação, atividade, emprego, crédito, spreads, curvas; ALFRED para vintages históricas |
| **FMI (IMF Data)** | Global | PIB, inflação, dívida, reservas, balanço de pagamentos, projeções WEO |
| **Banco Mundial** | Global, histórico longo | Indicadores estruturais, comércio, investimento, dívida |
| **BIS** | Sistema financeiro global | Crédito, liquidez, bancos, juros, câmbio efetivo, derivativos |
| **OCDE** | Países membros e parceiros | Indicadores antecedentes, atividade, produtividade, emprego, preços |
| **Eurostat** | Europa | PIB, inflação, indústria, comércio, emprego |
| **Banco Central do Brasil (SGS, Focus)** | Brasil | Selic, câmbio, crédito, expectativas, séries monetárias |
| **IBGE** | Brasil | IPCA, produção, emprego, contas nacionais |
| **SEC EDGAR** | EUA | Demonstrações e documentos empresariais oficiais |
| **CVM** | Brasil | Demonstrações, formulários, comunicados, fundos |
| **B3** | Brasil | Referência de instrumentos (ver restrição de coleta na Camada 0) |

**Notas técnicas:** FRED exige chave gratuita; World Bank Indicators API não exige chave; FMI usa APIs SDMX 2.1/3.0; BIS e OCDE também têm APIs SDMX. Muitos indicadores são mensais, trimestrais ou anuais e sofrem revisão. **Atualização da API não é a frequência econômica do indicador.**

### 1.3 Fontes de capital, fluxo e posicionamento

| Fonte | Sinal | Limitação |
|---|---|---|
| **CFTC COT** | Comprados/vendidos por categoria em futuros | Semanal e atrasado; categorias não revelam motivação; hedge vs especulação |
| **SEC Form 13F** | Participações de gestores institucionais americanos | Trimestral, até 45 dias de atraso, cobertura parcial; limiar de US$ 100 milhões em ativos 13(f); não mostra posições vendidas |
| **ICI** | Fluxos estimados de fundos e emissão líquida de ETFs | Agregado, estimado, revisável; não equivale a retorno do preço |
| **FINRA** | Short interest e short-sale volume | Posição vendida ≠ volume diário de venda a descoberto; cobertura de volume parcial |
| **Cboe** | Put/call, volume e open interest de opções | Opções também são hedge, spreads e market making |
| **Federal Reserve Z.1** | Contas financeiras e fluxos entre setores | Trimestral, agregado e revisável |
| **Preços, volume, ETFs e futuros** | Tendência, força relativa, liquidez, dispersão | Não identificam o investidor nem a intenção |
| **CVM Informe Diário** | Captações, resgates, PL e cotistas de fundos brasileiros | Reapresentações; fundos que investem em fundos (dupla contagem) |
| **CVM CDA** | Carteiras de fundos | Detalhes só após o prazo de confidencialidade |
| **NEFIN Short Interest e Loan Fees** | Posição vendida, dias para cobrir, taxa de aluguel (BTC) | Verificar cobertura e termos |

### 1.4 Fontes brasileiras sobrescrevem o passado: vintages precisam ser construídas

| Fonte | O que informa sobre atualização e histórico | Consequência para o GII |
|---|---|---|
| [CVM DFP](https://dados.cvm.gov.br/dataset/cia_aberta-doc-dfp) e [ITR](https://dados.cvm.gov.br/dataset/cia_aberta-doc-itr) | Atualizados semanalmente com reapresentações; histórico desde 2010 (DFP) e 2011 (ITR); o conjunto principal traz os últimos cinco anos | Guardar cada download semanal com hash. Sem isso, uma reapresentação substitui o número que estava disponível na época |
| [CVM Informe Diário](https://dados.cvm.gov.br/dataset/fi-doc-inf_diario) | Valor da carteira, PL, cota, captações, resgates, cotistas. Últimos 12 meses no conjunto principal; meses M e M-1 reatualizados diariamente (segunda a sábado, 08:00); M-2 a M-11 semanalmente. Históricos desde 2000 e desde 01/2021. Licença ODbL | Snapshot diário. Distinguir dado reapresentado do original ao calcular fluxo |
| [CVM CDA](https://dados.cvm.gov.br/dataset/fi-doc-cda) | Carteiras dos últimos 12 meses; detalhes individuais só após o prazo de confidencialidade | Posições sob confidencialidade são **cobertura incompleta**, nunca ausência de posição |
| [ANBIMA ETTJ](https://www.anbima.com.br/pt_br/informar/curvas-de-juros-fechamento.htm) | A página mantém só os últimos 5 dias úteis e avisa que as curvas migrarão para o ANBIMA Data | Snapshot diário dos parâmetros e vértices; verificar o canal substituto |
| [BCB Expectativas (Focus)](https://dadosabertos.bcb.gov.br/dataset/expectativas-mercado) | Estatísticas calculadas diariamente, publicadas no primeiro dia útil da semana; API OData | Guardar o corte semanal como divulgado. Não reconstruir a "expectativa da época" com histórico revisado |

**Mudança de esquema a tratar:** segundo a CVM, a partir de 08/11/2025 as aplicações de FIDC e FIAGRO entraram nos arquivos `cda_fiim_*` e, a partir de 15/11/2025, esses arquivos passaram a se chamar `cda_fie_*`. O leitor de CDA deve mapear nomes **por período**, sem assumir nome fixo.

**Ação imediata proposta:** iniciar a rotina de snapshots brutos agora. A janela de retenção dessas fontes é curta e **cada dia sem captura é uma vintage perdida**.

### 1.5 Fontes por função (Proposta)

| Função | Fonte |
|---|---|
| Vintages dos EUA | ALFRED |
| Lacunas no Brasil | Publicações originais e snapshots prospectivos (CVM, ANBIMA, Focus) |
| Fundamentos brasileiros | CVM DFP/ITR |
| Documentos e fatos XBRL | EDGAR |
| Fatores e carteiras brasileiras | NEFIN |
| Preços de ações brasileiras | **Mosaico provisório (1.1.1):** brapi.dev (diário, ajuste a confirmar) acumulando histórico próprio + EODHD para teste de cobertura e histórico longo. B3/COTAHIST e espelhos ficam **bloqueados até revisão dos termos**. Decisão ainda aberta, ver Parte III |
| Preços de ações dos EUA | Massive (plano gratuito, 2 anos) e, para exploração pessoal, yfinance fora de rotinas |
| Títulos públicos | Tesouro Transparente |

Cadastro, mudanças de ticker, proventos, deslistagens e retorno total são **problemas separados**. Manter calendários de mercado e conversão cambial consistentes.

### 1.6 Contrato de dados bitemporal

**Contrato mínimo:**

| Campo | Significado |
|---|---|
| `source_id` | Fonte |
| `instrument_id` ou `series_id` | Instrumento ou série |
| `valid_time` / `effective_period` | Período a que o dado se refere |
| `published_at` | Quando a fonte publicou |
| `available_at` | Quando o dado passou a estar disponível ao GII |
| `ingested_at` | Quando foi capturado |
| `vintage_id` | Versão |
| `revision_flag` | Original ou reapresentação |
| `timing_quality` | `observed`, `assumed` ou `date_only` (marca pseudo-tempo-real) |
| `unidade`, `moeda` | Unidade e moeda |
| `snapshot_hash`, `source_url` | Referência e hash do artefato bruto |
| `license_class`, `terms_checked_at` | Governança de uso |
| `schema_version` | Versão do esquema |

**Registro de execução:** `run_id`, instantâneo dos dados, versão de código e modelo, parâmetros, janelas, métricas e falhas. Registros de tese, fonte e versão são **somente acrescentados** ou sucedidos por nova versão.

**Regra do relógio**

- Em produção, `available_at` não antecede o recebimento utilizável pelo GII.
- Em replay histórico, reconstruir a disponibilidade só com evidência da publicação e da versão. Sem isso, marcar como **pseudo-tempo-real**.
- `ASOF JOIN` usa o instante de disponibilidade, com chaves da série e do período pertinente e desempate determinístico. **Nunca juntar apenas pelo trimestre contábil ou competência.**

**Exemplo de junção temporal em DuckDB** (último valor disponível na data de decisão):

```sql
SELECT d.decision_time, d.series_id, o.value, o.valid_time, o.available_at
FROM decisoes d
ASOF LEFT JOIN observacoes o
  ON d.series_id = o.series_id
 AND d.decision_time >= o.available_at;
```

O `ASOF JOIN` devolve, no máximo, uma linha da direita por linha da esquerda ([documentação](https://duckdb.org/docs/2.0/guides/sql_features/asof_join)). Para séries com revisões de períodos antigos, filtrar antes por versão e período, para escolher a vintage correta e não apenas a mais recente.

### 1.7 Rotina de snapshots brutos (frequências propostas)

| Fonte | Frequência | Justificativa na fonte |
|---|---|---|
| CVM Informe Diário | Diária | M e M-1 reatualizados diariamente |
| CVM DFP, ITR e CDA | Semanal | Atualização semanal com reapresentações; CDA com janela de 12 meses |
| BCB Focus | Semanal | Publicado no primeiro dia útil da semana |
| ANBIMA ETTJ | Diária | Página guarda só os últimos 5 dias úteis |
| Tesouro Direto (taxas) | Diária | Arquivo atualizado diariamente |
| CFTC COT | Semanal | Publicado às sextas, com dados da terça anterior |
| ICI fluxos de ETF | Semanal | Estimativas semanais revisáveis |
| SEC EDGAR (submissões) | Diária, respeitando o limite | Atualização em tempo real; ZIP em massa republicado de madrugada |
| FRED/ALFRED | Sob demanda, com `realtime_start` e `realtime_end` | Permite consultar o que se sabia no passado |
| NEFIN | Mensal e a cada atualização de fatores | Atualização informada no site |
| Preços (brapi, Massive) | Diária, após o fechamento | Constrói histórico próprio, respeitando limites do plano gratuito |

### 1.8 Requisitos de engenharia

- Identificadores robustos (ticker + bolsa + moeda; ISIN/FIGI/CIK quando houver).
- Séries ajustadas **e** brutas, com tratamento de splits, dividendos e eventos societários.
- Moedas, calendários, fusos, horários de negociação e periodicidades.
- Faltantes, duplicatas, mudanças de ticker e deslistadas.
- Distinguir tempo real, atrasado, fim de dia e última atualização disponível.
- Cache, limites de API, retry/backoff, monitoramento de falhas e logs detalhados.
- Controle de custo por fonte, token, armazenamento e processamento.
- Segurança de chaves, autorização, privacidade da carteira e direitos de uso.
- Testes unitários, de integração, de consistência entre fontes e de reprodutibilidade.
- Interface que explique em linguagem acessível **o que foi feito, por qual método, com quais dados e limitações**.

### 1.9 Stack inicial (Resolução desta reorganização)

| Componente | Escolha inicial | Observação |
|---|---|---|
| Linguagem | Python (pandas, numpy, statsmodels, scikit-learn, XGBoost/LightGBM) | |
| Armazenamento | **Parquet + DuckDB** | A v3 citava também PostgreSQL. Adotá-lo só com concorrência, múltiplos usuários ou carga que justifique |
| Validação de entradas | Pydantic | |
| Testes | pytest (invariantes temporais) | |
| Interface | Streamlit + Plotly | Aplicação web depois |
| Agendamento | Agendador de Tarefas do Windows | |
| Documentos | Busca textual e semântica com filtros por entidade, seção e data de publicação | |
| Laboratório de modelos | Microsoft Qlib | Não é fonte de cadastro nem garantia de cobertura histórica Brasil–EUA |
| Dependências e código | Fixadas e versionadas | |

### 1.10 Falhas de dados

- Evento crítico sem timestamp confiável, ou dado mais antigo que a tolerância, **bloqueia a publicação daquele sinal**.
- Logar fonte, etapa, motivo, horário e ação de recuperação.
- Nunca preencher com zero uma série indisponível nem trocar de fornecedor silenciosamente.

---

## Camada 2. Cálculo determinístico

### 2.1 Macro global (Global Macro Intelligence)

**Perguntas:** a economia mundial acelera ou desacelera? Quais países estão em expansão, recessão, recuperação ou estagflação? O que muda em inflação, política monetária, fiscal, emprego, produtividade, comércio, crédito e liquidez? Qual a relação entre EUA, Brasil, China, Europa, Japão e Índia? O que os mercados antecipam em comparação com os dados divulgados?

**Regimes:** expansão, desaceleração, recessão, recuperação, reaquecimento inflacionário, estagflação.

**Indicadores:** PIB, PMI/atividade, produção industrial, varejo, emprego, CPI/IPCA/PCE, juros de política, curvas, spreads de crédito, condições financeiras, dólar, moedas, commodities, dívida, liquidez.

**Probabilidades de regime são calculadas e calibradas, nunca inventadas pela IA.**

### 2.2 Métodos por problema

| Problema | Implementação inicial | Evolução condicionada à validação |
|---|---|---|
| **Nowcast Brasil e EUA** | `statsmodels.DynamicFactorMQ` (fatorial dinâmico, filtro de Kalman, dados mensais e trimestrais). Separar o efeito de divulgações novas do de revisões e de mudanças de modelo. Comparar com persistência, equações-ponte e Focus quando variável, horizonte e data forem equivalentes | Modelo hierárquico bayesiano com fatores globais e locais, compartilhamento parcial e erros Student-t. China e Europa por canais mensuráveis (commodities, crédito); Japão e Índia conforme relevância |
| **Regimes econômicos** | HMM com 2 ou 3 estados sobre fatores de atividade, inflação e estresse financeiro. Probabilidades filtradas e parâmetros sem dados futuros. Comparar com regras transparentes e CUSUM. Estados latentes não recebem interpretação definitiva sem diagnóstico de estabilidade | Detecção bayesiana online de mudanças ou modelos semimarkovianos, se melhorarem decisões fora da amostra. Evitar muitos estados diante de poucos ciclos independentes |
| **Expectativas implícitas** | EUA: decomposição ACM do NY Fed (trajetória de juros curtos vs prêmio de prazo). Brasil: curva DI contra o Focus em horizontes compatíveis, respeitando dias úteis e convenções. O diferencial não mede isoladamente prêmio fiscal nem previsão da Selic | Curvas sem arbitragem, decomposição da inflação implícita (expectativa, prêmio de risco, liquidez); densidades de opções com suavização sem arbitragem. Densidades neutras ao risco não são probabilidades físicas |
| **Transmissão de choques** | Estudo de evento e projeções locais de Jordà. Ex.: resposta do USD/BRL, da curva DI e dos setores da B3 em 1, 5 e 20 pregões a uma surpresa inflacionária. Surpresa = divulgado menos expectativa observável antes; sem consenso histórico, usar a expectativa anterior do modelo, **identificada como tal** | Identificação de alta frequência ou variável instrumental. Controlar eventos concorrentes e publicar bandas; sem identificação defensável, reportar associação, não causalidade |
| **Valuation inverso** | Combinações de crescimento, margem, reinvestimento e taxa de desconto compatíveis com o preço. Mostrar faixa de premissas, não solução única. Bancos: lucro residual e capital regulatório no lugar de EV/EBITDA | Monte Carlo com premissas correlacionadas e cenários coerentes (crescimento exige reinvestimento, margem tem limite, juros afetam operação e desconto). Reportar os fatores que mais explicam a dispersão |
| **Risco e alocação** | Modelo por fatores, covariância regularizada por Ledoit–Wolf, composição dos ETFs para exposições indiretas, cenários em BRL e USD. Renda fixa: DV01 por vértice, inflação, spread de crédito. Em CVXPY, comparar manter posições, rebalancear por bandas e otimizar, com limites de concentração, liquidez e giro | Expected Shortfall por cenários, *reverse stress testing*, otimização convexa multiperíodo. Previsões de retorno só entram se melhorarem o resultado líquido sobre políticas mais simples |

**Métodos de carteira discutidos:** média-variância/Markowitz, Monte Carlo, VaR, Expected Shortfall, correlações, volatilidade, estresse e risco por fator. A análise considera o **risco marginal para a carteira**, não só o risco isolado do ativo.

### 2.3 Expectativas implícitas (Market Expectations Intelligence)

Comparar **o que a economia sugere** com **o que os preços incorporam**:

- Juros futuros vs projeções de política monetária.
- Inflação implícita vs projeções e inflação realizada.
- Spreads de crédito vs condições financeiras e inadimplência.
- Valuation vs crescimento, margens e taxa de desconto.
- Volatilidade implícita vs realizada.
- Retornos e fluxos vs resultados e revisões de estimativas.

Uma previsão econômica correta pode não gerar retorno se já estiver no preço. O foco são as **diferenças** entre consenso, cenário fundamentado, expectativa implícita e risco de erro. Tratar a diferença como **hipótese a explicar** (expectativa, prêmio, liquidez), não como medida isolada de qualquer um deles.

### 2.4 Capital Intelligence: três canais sem dupla contagem

**Inversão metodológica (Diretriz):** em vez de partir de notícias e previsões, observar primeiro **o que os mercados estão efetivamente fazendo**, inferir cenários compatíveis e confrontá-los com fundamentos e acontecimentos macro.

**Escalas:** *macro* (ações, títulos, moedas, ouro, commodities, crédito, desenvolvidos/emergentes, duration, liquidez); *intermediária* (setores, estilos, tamanhos, ETFs); *micro* (empresas, small caps, volume, volatilidade, opções, posicionamentos divulgados).

| Canal | Cálculo | Cuidados |
|---|---|---|
| **1. Fluxo observado ou estimado a partir de cotas** | Brasil: no Informe Diário da CVM, (captações − resgates) / PL anterior para fundos elegíveis, classificados por mandato, com tratamento de interposição entre fundos e guarda de reapresentações. EUA: emissão líquida estimada do ICI para agregados; por ETF, variação das cotas em circulação ajustada por eventos societários e valorizada pelo NAV na convenção do emissor | Preço e volume isolados **não são fluxo**. Fonte por ETF setorial ainda não definida (ver Parte III) |
| **2. Posicionamento divulgado** | COT da CFTC: posição líquida por categoria como proporção do *open interest*, variação semanal e percentil histórico. 13F: fotografia trimestral parcial para testar persistência | A data que habilita uso é a **divulgação**, não o fechamento de referência. 13F jamais para datar operações nem inferir a carteira total. Separar posição vendida, volume de venda a descoberto e demanda aparente por proteção em opções |
| **3. Pressão inferida pelo mercado** | Amplitude da alta, dispersão entre setores, retorno residual após controlar mercado, juros e câmbio | Agregar sinais derivados dos mesmos preços como **bloco correlacionado**. Um índice puxado por poucas ações não confirma rotação ampla |

**Extensão:** estimar pressão como estado latente, com observações de periodicidades distintas, pesos ligados a ruído e cobertura e tratamento robusto de extremos. Divulgar a cobertura e os canais que sustentam ou contradizem a leitura. Testar se fluxo e posicionamento acrescentam informação **fora da amostra** depois que o modelo já conhece preço, volume e volatilidade. Se não acrescentarem, ficam como uso descritivo.

**Indicadores quantitativos:** volume relativo, VWAP, OBV, Money Flow Index, força relativa, momentum, volatilidade realizada/implícita, put/call, open interest, posicionamento líquido, inclinação da curva, spreads de crédito, fluxos de ETF, breadth, concentração, dispersão. Com trades/quotes intradiários, estimar agressão compradora/vendedora, ainda sem atribuir identidade.

**Cuidados por fonte**

- **CFTC:** relatórios às sextas com dados de terça ([guia](https://publicreporting.cftc.gov/stories/s/User-s-Guide/p2fg-u73y/)). A classificação do operador é autodeclarada e revisada; a mesma entidade pode ter classificações distintas por mercado. Em 23/12/2026 a CFTC avisou que uma transferência de contas causou grande deslocamento da categoria Comercial para a Não Comercial em vários mercados de certificados de energia renovável, sem afetar futuros financeiros. **Regra:** tratar avisos desse tipo como evento de dados e sinalizar ruptura de série.
- **ICI:** fluxos semanais são estimativas de totais da indústria, revisáveis, e diferem dos mensais.
- **13F:** prazo de 45 dias após o trimestre; consultar o [FAQ da SEC](https://www.sec.gov/rules-regulations/staff-guidance/frequently-asked-questions-about-form-13f) antes de interpretar.
- **FINRA:** o volume de vendas a descoberto não equivale a *short interest*, não é consolidado com dados de bolsa e não inclui operações não divulgadas publicamente.
- **Brasil:** Informe Diário, CDA com confidencialidade e NEFIN Short Interest formam os três canais locais. Evitar dupla contagem entre fundos que investem em fundos e registrar a cobertura de cada canal na ficha do boletim.

### 2.5 Benchmark brasileiro de fatores (NEFIN)

**Protocolo proposto:**

- Todo sinal brasileiro é avaliado em retorno **após** controlar Rm-Rf, SMB, HML, WML e IML. **Alfa sem esse controle não é reportado como achado.**
- Registrar a versão (valor-ponderada ou igual-ponderada) e a frequência (diária ou mensal). O fator mensal é o diferencial entre os retornos mensais dos dois portfólios, não o composto do fator diário. A correlação diária entre versões varia de 0,63 a 0,85.
- Estimar exposições fatoriais por ativo em janela móvel **só com dados até a data**, e usar o resíduo como "retorno específico" na análise de divergências.
- O WML do NEFIN é o campo natural de teste do momentum com risco gerenciado.

**Outros conjuntos NEFIN a avaliar** (verificar cobertura e termos antes de usar):

| Conjunto | Frequência informada | Uso possível |
|---|---|---|
| Short Interest (posição vendida, dias para cobrir, taxa de aluguel) | Diária | Canal local de posicionamento |
| Loan Fees (taxa de aluguel no BTC) | Semanal | Custo e pressão de venda a descoberto |
| Illiquidity Index | Mensal | Condição de liquidez do mercado brasileiro |
| Cost of Equity por setor (sete setores; 1, 5, 10 e 20 anos) | Mensal | Âncora de taxa de desconto setorial no valuation inverso |
| Portfolios por tamanho, valor, momentum, iliquidez e indústria | Atualizado em set/2026 | Referências de comparação |
| Dividend Yield | Semanal | Contexto de valuation agregado |

### 2.6 Catálogo de instrumentos por camada analítica

"Prioridade" é a ordem proposta de implementação, não a qualidade do método. "Limite" é a restrição que impede o uso ingênuo.

| Camada | Instrumento | Uso proposto | Limite | Prioridade |
|---|---|---|---|---|
| Nowcast | [`DynamicFactorMQ`](https://www.statsmodels.org/stable/generated/statsmodels.tsa.statespace.dynamic_factor_mq.DynamicFactorMQ.html) (EM, mensal e trimestral, cálculo de "news") | Núcleo do módulo macro; decompor cada revisão do nowcast em contribuição de cada divulgação | Dados brasileiros exigem vintages próprias | Alta |
| Nowcast | [NY Fed Staff Nowcast](https://libertystreeteconomics.newyorkfed.org/2023/09/reintroducing-the-new-york-fed-staff-nowcast/) (volatilidade estocástica, ajuste de outliers) | Referência de robustez a choques extremos | Descreve o modelo, não um pacote pronto | Média |
| Nowcast | [Modelo fatorial por componentes do PIB](https://www.newyorkfed.org/research/staff_reports/sr1152) | Respeita a identidade contábil e gera densidades por componente | Melhora de 15% em RMSE e 20% em log-score é da amostra americana do artigo | Média |
| Juros | [ACM, prêmio de prazo do NY Fed](https://www.newyorkfed.org/research/data_indicators/term-premia-tabs) (cinco fatores, sem arbitragem, 1 a 10 anos, diário e mensal, desde 1961) | Separar trajetória esperada dos juros curtos e prêmio | O NY Fed informa que as séries não são estimativas oficiais do banco | Alta |
| Inflação | [Expectativas do Cleveland Fed](https://www.clevelandfed.org/indicators-and-data/inflation-expectations) (Tesouro, inflação, swaps, pesquisas) | Expectativa, prêmio de risco de inflação e juro real | Modelo de Haubrich, Pennacchi e Ritchken (2012), aplicado aos EUA | Média |
| Brasil | [ETTJ da ANBIMA](https://www.anbima.com.br/informacoes/est-termo/CZ.asp) (quatro betas e dois lambdas; prefixada e IPCA; inflação implícita) | Comparar a curva com o Focus em horizontes equivalentes | A diferença é divergência a explicar, não prêmio fiscal puro | Alta |
| Ciclo e r* | [Holston-Laubach-Williams](https://www.newyorkfed.org/research/policy/rstar); [filtro de Hamilton](https://www.nber.org/papers/w23429) no lugar do HP | Juro neutro e componente cíclico sem os artefatos do HP | Sem série oficial de r* para o Brasil; qualquer estimativa local é do projeto | Média |
| Condições financeiras | [NFCI/ANFCI](https://www.chicagofed.org/research/data/nfci/about) (105 medidas, semanal); [FCI-G do Fed](https://www.federalreserve.gov/econres/notes/feds-notes/a-new-index-to-measure-us-financial-conditions-20230630.html) | Variáveis de regime e filtro de contexto | Índices agregam; não indicam causa | Média |
| Incerteza | [EPU](http://www.policyuncertainty.com/methodology.html), [GPR](https://www.matteoiacoviello.com/gpr.htm), [AI-GPR diário](https://www.matteoiacoviello.com/ai_gpr.html) | Contexto de risco político e geopolítico | O AI-GPR usa LLM para pontuar notícias; aplicar a regra de look-ahead | Baixa |
| Choques | [Projeções locais e VAR](https://www.econometricsociety.org/publications/econometrica/2021/03/01/local-projections-and-vars-estimate-same-impulse-responses); [BVAR hierárquico (GLP)](https://www.nber.org/papers/w18467); [pacote R BVAR](https://github.com/nk027/bvar) | Com amostras brasileiras curtas, BVAR com prior hierárquico; projeções locais como verificação | A escolha é de viés e variância; identificação continua sendo hipótese | Alta |
| Contágio | Spillover de Diebold–Yilmaz ([descrição](https://metricgate.com/docs/diebold-yilmaz-connectedness-spillover/)) | Mapa de transmissão entre classes de ativos | Descritivo, não causal | Baixa |
| Micro | [Markups de De Loecker, Eeckhout e Unger](https://www.janeeckhout.com/wp-content/uploads/26.pdf) | Indicador de poder de preço por setor | Depende de hipóteses de produção; usar como indício | Média |
| Micro | [Rede de insumo-produto (Acemoglu et al.)](https://www.econometricsociety.org/publications/econometrica/2012/09/01/network-origins-aggregate-fluctuations) | Propagação de choques no piloto de data centers e energia | Não prova relação comercial específica entre duas empresas | Média |
| Valuation | [ERP implícito de Damodaran](https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/histimpl.html) (anual desde 1960, mensal desde set/2008) | Âncora de taxa de desconto; em julho de 2026 ele usou 4,42% e, após ajuste de risco de default dos EUA, 4,17% ([post](https://www.linkedin.com/pulse/equity-risk-premiums-country-july-2026-update-aswath-damodaran-zti8c)) | Premissas do autor; conferir a atualização vigente | Média |
| Fatores | [NEFIN](https://nefin.com.br/data/risk-factors/) (Rm-Rf, SMB, HML, WML, IML, taxa livre de risco) | Benchmark obrigatório brasileiro | Versões diferem; declarar a usada | Alta |
| Fatores latentes | [IPCA](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2983919) (pacote [ipca](https://github.com/bkelly-lab/ipca)); [autoencoder de precificação](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3335536) | Fatores com exposições dependentes de características | Resultados de mercados desenvolvidos; só depois do baseline | Baixa |
| Risco de fator | [Momentum com risco gerenciado](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2041429) | Escalar o WML do NEFIN pela volatilidade prevista | Resultado do artigo vale para os EUA; testar no Brasil com custos | Alta |
| Custos | [Buy/hold spread](https://www.nber.org/papers/w20721) | Reduzir giro dos sinais | Exige simulação de execução | Alta |
| Previsão de séries | [Chronos-2](https://huggingface.co/amazon/chronos-2) (120M parâmetros, aberto, com covariáveis); [Chronos-3](https://www.amazon.science/blog/introducing-chronos-3-steering-forecasts-with-natural-language) (04/12/2026, contexto em texto) | Concorrentes de baseline para atividade, volatilidade e volumes | Liderança em benchmarks é relatada pelo fornecedor e não é de retornos financeiros; texto de contexto escrito com hindsight contamina o teste | Baixa |
| Complexidade | [Virtue of Complexity](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3984925) | Justifica testar modelos com mais parâmetros que observações | Evidência do mercado agregado americano | Baixa |
| Causalidade | [Double/Debiased ML](https://arxiv.org/abs/1608.00060) | Perguntas do tipo "o fluxo causa retorno?" | Exige hipóteses de identificação explícitas | Média |

### 2.7 Valuation e análise fundamentalista (cálculo)

Receita, crescimento, lucro, margens, ROE, ROIC, endividamento, fluxo de caixa livre, P/L, EV/EBITDA, dividendos, DCF, comparáveis, projeções, qualidade de resultados e risco setorial. **Bancos exigem métricas próprias**: não comparar indiscriminadamente dívida líquida/EBITDA de bancos e indústrias.

---

## Camada 3. Detecção

### 3.1 Três leituras independentes

| Leitura | Produto mínimo | O que **não** se pode inferir diretamente |
|---|---|---|
| **Economia real** | Nowcasts de atividade e inflação, com intervalo de incerteza e contribuição das divulgações e revisões | Que a versão disponível hoje estava disponível quando o sinal teria sido emitido |
| **Preço e expectativas** | Curvas de juros, spreads, retorno relativo, premissas operacionais compatíveis com o preço | Que o preço incorpora uma única expectativa, ou que um cenário econômico favorável implica retorno excedente |
| **Fluxos e posicionamento** | Captação líquida, emissão de cotas, posição em futuros e proxies de pressão identificados separadamente | Identidade ou intenção do investidor final a partir de agregados |

### 3.2 Divergence Intelligence Engine

Procurar divergências entre:

- Macroeconomia e preços.
- Fundamentos e preço da empresa.
- Fluxos/posicionamento e desempenho de mercado.
- Setor e empresa.
- Estimativas de analistas e resultados efetivos.
- Expectativas implícitas e cenários econômicos plausíveis.

**Divergência é gatilho de investigação, não sinal automático de compra.**

### 3.3 Exemplos de investigação (hipotéticos)

**Exemplo A, aversão a risco.** Defensivos ganham força, small caps enfraquecem, spreads de crédito abrem, proteção em opções fica mais demandada e fundos de ações registram resgates. Hipótese: menor apetite por risco. Antes de atribuir a narrativa macro, procurar alternativas: hedges, rebalanceamento, eventos específicos, efeitos técnicos.

**Exemplo B, reaceleração.** Industriais e small caps superam o índice, cobre sobe, spreads permanecem controlados e indicadores antecedentes melhoram. Hipótese: reaceleração da atividade. Verificar países, setores, empresas e se já foi precificado.

**Exemplo C, rotação sem sustentação.** Industriais e small caps sobem, mas o nowcast não melhora e os spreads não fecham. Procedimento:

1. Remover primeiro a exposição a mercado, juros e câmbio, com coeficientes estimados até a data.
2. Comparar a amplitude do movimento entre os componentes.
3. Verificar se captação ou posicionamento sustentam a rotação.
4. Confrontar a hipótese de melhora econômica com fechamento de posições vendidas, rebalanceamento e eventos específicos.
5. Sem evidência discriminante, publicar **"movimento detectado, causa indeterminada"**.

### 3.4 Aplicação macro e micro ao fluxo de investigação

- **Nowcast e surpresa:** calcular a "news" de cada divulgação com o `DynamicFactorMQ`; a resposta de USD/BRL, DI e setores à surpresa entra por BVAR e projeções locais, com bandas.
- **Expectativas e prêmios:** EUA com ACM e Cleveland Fed; Brasil com ETTJ ANBIMA contra Focus.
- **Regime e restrição financeira:** NFCI, ANFCI e FCI-G como variáveis de estado; r* de HLW e filtro de Hamilton para ciclo e tendência (para o Brasil, r* é estimativa do projeto).
- **Microeconomia do piloto de energia:** insumo-produto para propagação; markups para poder de preço; carteira de pedidos, prazo de conexão e capital de giro para captura de valor; ERP e custo de capital setorial para o valuation inverso.

---

## Camada 4. Investigação por IA

### 4.1 Papéis (Resolução desta reorganização)

A v3 listava 10 "agentes lógicos", mas a própria seção 29 dizia que um pesquisador e um revisor bastam na primeira versão. Resolução: **apenas os dois primeiros papéis usam IA generativa; os demais são módulos determinísticos.**

| Papel | Natureza | Responsabilidade |
|---|---|---|
| **Pesquisador** | IA com ferramentas | Lê documentos, extrai fatos com trecho de origem, formula hipótese principal e concorrente, busca contrapontos |
| **Revisor/Cético** | IA com ferramentas | Verifica fontes, inconsistências, evidências contrárias e *data leakage* |
| Macroeconômico | Módulo (Camada 2) | Regimes, países, indicadores, cenários |
| Capital Intelligence | Módulo (Camadas 2 e 3) | Fluxos, posicionamento, microestrutura |
| Quantitativo | Módulo (Camadas 2 e 5) | Features, modelos, validação, sinais |
| Valuation | Módulo (Camada 2) | Cenários de valor, margem de segurança |
| Risco | Módulo (Camadas 2 e 6) | Estresse, concentração, fatores |
| Fundamentalista, Setorial, Tendências | Módulos de dados + leitura assistida | Empresas, cadeias, mudanças estruturais |
| Coordenador | Orquestração (código) | Consolida análises, oportunidades e explicações |

Evitar agentes redundantes que apenas aumentem custo. A IA usa ferramentas determinísticas para cálculos, preserva citações e mostra premissas. **Nenhuma ferramenta de ordens é necessária.**

### 4.2 IA documental

- Busca textual e semântica com filtros por entidade, seção e data de publicação.
- Comparar versões de documentos da SEC e da CVM para extrair mudanças de guidance, capex, dívida, atraso, concentração de clientes e margens.
- Números publicados apontam para o **trecho de origem** ou para cálculo determinístico.
- Embeddings entram primeiro para extrair eventos verificáveis.
- **Restrição de look-ahead:** ver Camada 0.2.

### 4.3 Grafo de evidências

Iniciar com **tabelas** de entidades e relações, sem banco de grafos obrigatório. Entidades: países, setores, empresas, produtos, fornecedores, clientes, commodities, variáveis macro, eventos, instrumentos.

Para cada relação: `origem_id`, `relação`, `destino_id`, janela de validade, `published_at`, `documento_id`, trecho e status (**documentada, inferida ou não confirmada**). Distinguir exposição a um segmento, participação em projeto específico e relação comercial comprovada. Usar o documento original para segmentos ou extensões XBRL ausentes dos agregados padronizados da SEC. **Não inventar cadeias de fornecimento nem relações comerciais.**

### 4.4 Global Trends Intelligence

Combinar séries econômicas com notícias, comunicados, SEC/CVM, balanços, apresentações, transcrições de earnings calls, relatórios setoriais, anúncios de investimento, patentes e mudanças regulatórias.

### 4.5 Piloto: infraestrutura de IA e energia

**Cadeia:** data center → conexão elétrica → obras e equipamentos → receita e caixa.

- Usar a IEA para dimensionar o tema e os documentos empresariais para testar captura de valor.
- Diferenciar **anúncio, contrato assinado, construção e entrada em operação**.
- Examinar viabilidade de conexão, reforços, prazo de energização, conversão da carteira de pedidos em receita, margem e capital de giro.
- **Só depois** confrontar a tese com o valuation inverso.
- Efeitos de segunda e terceira ordem: semicondutores, equipamentos elétricos, refrigeração, geração, transmissão, serviços de infraestrutura.
- Empresas mencionadas na discussão (NVIDIA, AMD, Eaton, Vertiv, GE Vernova, Quanta Services) são **exemplos setoriais, não recomendações de compra**.

Uma tendência setorial pode ser real e ainda estar integralmente precificada.

---

## Camada 5. Validação (portão)

### 5.1 Alvos e estágios de modelagem

**Primeiro alvo de seleção:** ordenar ativos por retorno total **relativo a benchmark** em 21 e 63 pregões, por mercado, com moeda e benchmark definidos antes do estudo. Em paralelo, estimar quantis de perda. O score de ordenação não é probabilidade nem previsão de retorno percentual.

| Estágio | Método | Condição para avançar |
|---|---|---|
| **Referência** | Score de momentum residual, qualidade e valuation; Ridge ou Elastic Net como primeira referência treinável. Para ETFs, fatores de mercado e exposição da carteira em vez de fundamentos contábeis do fundo | Demonstrar ordenação consistente e comparar com regras transparentes líquidas de custos |
| **Não linearidade** | LightGBM *lambdarank*, com grupos por data e mercado, relevância ordinal e poucas variáveis. Introduzir macro, fluxo e texto **um bloco por vez** | Melhorar Rank IC de Spearman, resultado do grupo selecionado e Information Ratio líquido, com mesmo universo, risco e giro comparáveis |
| **Incerteza** | Regressão quantílica com janela de calibração posterior ao treino; testar conformal adaptativo se a cobertura se deteriorar | Monitorar cobertura e largura por horizonte e regime. Cobertura média não garante proteção em crises. **Abster-se** se a faixa for ampla demais, a fonte desatualizada ou a evidência insuficiente |
| **Fronteira** | Chronos-2 e Chronos-3 como concorrentes para atividade, volatilidade ou volumes, **não** como previsão automática de ações | Superar persistência, modelos estatísticos ou LightGBM. Em modelos pré-treinados, investigar contaminação histórica e exigir teste prospectivo |

O estudo de [Gu, Kelly e Xiu](https://academic.oup.com/rfs/article/33/5/2223/5758276) motiva testar interações não lineares, mas não valida a transferência dos resultados para a B3 ou para o universo do GII. Apresentar métricas de ranking e retorno econômico **separadamente**.

**Aplicação por estratégia:** preservação mede cobertura de passivos na moeda e no prazo corretos, sob choques de inflação, juros e liquidez; renda mede sustentabilidade do caixa distribuível; qualidade, crescimento e value confrontam premissas implícitas com geração de caixa; small caps exigem filtros de liquidez, financiamento e diluição; swing e eventos especiais ficam condicionados a horários e preços executáveis confiáveis; macro e proteção precisam de cenários, benchmark e orçamento de risco próprios.

### 5.2 Primeiro experimento

**Hipótese:** surpresas macroeconômicas e posicionamento acrescentam informação à rotação setorial já observada nos preços.

**Desenho:**

- **Universo:** 15–25 instrumentos líquidos (ETFs setoriais americanos, referências brasileiras de ações, proxies líquidos de duration, dólar, crédito e commodities). **Rodar mercado por mercado**, começando pelos EUA, até a fonte de preços do Brasil estar confirmada.
- **Frequência:** dados diários, decisão semanal, horizontes de 21 e 63 pregões.
- **Congelar antes de testar:** universo elegível, referência por grupo, moeda, regras de rebalanceamento, métrica principal, custos e o **número de configurações avaliadas**.
- Variáveis de cenário podem integrar o painel sem entrar no universo ranqueado.

| Configuração | Entradas e modelo | Comparação útil |
|---|---|---|
| **A** | Momentum e volatilidade; referência linear regularizada | Desempenho atribuível a dados simples de mercado |
| **B** | Mesma classe de modelo, A + surpresas macro | B contra A: valor incremental de macro |
| **C** | Mesma classe de modelo, B + fluxo e posicionamento | C contra B: valor incremental de capital |
| **D** | Mesmas entradas de C em LightGBM | D contra C: valor incremental da não linearidade |

**Leitura honesta do poder estatístico** (nota desta reorganização): 15–25 instrumentos, decisão semanal e horizontes de 21 e 63 pregões dão amostra curta. Com o limiar t > 3, o resultado mais provável pode ser "não superou o baseline". Isso é aceitável se o experimento for encarado como **teste de infraestrutura e método**, não como busca de alfa. **A surpresa macro depende de consenso histórico, que não é gratuito**; usar a expectativa anterior do modelo enfraquece o contraste B contra A e deve ser declarado.

### 5.3 Protocolo de validação

**Walk-forward** com blocos temporais e **período final intocado**. Ajustar transformações, imputação e modelo dentro de cada janela. Retirar observações cujos rótulos futuros se sobrepõem ao período de validação. Executar no primeiro preço negociável após o sinal, respeitar calendários de Brasil e EUA e modelar custos, spread, slippage e limites de liquidez.

**Métricas:** retorno e Information Ratio líquidos, Rank IC, drawdown, Expected Shortfall (quando a amostra comportar), giro e desempenho por regime. Registrar inclusive tentativas descartadas; bootstrap em blocos para incerteza.

**CPCV (validação cruzada combinatória com purga e embargo).** Dividir o tempo em N grupos contíguos e testar toda combinação de k grupos. Com N = 6 e k = 2: 15 divisões treino/teste e 5 caminhos completos de backtest; a fração de treino antes da purga é (N − k)/N. A **purga** remove do treino as observações cujo intervalo de rótulo se sobrepõe ao do teste; o **embargo** remove um intervalo logo após cada bloco de teste. Rótulos de 21 ou 63 pregões criam exatamente essa sobreposição. Referências: [explicação](https://python.financial/concepts/combinatorial-purged-cross-validation/) e [implementação compatível com scikit-learn](https://github.com/landtml/purgedcv). *Limite:* os caminhos não são independentes, e o método não prova que a estratégia selecionada generalizará.

**Correção por busca**

- [Deflated Sharpe Ratio (Bailey e López de Prado, 2014)](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2460551): corrige seleção entre múltiplos testes e não normalidade.
- [Versão unificada de 2026](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7198158): DSR-L (benchmark de localização), DSR-LS (acrescenta a dispersão do máximo selecionado) e DSR-EO (usa a distribuição completa da busca quando a inferência exata é viável).
- **Exigência operacional:** registrar **antes** de rodar quantas configurações serão avaliadas. Sem esse número, o DSR não corrige a seleção.

**Comparação de modelos**

- [Model Confidence Set](https://www.jstor.org/stable/41057463): em vez de eleger um "melhor modelo", produz o conjunto que contém o melhor com dado nível de confiança. Dados pouco informativos geram conjunto grande, o que é uma resposta honesta.
- [Giacomini e White](https://www.jstor.org/stable/4123083): avalia se um previsor é melhor condicionalmente ao estado atual da economia, para modelos aninhados ou não.

**Limiares e custos:** reportar a estatística t ao lado de 3,0 (Harvey, Liu e Zhu) e 2,78 (Hou, Xue e Zhang). O retorno de referência é sempre **líquido de custos**, com buy/hold spread na regra de rebalanceamento.

**Avaliação do nowcast e das expectativas**

- Separar erro contra a **primeira divulgação** e contra o **dado revisado**.
- MAE por estágio do trimestre.
- Previsões distribucionais: CRPS e cobertura/largura dos intervalos.
- Eventos verificáveis: Brier score, log loss e calibração, não apenas taxa de acerto.
- O painel mostra quando a série está atrasada e quanto do intervalo decorre de dados ainda não publicados.

### 5.4 Portões de aprovação (consolidados)

| # | Portão | Critério |
|---|---|---|
| 1 | **Disponibilidade** | Zero uso de dados indisponíveis na data |
| 2 | **Reprodutibilidade** | Mesmo resultado com mesmo snapshot, dependências e parâmetros |
| 3 | **Robustez** | Vantagem líquida sobre a referência que não desapareça ao **dobrar os custos** ou **retirar a janela mais favorável**, com análise de incerteza e estabilidade |
| 4 | **Busca registrada** | Número de configurações registrado antes do teste; DSR e estatística t ajustada reportados |
| 5 | **LLM controlado** | Nenhum insumo gerado por LLM em validação histórica sem controle de look-ahead |
| 6 | **Termos de uso** | Fonte verificada e registrada |
| 7 | **Valor incremental de capital** | Para sinais de fluxo e posicionamento: ganho fora da amostra sobre o modelo que já contém preço, volume e volatilidade |
| 8 | **Modo sombra** | 8–12 semanas sem ordens, verificando qualidade de dados, alertas e execução simulada |

**O modo sombra verifica operação, não comprova retorno excedente.** Se macro, fluxo ou ML não superarem o baseline, mantê-los apenas como monitoramento, contexto ou risco.

**Resultado possível de cada sinal:** promover a sinal · manter como contexto · descartar.

---

## Camada 6. Decisão e carteira

### 6.1 Opportunity Discovery Engine

Gera listas **separadas por estratégia** (ver tabela em 3.2). Cada oportunidade relaciona: ativo, tese, estratégia, horizonte, liquidez, cenários otimista/base/adverso, riscos, custos e impostos, condições de invalidação e efeito na carteira. **Valores de retorno não podem ser inventados.**

### 6.2 Emerging Companies Radar (small caps)

**Sinais:** aceleração de receita, melhora de margens e caixa, redução de dívida, novos contratos, expansão de mercado, tecnologia, revisões de estimativas, liquidez, interesse dos investidores.

**Riscos obrigatórios:** concentração de clientes, competição, execução, financiamento, diluição, governança, liquidez, valuation.

**Validação:** só é promovido com t ajustado, custos e controle NEFIN (Camada 5). A v3 não previa caminho de validação para este módulo; ele entra na etapa 6 do roteiro.

### 6.3 Portfolio & Risk Intelligence

Gestão integrada de ativos B3/EUA, renda fixa, ETFs, FIIs, moedas e commodities quando aplicável. Mede exposição geográfica, setorial, cambial, duration, concentração, fatores, liquidez, volatilidade, correlação e estresse. Simula aportes e alternativas de alocação.

**Exemplo de concentração oculta:** ações de tecnologia dos EUA + Nasdaq-100 + ETF de semicondutores + empresas de infraestrutura de IA podem representar concentração temática maior do que sugere o número de tickers.

**Distinguir segurança** em termos de crédito, oscilação de mercado, inflação, liquidez e moeda.

**Pendência:** formato de entrada da carteira (posições, custo, impostos, corretoras) ainda não está definido. A especificação de implementação propõe um CSV simples.

### 6.4 Investment Decision Center

Interface de decisão que consolida os motores e apresenta **alternativas por objetivo, sem impor uma única operação**.

**Consulta-exemplo:** *"Tenho R$ 20 mil disponíveis. Considerando economia mundial, Brasil, EUA, riscos e minha carteira, quais alternativas existem para investir em horizontes distintos?"* A resposta traz, para cada alternativa: ativo, tese, estratégia, horizonte, liquidez, cenários, riscos, custos/impostos, invalidação e efeito na carteira.

---

## Camada 7. Interface e rotina operacional

### 7.1 Painéis

| Painel | Conteúdo |
|---|---|
| **1. O mundo agora** | Mapa macro global; EUA e Brasil em destaque; China, Europa, Japão e Índia; indicadores, regimes, riscos |
| **2. Para onde vai o capital?** | Fluxos, futuros, ETFs, rotação, opções, sinais contraditórios |
| **3. Onde estão as oportunidades?** | Listas por segurança, renda, qualidade, crescimento, value, small caps, curto prazo, macro, eventos |
| **4. Minha carteira** | Composição, risco, exposição macro, cenários, novos aportes |
| **5. Investigações da IA** | Hipóteses abertas, evidências, revisões, invalidações, resultados |
| **Investment Decision Center** | Decisão por objetivo (Camada 6) |

**Princípio de interface:** explicar em linguagem acessível o que foi feito, por qual método, com quais dados e quais limitações. Referência de usabilidade para indivíduo: Koyfin.

### 7.2 Primeiro produto: boletim semanal reabrível

O boletim é **reabrível exatamente como foi publicado**. Cada ficha traz:

- Data de corte.
- Evidência nova e reação do mercado.
- Cenário já implícito no preço.
- Hipótese principal e concorrente.
- Critérios observáveis de invalidação.
- Horizonte e benchmark.
- Fontes e cobertura de cada canal.
- Exposição da carteira, quando disponível.

Após o vencimento, registrar **separadamente**: o cenário ocorreu? o mercado reagiu como esperado? houve ganho líquido? **Acertar a economia e acertar a decisão são testes diferentes.**

### 7.3 Rotina operacional desejada

| Momento | Atividade |
|---|---|
| **Antes do mercado** | Agenda econômica, eventos corporativos, mudanças macro, riscos da carteira |
| **Durante o pregão** (se os dados permitirem) | Preços, volatilidade, movimentos anormais, alertas de fluxo, alterações de risco |
| **Após o fechamento** | Atualização de séries, força relativa, desempenho, mudanças de sinais, relatório |
| **Semanal** | Rotação, COT, fluxos de fundos, revisão de oportunidades, boletim |
| **Mensal** | Cenários, risco, carteira, revisão de teses, aportes |
| **Trimestral** | Resultados, 13F, mudanças estruturais, avaliação de estratégias |

---

## Camada 8. Memória e aprendizado

### 8.1 Investment Research Memory

Cada tese registra:

- ID, data/hora de criação e horizonte.
- Fontes, versões/vintages e dados efetivamente disponíveis naquele momento.
- Cenário macro, hipótese, mecanismo causal e alternativas.
- Ativos/estratégias associados, valuation, risco e benchmark.
- Evidências favoráveis e contrárias.
- Indicadores de confirmação e de invalidação.
- Probabilidades calibradas e incerteza, quando houver modelo apropriado.
- Atualizações, revisões, resultados, erros e lições.

### 8.2 Avaliação retrospectiva

Após o prazo: o cenário ocorreu? o preço respondeu? houve retorno excedente? o risco foi previsto? qual premissa falhou? Medir a qualidade histórica das análises.

**Regra:** registros somente acrescentados ou sucedidos por nova versão. **A IA não reescreve retrospectivamente a tese original.**

---

# Parte III. Execução

## Roteiro único

Este roteiro **substitui** as 8 fases da seção 20, a parte de roteiro da seção 31 e as etapas da seção 40 da v3. A versão detalhada, com etapas E0 a E11 para implementação, está em `00_especificacao_implementacao.md`.

| Etapa | Entrega | Critério de conclusão | Camadas |
|---|---|---|---|
| **0 (já)** | Rotina de snapshots brutos com hash e data de ingestão para CVM, ANBIMA, Focus, Informe Diário e Tesouro. Registro de termos de uso. Decisões bloqueantes (ver abaixo) | Arquivos acumulando diariamente, com log de falhas e termos registrados | 0 e 1 |
| **1** | Contrato bitemporal em DuckDB e testes de relógio com pytest | Nenhum teste usa dado cujo `available_at` seja posterior à decisão | 1 |
| **2** | Baseline: preços EUA (e Brasil quando houver fonte), fatores NEFIN, momentum com risco gerenciado, buy/hold spread | Resultado líquido, validado por CPCV, DSR e número de tentativas registrado | 2 e 5 |
| **3** | Nowcast mensal/trimestral e BVAR para a camada macro; expectativas (ACM; ETTJ vs Focus) | Erro por estágio, cobertura de intervalos e decomposição de *news* | 2 |
| **4** | Fluxo e posicionamento (CFTC, ICI, Informe Diário, NEFIN Short Interest) | Ganho fora da amostra sobre o baseline que já contém preço, volume e volatilidade | 2 e 5 |
| **5** | Boletim semanal reabrível, fichas de tese e modo sombra de 8 a 12 semanas | Dados, alertas e execução simulada estáveis | 3, 4, 7 e 8 |
| **6** | Carteira, risco, triagem por estratégia (incluindo radar de small caps com validação própria) usando **apenas sinais que passaram no portão** | Cálculos auditáveis e compatíveis com perfil e objetivos | 6 |
| **7 (opcional)** | IPCA e autoencoder, Double ML, Chronos-3, insumo-produto, spillover | Só entram se o baseline estiver validado e houver ganho incremental demonstrado | 2 e 5 |

**Prova de conceito mínima:** universo reduzido de ETFs e setores dos EUA, ações selecionadas de B3 e EUA, indicadores macro de EUA/Brasil e alguns globais; coleta diária/semanal sem tick-by-tick pago; um painel macro, um de capital, um screener, um relatório de tese com contraditório; uma estratégia simples por categoria prioritária, sem operação automática; registro de datas de divulgação e custos simulados; comparação de fontes e resultados com benchmarks antes de ampliar a complexidade.

## Decisões bloqueantes e pontos em aberto

### Bloqueantes (decidir antes das etapas 1 a 2)

| # | Decisão | Estado em V0.3 |
|---|---|---|
| 1 | **Fonte de preços do Brasil** | **Fonte provisória definida (1.1.1):** brapi.dev + teste de EODHD; B3 e espelhos bloqueados. Falta confirmar por teste o ajuste por proventos, a cobertura (PETR4.SA, VALE3.SA), os termos de armazenamento e, se for o caso, comprar o EODHD pago. Até lá, o experimento roda **mercado por mercado**, começando pelos EUA |
| 2 | **Orçamento mensal máximo** (IA, dados, infraestrutura) | Aberta. Referência: EODHD pago a cerca de US$ 19,99/mês |
| 3 | **Uso exclusivamente pessoal ou comercial/compartilhado** | Aberta. Vários planos gratuitos são só para uso pessoal |
| 4 | **Consenso macro histórico** | Sem fonte gratuita com API. **Proposta:** usar a expectativa anterior do modelo, declarada, e capturar consenso prospectivo só após verificar termos |
| 5 | **Fluxo por ETF setorial** | Sem série gratuita confirmada. **Proposta:** ICI agregado + Informe Diário da CVM; fluxo por ETF só se uma fonte for encontrada |
| 6 | **Formato de entrada da carteira** | **Proposta:** CSV simples (ver especificação de implementação) |

### Demais pontos a definir ao retomar

- Horizonte e proporção de capital por estratégia.
- Corretoras e tipos de ativos acessíveis; impostos e custos Brasil/EUA.
- Fim de dia vs intradiário/tempo real.
- Disponibilidade e ambiente de execução (local ou nuvem).
- Universo inicial de ativos e ETFs; inclusão de renda fixa, FIIs, opções e futuros.
- Modelo de IA contratado, capacidades de API/tool calling/MCP e limites de custo.
- Métricas de sucesso e duração do período de validação.
- Política de aprovação humana, alertas e eventual execução futura.

### Propostas ainda não aprovadas formalmente

Nome provisório GII; os módulos nomeados; Python + DuckDB/Parquet + Streamlit + IA com ferramentas; EODHD como primeira API paga a testar; modelo híbrido de IA para pesquisa e revisão com cálculo determinístico.

## Estrutura de pastas do projeto

Tudo dentro da pasta do programa, de forma previsível (detalhada na especificação de implementação):

```
gii/
  docs/  configs/  src/gii/  tests/
  dados/ (brutos, normalizados)  resultados/ (boletins, backtests, teses)  logs/
```

---

# Parte IV. Apêndices

## A. Referências de produtos e sistemas institucionais

| Referência | Inspiração específica | Observação |
|---|---|---|
| Bloomberg Terminal / ASKB AI | Agentes, BQL, dados globais, pesquisa, atribuição de fontes | Institucional, caro |
| LSEG Workspace / AI Search / Deep Research | Cruzamento de macro, preços, documentos, estimativas, Reuters e pesquisa | Institucional |
| AlphaSense | Pesquisa documental, tendências, transcrições, notícias, monitoramento, agentes | Profissional |
| BlackRock Aladdin / Aladdin Risk | Fatores de risco, carteiras, estresse, cenários, multiativos | Institucional |
| Koyfin / Kai | Dashboards, macro, ações, ETFs, screeners, IA | Boa referência de interface para indivíduo; nível gratuito e planos pagos |
| Unusual Whales | Fluxos de opções, dark pools, gamma exposure, negociações anormais, MCP/API | Complemento de capital/derivativos EUA; sinais não provam intenção; painel em torno de US$ 50/mês, com API/licenças próprias |
| Quiver Quantitative | 13F, insiders, contratos governamentais, lobbying, dados alternativos | Complemento americano; API em torno de US$ 30 e US$ 75/mês para conjuntos distintos |
| Bridgewater / AIA Labs | Investidor artificial, raciocínio macro, investigação de hipóteses, memória documental | Sistema interno; detalhes proprietários não públicos |
| Two Sigma | Pesquisa sistemática, dados em escala, engenharia de features, validação quantitativa | Sistema interno; métodos proprietários |

**Bridgewater, o ponto conceitual mais importante.** Uma apresentação técnica pública de 2026 descreveu o **Vault**, infraestrutura que indexa cerca de 100 milhões de documentos de 135 fontes externas e registros internos por conceito, país, mercado e período. Inspiração: permitir investigação **temporalmente contextualizada**, não só resumos de notícias atuais. Não presumir acesso aos modelos proprietários nem tratar afirmações de desempenho como validação independente.

**Two Sigma.** Ciência de dados, descoberta de sinais, engenharia de variáveis, dados estruturados e não estruturados e validação científica, sem alegar conhecer os algoritmos internos.

**Conclusão comercial (Proposta):** existem produtos com partes da solução e sistemas proprietários próximos do conceito, mas **não foi identificado um produto barato, único, comprovadamente completo e autônomo** com todas as funções desejadas. Estratégia: integrar ferramentas e fontes existentes e desenvolver recursos próprios gradualmente. Preços e funcionalidades mudam; Bloomberg, LSEG e Aladdin têm custo negociado.

## B. Referências consolidadas

> **Nota de verificação (da v3).** Os links marcados com † foram consultados em 30/12/2026 por busca na web. Os links marcados com ‡ **não foram reverificados** e devem ser conferidos antes de uso. Resultados de artigos pertencem às amostras e países desses estudos e **não são expectativa de desempenho do GII**. URLs não equivalem a endosso nem a confirmação de que preços e funcionalidades permanecerão iguais.

### B.1 Dados de mercado e fornecedores

- EODHD: <https://eodhd.com/> · [documentação](https://eodhd.com/financial-apis/quick-start-with-our-financial-data-apis)
- FMP: <https://site.financialmodelingprep.com/> · [documentação](https://site.financialmodelingprep.com/developer/docs)
- Massive: <https://massive.com/> · [documentação](https://massive.com/docs/rest/quickstart)
- FactSet APIs: <https://developer.factset.com/api-catalog>
- Bloomberg Data: <https://professional.bloomberg.com/products/data/enterprise-catalog/real-time-data-feed/>
- Planos e limites consultados em 30/12/2026: [FMP](https://site.financialmodelingprep.com/pricing-plans) · [EODHD](https://eodhd.com/help/plans) · [Finnhub](https://finnhub.io/pricing-stock-api-market-data) · [comparativo de limites gratuitos](https://pythonandfinancehub.com/free-stock-api-limits/) · [Tesouro Transparente](https://www.tesourotransparente.gov.br/ckan/dataset/taxas-dos-titulos-ofertados-pelo-tesouro-direto)
- Não verificados por URL nesta rodada: termos de brapi.dev, Massive, Alpaca, Tiingo e do repositório comunitário da B3. Conferir nos sites dos fornecedores.

### B.2 Macro e dados oficiais

- World Bank API: <https://datahelpdesk.worldbank.org/knowledgebase/articles/889392-about-the-indicators-api-documentation>
- IMF API: <https://data.imf.org/en/Resource-Pages/IMF-API>
- FRED API: <https://fred.stlouisfed.org/docs/api/fred/api_key.html> · [vintagedates](https://fred.stlouisfed.org/docs/api/fred/series_vintagedates.html) † · [real-time](https://fred.stlouisfed.org/docs/api/fred/realtime_period.html) †
- BIS API: <https://stats.bis.org/api-doc/v2/bis-stats-api-latest.yaml> · Portal: <https://data.bis.org/>
- Eurostat API: <https://ec.europa.eu/eurostat/web/user-guides/data-browser/api-data-access/api-introduction>
- OECD Data Explorer: <https://data-explorer.oecd.org/>
- BCB Expectativas: <https://dadosabertos.bcb.gov.br/dataset/expectativas-mercado> †
- ANBIMA ETTJ: <https://www.anbima.com.br/informacoes/est-termo/CZ.asp> †
- CVM: [DFP](https://dados.cvm.gov.br/dataset/cia_aberta-doc-dfp) † · [ITR](https://dados.cvm.gov.br/dataset/cia_aberta-doc-itr) † · [Informe Diário](https://dados.cvm.gov.br/dataset/fi-doc-inf_diario) † · [CDA](https://dados.cvm.gov.br/dataset/fi-doc-cda) †
- NEFIN: [fatores de risco](https://nefin.com.br/data/risk-factors/) † · [catálogo](https://nefin.com.br/) †
- B3 cotações históricas (**consultar termos; coleta automatizada vedada**): <https://www.b3.com.br/pt_br/market-data-e-indices/servicos-de-dados/market-data/historico/mercado-a-vista/cotacoes-historicas/> †
- SEC: [APIs EDGAR](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) † · [Acesso ao EDGAR](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data) † · [Form 13F](https://www.sec.gov/about/forms/form13f.pdf) † · [FAQ 13F](https://www.sec.gov/rules-regulations/staff-guidance/frequently-asked-questions-about-form-13f) † · [13F data sets](https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets)

### B.3 Fluxos e posicionamento

- CFTC COT: <https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm> † · [guia](https://publicreporting.cftc.gov/stories/s/User-s-Guide/p2fg-u73y/) †
- ICI: <https://www.ici.org/research/stats/etf_flows> † · [fluxos semanais](https://www.ici.org/topics/weekly-estimated-flow-reports)
- FINRA: [short-sale volume](https://www.finra.org/finra-data/browse-catalog/short-sale-volume) † · [short interest](https://www.finra.org/index.php/finra-data/browse-catalog/equity-short-interest)
- Federal Reserve Z.1: <https://www.federalreserve.gov/releases/z1/default.htm>
- Cboe: <https://www.cboe.com/markets/us/options/market-statistics/daily/>

### B.4 Macro, juros, condições financeiras e incerteza

- [ACM, prêmio de prazo (NY Fed)](https://www.newyorkfed.org/research/data_indicators/term-premia-tabs) † · [Cleveland Fed](https://www.clevelandfed.org/indicators-and-data/inflation-expectations) † · [r* do NY Fed](https://www.newyorkfed.org/research/policy/rstar) † · [Hamilton](https://www.nber.org/papers/w23429) †
- [NY Fed Staff Nowcast](https://libertystreeteconomics.newyorkfed.org/2023/09/reintroducing-the-new-york-fed-staff-nowcast/) † · [modelo por componentes](https://www.newyorkfed.org/research/staff_reports/sr1152) †
- [DynamicFactorMQ](https://www.statsmodels.org/stable/generated/statsmodels.tsa.statespace.dynamic_factor_mq.DynamicFactorMQ.html) † · [Giannone, Reichlin e Small (BCE)](https://www.ecb.europa.eu/pub/pdf/scpwps/ecbwp633.pdf) ‡
- [NFCI](https://www.chicagofed.org/research/data/nfci/about) † · [FCI-G](https://www.federalreserve.gov/econres/notes/feds-notes/a-new-index-to-measure-us-financial-conditions-20230630.html) † · [EPU](http://www.policyuncertainty.com/methodology.html) † · [GPR](https://www.matteoiacoviello.com/gpr.htm) † · [AI-GPR](https://www.matteoiacoviello.com/ai_gpr.html) †

### B.5 Econometria, ML e validação

- [Plagborg-Møller e Wolf](https://www.econometricsociety.org/publications/econometrica/2021/03/01/local-projections-and-vars-estimate-same-impulse-responses) † · [Giannone, Lenza e Primiceri](https://www.nber.org/papers/w18467) † · [pacote BVAR](https://github.com/nk027/bvar) † · [Double ML](https://arxiv.org/abs/1608.00060) † · [Diebold–Yilmaz](https://metricgate.com/docs/diebold-yilmaz-connectedness-spillover/) † · [Jordà](https://www.aeaweb.org/articles?id=10.1257/0002828053828518) ‡
- [IPCA](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2983919) † · [autoencoder](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3335536) † · [Virtue of Complexity](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3984925) † · [Gu, Kelly e Xiu](https://academic.oup.com/rfs/article/33/5/2223/5758276) ‡
- [Barroso e Santa-Clara](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2041429) † · [Novy-Marx e Velikov](https://www.nber.org/papers/w20721) † · [Hou, Xue e Zhang](https://www.jstor.org/stable/pdf/48574457.pdf) † · [Harvey, Liu e Zhu](https://www.nber.org/papers/w20592) †
- [DSR 2014](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2460551) † · [DSR unificado](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7198158) † · [Model Confidence Set](https://www.jstor.org/stable/41057463) † · [Giacomini e White](https://www.jstor.org/stable/4123083) † · [CPCV](https://python.financial/concepts/combinatorial-purged-cross-validation/) † · [purgedcv](https://github.com/landtml/purgedcv) †
- [LightGBM](https://lightgbm.readthedocs.io/en/stable/Parameters.html) ‡ · [Gibbs e Candès](https://arxiv.org/abs/2106.00170) ‡ · [Boyd e coautores](https://arxiv.org/abs/1705.00109) ‡ · [Cvxportfolio](https://www.cvxportfolio.com/en/stable/) ‡ · [Microsoft Qlib](https://github.com/microsoft/qlib) ‡
- [DuckDB ASOF JOIN](https://duckdb.org/docs/2.0/guides/sql_features/asof_join) †
- [Chronos-2](https://huggingface.co/amazon/chronos-2) † · [Chronos-3](https://www.amazon.science/blog/introducing-chronos-3-steering-forecasts-with-natural-language) †

### B.6 Look-ahead em LLMs

- [Liang](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=6772819) † · [Look-Ahead-Bench](https://arxiv.org/abs/2601.13770) † · [Merchant e Levy](https://arxiv.org/abs/2512.06607) † · [FinCAD](https://aclanthology.org/2026.emnlp-main.510/) †

### B.7 Micro, valuation e temas

- [De Loecker, Eeckhout e Unger](https://www.janeeckhout.com/wp-content/uploads/26.pdf) † · [Acemoglu et al.](https://www.econometricsociety.org/publications/econometrica/2012/09/01/network-origins-aggregate-fluctuations) † · [Damodaran, ERP histórico](https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/histimpl.html) †
- [IEA: Energy and AI](https://www.iea.org/reports/energy-and-ai/) ‡ · [IEA: Energy and AI Observatory](https://www.iea.org/data-and-statistics/data-tools/energy-and-ai-observatory) ‡

### B.8 Produtos e referências institucionais

- Bloomberg: [ASKB AI](https://professional.bloomberg.com/products/bloomberg-terminal/ai/askb/) · [Intelligence](https://professional.bloomberg.com/products/bloomberg-terminal/research/bloomberg-intelligence/)
- LSEG: [Workspace AI](https://www.lseg.com/en/data-analytics/products/workspace/workspace-ai-capabilities) · [Deep Research](https://www.lseg.com/en/data-analytics/products/workspace/updates/lseg-introduces-deep-research-agent-in-workspace)
- [AlphaSense](https://www.alpha-sense.com/) · [Koyfin](https://www.koyfin.com/) · [Unusual Whales](https://unusualwhales.com/) · [Quiver API](https://api.quiverquant.com/) · [BlackRock Aladdin Risk](https://www.blackrock.com/aladdin/platforms/products/aladdin-risk) · [Two Sigma](https://www.twosigma.com/)
- [Bridgewater AIA/Vault (apresentação)](https://ai.engineer/talks/CLve4Nx_RwI-bridgewater-turned-100-million-documents-into-edge)

## C. Inconsistências da v3 e como foram resolvidas

| # | Inconsistência ou lacuna na v3 | Resolução |
|---|---|---|
| 1 | **Três roteiros** concorrentes (seções 20, 31, 40); a 40 omitia triagem por estratégia, investigação por IA, carteira e interface | Um **roteiro único** (Parte III) |
| 2 | **Dois resumos** (24 e 42) e **três listas de referências** (23, 32, 41) | Um resumo (Apêndice E) e uma lista consolidada (Apêndice B) |
| 3 | **Correções espalhadas**: a seção 33 corrigia as 30 e 31, mas o texto antigo permanecia | Correções incorporadas no texto |
| 4 | **PostgreSQL (seção 17) vs DuckDB (seção 30)** | DuckDB + Parquet como padrão; PostgreSQL só com concorrência ou carga que justifique |
| 5 | **10 agentes (seção 12) vs 2 papéis (seção 29)** | Dois papéis com IA; o restante são módulos determinísticos |
| 6 | **Preços do Brasil sem fonte** após a vedação da B3 | Decisão bloqueante nº 1; fonte provisória na seção 1.1.1 (V0.3) |
| 7 | **yfinance** sugerido sem a regra de termos de uso aplicada a ele | Somente exploração manual, fora de rotinas |
| 8 | **Surpresa macro** depende de consenso histórico não gratuito | Decisão bloqueante nº 4 e ressalva no experimento |
| 9 | **Fluxo por ETF setorial** sem fonte | Decisão bloqueante nº 5 |
| 10 | **Carteira do usuário** sem formato de entrada | Decisão bloqueante nº 6; CSV proposto |
| 11 | **Poder estatístico** do experimento não discutido | Nota na seção 5.2 |
| 12 | **Radar de small caps e Divergence Engine** sem caminho de validação | Radar entra na etapa 6 com validação própria; divergência é gatilho de investigação |
| 13 | **Decisões em aberto no fim do documento** | Promovidas a pré-requisitos na Parte III |
| 14 | **Numeração e níveis de título irregulares** | Estrutura única em partes e camadas |
| 15 | **Fontes gratuitas só listadas, sem avaliação de licença e limites** | Mosaico na seção 1.1.1; decisões 1, 4 e 5 atualizadas (V0.3) |

## D. Mapeamento das seções antigas para as novas

| Seções da v3 | Novo lugar |
|---|---|
| 1, 3 | Parte I (1, 2, 3, 4) |
| 2, 22, 33.1, 33.3, 33.4, 36.4 | Camada 0 |
| 4, 5, 17, 23, 30, 33.2, 37 | Camada 1 |
| 6, 8, 26, 27, 34, 35, 38, 39 | Camada 2 |
| 7, 10.3, 25 | Camada 3 |
| 9, 12, 29 | Camada 4 |
| 11, 28, 31, 36 | Camada 5 |
| 10, 10.1, 10.2, 13 | Camada 6 (10.1 também na Camada 2.7) |
| 15, 19, 31 (boletim) | Camada 7 |
| 14 | Camada 8 |
| 16 | Apêndice A |
| 20, 31 (roteiro), 40 | Roteiro único (Parte III) |
| 21 | Decisões bloqueantes e pontos em aberto (Parte III) |
| 24, 42 | Apêndice E |
| 23, 32, 41 | Apêndice B |

## E. Resumo para retomada rápida

- **O que é:** o GII é um laboratório de **divergências testáveis** entre economia real, preço e fluxo, com uma camada de produto (boletim, painéis, carteira) que só mostra o que passou pelo laboratório.
- **Prioridade geográfica:** EUA e Brasil, com visão global.
- **Quem faz o quê:** fontes entregam dados, Python calcula, a IA extrai fatos com fonte e formula hipóteses e contrapontos, o investidor decide. Sem ordens automáticas.
- **Maior ganho possível agora:** reconstruir *o que se sabia em cada data*. No Brasil isso depende de snapshots que **ainda precisam começar** (CVM, ANBIMA, Focus, Informe Diário, Tesouro).
- **Fontes gratuitas (V0.3):** mosaico por função (1.1.1). Lacunas assumidas: histórico longo e ajustado da B3, consenso macro histórico e fluxo por ETF setorial.
- **LLM:** extrator com fonte, nunca fonte de sinal em teste histórico.
- **B3:** não coletar automaticamente sem autorização. NEFIN e CVM são os pontos de partida brasileiros; a fonte de preços do Brasil segue provisória.
- **Promoção de sinal:** nenhum sinal é promovido sem controle por fatores NEFIN, custos, CPCV, DSR, t ajustado e número de tentativas registrado antes do teste.
- **Resultado honesto:** "movimento detectado, causa indeterminada" é uma saída válida.
- **Implementação:** a especificação para o Claude Code está em `00_especificacao_implementacao.md` (etapas E0 a E11, cada uma testável).
