# DECISÕES

Escrito por pessoas. O programa nunca grava aqui. Quem implementa propõe; o usuário decide.

| Data | Etapa | Decisão ou dúvida | Estado |
|---|---|---|---|
| 2026-12-31 | 2.0.1 | Ações com código BDI 05 a 08 e 58 (recuperação, sanção, outras) ficam na história. Fora dela, as piores quedas sumiam e todo teste parecia melhor | feita |
| 2026-12-31 | 2.0.1 | ETF com código BDI 02 entre agosto e dezembro de 2019 é ETF. Sem isso, a bolsa tinha um buraco de quatro meses e o modelo conjunto não rodava | feita |
| 2026-12-31 | 2.0.1 | Par entre BDR e ação dos EUA: além da fração do Anexo A, vale paridade quase constante por 120 pregões, e uma lista de códigos que não lembram o dos EUA. O preço sempre confirma | feita |
| 2026-12-31 | 2.0.1 | Fundo imobiliário: informe do CNPJ com mais cotistas, cota entre 0,1 e 10 vezes o preço, e rendimento pela média dos meses válidos. O informe da CVM traz ISIN emprestado, escala errada e rendimento negativo | feita |
| 2026-12-31 | 2.0.1 | Captação de fundos ignora dia com menos da metade do patrimônio normal: feriado e dia incompleto geravam percentuais absurdos | feita |
| 2026-12-31 | 2.0.1 | Década do SGS anterior ao começo da série responde 404: conta como "ainda não publicado", e não como falha | feita |
| 2026-12-31 | 2.0 C | Arquivo da B3 com linha de largura diferente é consertado, e não recusado: o de 2026 traz um nome com `Â` em dois bytes | feita |
| 2026-12-31 | 2.0 C | Dividendo extraordinário: a queda do preço vira provento, e não quebra nem desdobramento. Sem isso, Guararapes em 12/2025 apareceria como bonificação de 30% | feita |
| 2026-12-31 | 2.0 C | Direito de subscrição e marca antiga de bonificação com preço parado não quebram a série. Bonificação de tamanho incomum vale pela quantidade oficial de ações, se o preço concorda | feita |
| 2026-12-31 | 2.0 C | Bolsa do Brasil = BOVA11, com o fator de mercado do NEFIN antes de 2008, e não um índice próprio: é mais perto do Ibovespa e inclui proventos | feita |
| 2026-12-31 | 2.0 C | Títulos públicos como classe de ativo saem das taxas do Tesouro Direto: os ETFs de renda fixa não vêm no arquivo da B3 | feita |
| 2026-12-31 | 2.0 C | Estratégias entre classes: o excesso desconta a dose de risco (beta) da referência. Sem isso, passar tempo fora da bolsa pareceria habilidade | feita |
| 2026-12-31 | 2.0 C | Estratégia sem variante não recebe a nota máxima do teste local: não dá para ver se é robusta | feita |
| 2026-12-31 | 2.0 C | E20, E22, E23, E24 e E36 ficam só com a nota da literatura: faltam dados gratuitos ou a regra exige venda a descoberto | feita |
| 2026-12-31 | 2.0 C | `configs/custos.yaml` foi preenchido com regras gerais de terceiros. LCI e LCA ficaram de fora, porque as fontes divergem | feita |
| 2026-12-31 | 2.0 C | Ação dos EUA ou do Brasil sem ligação segura com o balanço continua nas estratégias de preço e recebe o alerta `sem balanço ligado` | feita |
| 2026-12-31 | 2.0 D | Ações dos EUA: a nota vem só da literatura. O Stooq não traz quem saiu da bolsa, e o teste local pareceria melhor do que é | feita |
| 2026-12-31 | 2.0 D | A extensão do Claude é gerada na hora, com o caminho deste computador. Ela só aponta para o GII instalado | feita |
| 2026-12-31 | 2.0 D | `gii evidence run` não existe: o teste das estratégias leva segundos e roda em todo pacote | feita |
| 2026-12-31 | 2.0 D | `gii_atualizar` roda `gii run` em outro processo, só quando o usuário pede na conversa | feita |
| 2026-12-31 | 2.0 D | `gii_ficha` traz as medidas e as listas do papel. Os 8 trimestres de receita e lucro ficaram de fora desta versão | aberta |
| 2026-12-31 | 2.0 D | `atualizar_programa.bat`: baixa a versão nova com um duplo clique, para quem usa a pasta do repositório | feita |
| 2026-12-31 | 2.0 C e D | Um PR só para as duas entregas | feita |
| 2026-12-31 | 2.0 B | PIB em tempo real em duas etapas (componentes principais e Kalman), e não `DynamicFactorMQ`: erro 4% maior no teste sintético da especificação e centenas de vezes mais rápido, o que permite refazer a previsão em 180 meses do passado a cada pacote | feita |
| 2026-12-31 | 2.0 B | As trajetórias do modelo conjunto são deslocadas para o centro das previsões do GII (Focus, curva e modelos). A forma e as correlações não mudam. Sem isso, o modelo sozinho levava a Selic a 16% quando a pesquisa dizia 12,75% | feita |
| 2026-12-31 | 2.0 B | Probabilidade usada = média simples entre história e modelo. O ajuste do peso pelo acerto passado espera o livro de previsões ter casos vencidos | feita |
| 2026-12-31 | 2.0 B | Nível 1 do pacote com até 30 mil tokens estimados, e não 25 mil: a conta de tokens é muito conservadora em tabela, e o limite cortava os diagnósticos | feita |
| 2026-12-31 | 2.0 B | Efeito dos cenários: a segunda conta usa os trimestres do passado que caíram na mesma situação, e não as 12 épocas parecidas, que dariam 2 ou 3 casos por célula | feita |
| 2026-12-31 | 2.0 B | Recessão nos EUA (M04): o alvo é o alarme de Sahm, porque a lista oficial de recessões só vem na planilha do Fed de Nova York | feita |
| 2026-12-31 | 2.0 B | Ficaram de fora, por exigirem fonte bloqueada ou por terem pouco retorno: M07 (atividade semanal), M17 (demanda ou oferta), séries de Cleveland, NFCI e volatilidade estocástica | feita |
| 2026-12-31 | 2.0 Todas | A especificação 2.0 (`docs/02`) passa a valer. As decisões da 0.2.0 abaixo seguem só onde o código continua | aprovada |
| 2026-12-31 | 2.0 A | `pct` e `z` mantêm o mesmo nome também nas séries com tendência, em que são calculados sobre a variação de 12 meses; o painel diz isso na coluna da escala | feita |
| 2026-12-31 | 2.0 A | Fontes deixadas de fora: Fed de Chicago (os termos proíbem software), BCE (mostrou verificação de robô), Cboe, JKP, Ipeadata, resultado do Tesouro (RTN), PED, Feds de Atlanta, Cleveland e São Francisco e a pesquisa SPF. Motivo de cada uma em `configs/fontes.yaml` | feita |
| 2026-12-31 | 2.0 A | BEA: o arquivo de dados abertos é público, mas o `robots.txt` do site pede que robôs não o leiam. O GII baixa dois arquivos por mês, só depois do aceite do usuário | feita |
| 2026-12-31 | 2.0 A | Um aceite único para o grupo de fontes abertas, com as respostas: automação sim, guarda permanente, uso em modelos sim. Fonte com regra própria continua com aceite individual | feita |
| 2026-12-31 | 2.0 A | A resposta da IA também é procurada na pasta Downloads, só pelo nome exato `GII_AAAAMMDD_HHMM*.md`, `.json` ou `.txt` | feita |
| 2026-12-31 | 2.0 A | Servidor local com a ferramenta `gii_atualizar`, que a especificação não lista: o usuário não precisa abrir o GII | feita na entrega D |
| 2026-12-31 | 2.0 A | A tabela de contas da CVM fica no código (`sources/companies.py`), e não em `configs/` | feita |
| 2026-12-31 | 2.0 A | Balanços: a captura começa dois anos antes do arquivo de preços mais antigo; sem preços, quatro anos atrás | feita |
| 2026-12-31 | 2.0 A | Séries antigas do SGS são pedidas de novo a cada trimestre, para pegar revisões | feita |
| 2026-12-31 | 2.0 A | Pacotes antigos são reduzidos aos 12 mais recentes. Os livros de previsões e de respostas nunca são cortados | feita |
| 2026-12-31 | 2.0 A | Fonte sem chave não tem cota: o controle de cota mensal saiu | feita |
| 2026-12-31 | 2.0 A | Teste em tempo simulado: 180 meses, com as datas sempre no dia do mês do pacote | feita |
| 2026-12-30 | Todas | Seguir a especificação 1.2, com duas fases e ponto de decisão depois da E7 | aprovada |
| 2026-12-30 | E9 | Testar o primeiro sinal com os fatores do NEFIN, sem fonte paga | aprovada |
| | E9 | Regra de aprovação: `rigida` ou `moderada` | aberta, decidir antes de registrar o experimento |
| | E9 | Premissas de custo do A0: 0,20% por lado, troca de 40% por mês, aluguel de 2% ao ano | aberta |
| | E5 | A brapi permite guardar os dados? | sem efeito enquanto a E5 estiver em espera |
| | E5 | Base de ajuste do preço da brapi | sem efeito enquanto a E5 estiver em espera |
| 2026-12-30 | E0 | O repositório fica **público**, embora a seção 13.5 recomende privado | aprovada |
| 2026-12-30 | E0 | Diagnóstico em `core/diagnostics.py`, arquivo que a seção 4 não lista: a linha de comando e a tela usam o mesmo código | proposta |
| 2026-12-30 | E0 | `trace_panel` e `time_travel_bar` (7.2) ficam para as etapas que criam os dados que eles mostram, E1 e E3 | `trace_panel` feito na E1 |
| 2026-12-30 | E0 | `.streamlit/config.toml`: cores de alerta, erro e informação; sem o pedido de e-mail da primeira abertura, que travaria o `iniciar_gii.bat`; sem o botão "Deploy", que publica o app na internet | proposta |
| 2026-12-30 | E0 | A limpeza de 90 dias apaga só os logs do GII. Arquivos `diagnostico_*.md` ficam, e gerar de novo no mesmo dia substitui o do dia | proposta |
| 2026-12-30 | E0 | Linha com nome não reconhecido no `.env` gera aviso sem mostrar o conteúdo, que pode ser uma chave colada no lugar errado | proposta |
| 2026-12-30 | E1 | Séries 1, 11 e 24363 do SGS conferidas em dadosabertos.bcb.gov.br. As páginas das séries 12 (CDI), 433 (IPCA) e 189 (IGP-M) não foram localizadas: seguem `conferido: false`. Na E3, várias fontes de terceiros confirmaram nome e unidade, mas não a página oficial; o Explorador avisa | aberta |
| 2026-12-30 | E1 | Campos do Focus (`Indicador`, `Data`, `DataReferencia`, `Mediana`, `baseCalculo`) confirmados pelo teste `live` do usuário | resolvida |
| 2026-12-30 | E1 | "Falhas seguidas" conta execuções com ao menos uma falha na fonte, não tentativas | proposta |
| 2026-12-30 | E1 | Se a fonte pedir espera maior que 5 minutos (`Retry-After`), o recurso falha e volta na próxima atualização | proposta |
| 2026-12-30 | E1 | `gii fetch` usa a mesma trava do `gii update`, para dois processos não gravarem o mesmo recurso | proposta |
| 2026-12-30 | E1 | O aceite no comando pede para digitar SIM, porque a confirmação padrão do Typer só entende inglês | proposta |
| 2026-12-30 | E0 e E1 | Merge na `main` antes do CI, que ficou parado na fila do GitHub. Os testes passaram no Linux e no Windows do usuário | aprovada como exceção |
| 2026-12-30 | E2 | Captura, backup, restauração e expurgo usam a mesma trava e aparecem em `execucoes.jsonl`. Código comum em `data/runs.py`, arquivo que a seção 4 não lista | proposta |
| 2026-12-30 | E2 | O backup também para se um registro foi alterado ou sumiu, e não só se ficou menor | proposta |
| 2026-12-30 | E2 | Falha no backup automático marca a atualização como "com falhas", sem desfazer a captura | proposta |
| 2026-12-30 | E2 | `gii restore` junta os registros do backup com os que já existem aqui, para nenhum aceite se perder | proposta |
| 2026-12-30 | E2 | O expurgo só vale para fonte aceita com "Só enquanto a licença durar" e encerra o aceite: a fonte volta a Pendente, senão seria baixada de novo no dia seguinte | proposta |
| 2026-12-30 | E2 | Backup em `C:\Backup_GII`, no mesmo disco do GII. Não protege contra defeito ou perda do disco; sugerida uma cópia mensal em pen drive | aprovada |
| 2026-12-30 | E2 | Atualização automática **desligada** por enquanto: o usuário clica em Atualizar agora | aprovada |
| 2026-12-30 | E2 | Caminhos passam por `real_path()`: no Windows, `resolve()` pode devolver o prefixo `\\?\` durante uma gravação simultânea | resolvida |
| 2026-12-30 | E2 | CDA: "últimos três meses" são os três já encerrados, porque o mês em curso não existe na fonte | proposta |
| 2026-12-30 | E2 | Merge na `main` antes do CI, com os testes verdes no Linux e no Windows do usuário | aprovada como exceção |
| 2026-12-30 | E3 | Colunas do Tesouro conferidas no documento oficial `Taxa.pdf` do Tesouro Transparente | resolvida |
| 2026-12-30 | E3 | Focus com `IndicadorDetalhe`: a série vira `bcb_focus:<indicador>:<detalhe>:<ano>:mediana` | proposta |
| 2026-12-30 | E3 | `periodo_ausente` compara com o que o banco já conhece no intervalo pedido e avisa cada ausência uma vez só, resumida por série | proposta |
| 2026-12-30 | E3 | `salto`: variação maior que 8 desvios-padrão dos 250 valores anteriores da série. Exige 250 valores, e série que ficou constante não gera aviso | proposta |
| 2026-12-30 | E3 | Banco ilegível ou de outra versão é refeito sozinho, com registro no log, porque é derivado | proposta |
| 2026-12-30 | E3 | `asof_prices` fica para a E5, junto com os preços. As tabelas já existem | proposta |
| 2026-12-30 | E3 | Merge na `main` antes do CI, com os testes verdes no Linux e no Windows do usuário | aprovada como exceção |
| 2026-12-30 | E4 | Variação: em % para dólar, IBC-Br e câmbio do Focus; em pontos percentuais para taxas e índices mensais. Se o período mudou, mostra o valor e o período anteriores | proposta |
| 2026-12-30 | E4 | IPCA em 12 meses calculado pelo GII, compondo as 12 variações. Se faltar um mês, "sem dado" | proposta |
| 2026-12-30 | E4 | Tesouro: entre os títulos sem juros semestrais cotados na data-base mais recente, o de vencimento mais perto de 3 e de 10 anos | proposta |
| 2026-12-30 | E4 | "Números revisados" mostra até 30 linhas, dos períodos mais recentes, e diz quantas ficaram de fora | proposta |
| 2026-12-30 | E4 | Se o banco não foi atualizado, o boletim espera a próxima atualização, para não publicar número velho | proposta |
| 2026-12-30 | E4 | Arquivos `report/weeks.py` e `core/text.py`, que a seção 4 não lista: semana ISO e formato dos números, usados em mais de um lugar | proposta |
| 2026-12-30 | E4 | Merge na `main` antes do CI, com os testes verdes no Linux e no Windows do usuário | aprovada como exceção |
| 2026-12-30 | E5 | Nenhum cadastro em fonte de preço. A E5 fica em espera | aprovada |
| 2026-12-30 | E6 | Preço de hoje consultado na hora e descartado; histórico em arquivos da B3 e do Stooq baixados pelo usuário, com link direto no programa. Especificação passa a 1.3, seção 18 | aprovada |
| 2026-12-30 | E6 | Yahoo fora do programa, porque os termos vedam leitura automática. Só um botão que abre a página no navegador | aprovada |
| 2026-12-30 | E6 | A lista da brapi dispensa token segundo a documentação, mas os termos pedem conta para a maioria dos serviços. O usuário lê e responde | aberta |
| 2026-12-30 | E6 | Stooq encerra em 01/01/2027. Depois, o valor atual dos ativos dos EUA é informado pelo usuário | aberta, falta outra fonte |
| 2026-12-30 | E6 | Preço de arquivo com mais de 10 dias não vale como preço do dia: aparece como "sem preço" | proposta |
| 2026-12-30 | E6 | O GII também procura os arquivos na pasta Downloads, só pelos nomes exatos | proposta |
| 2026-12-30 | E6 | Carteira também pode ser preenchida numa tabela na tela, que gera o mesmo CSV | proposta |
| 2026-12-30 | E6 | No boletim, ações, ETFs, FIIs e BDRs só entram com valor informado, para o boletim poder ser refeito igual | proposta |
| 2026-12-30 | E6 | `1.234` no CSV é recusado, com pedido para escrever `1234` ou `1,234` | proposta |
| 2026-12-31 | E7 a E13 | Implementar tudo de uma vez, numa branch só, e testar no fim. Vale sobre "uma etapa por vez" e sobre esperar o ponto de decisão da fase 2 | aprovada pelo usuário |
| 2026-12-31 | E8 | Colunas do NEFIN aceitas em mais de uma grafia (`Rm_minus_Rf`, `rm_minus_rf`, `Rm-Rf`), porque a página não as documenta | aberta, confirmar com o arquivo real |
| 2026-12-31 | E9 | `regra: null` continua no arquivo: escolher rígida ou moderada e aprovar os custos cabe ao usuário | aberta |
| 2026-12-31 | E9 | O experimento rejeita a segunda abertura por família e guarda registro e resultados em `dados/estado/experimentos/`, que entram no backup | proposta |
| 2026-12-31 | E10 | `fund_daily` e `fund_registry` sem PRIMARY KEY: a leitura já garante chave única, e o índice de milhões de linhas pesaria à toa. Medido: 2,7 milhões de linhas em 7 segundos | proposta |
| 2026-12-31 | E10 | Fundo sem indicação de fundo de cotas no cadastro fica como "sem classificação", fora da soma | proposta |
| 2026-12-31 | E11 | BLS pela versão 1.0 da API, sem cadastro: três anos de histórico. `BLS_API_KEY` deixa de ser necessária | proposta |
| 2026-12-31 | E11 | BEA só funciona com chave. Sem ela, fica como "Falta a chave", e o PIB vem do Fed da Filadélfia | proposta |
| 2026-12-31 | E11 | Versão do Fed da Filadélfia vale a partir do dia seguinte ao fim do mês do rótulo: a planilha não informa o dia exato | proposta |
| 2026-12-31 | E12 | O boletim só detecta mudanças no dólar e no juro de 10 anos dos EUA, porque preços de ativos não são guardados | proposta |
| 2026-12-31 | Todas | `gii verify` e `testar_tudo.bat`, fora da especificação: conferem cada etapa com os dados reais | pedido do usuário |
| 2026-12-31 | Todas | Merge da E6 à E13 na `main`, com CI verde | aprovada pelo usuário |
| 2026-12-31 | Instalador | Pedido do usuário, fora da especificação. Python próprio dentro da pasta, em vez de um único arquivo congelado, porque o GII abre outros processos do Python | proposta |
| 2026-12-31 | Instalador | Sem assinatura digital, que é paga: o Windows mostra um aviso na primeira abertura | aberta |
