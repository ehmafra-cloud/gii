# Métodos do GII

O que cada número é, como foi calculado e até onde dá para confiar nele.

## Medidas dos indicadores

| Coluna | Conta | Limite |
|---|---|---|
| `d3m`, `d12m`, `d5a` | Variação na escala: em % para índice e preço, em pontos para taxa | Meses de base fraca exageram a variação |
| `pct` | Posição de 0 a 100 na própria história. Em índice e preço, é a posição da variação em 12 meses | A história pode ser curta: veja `conf` |
| `z` | Distância da mediana, em desvios robustos, limitada a 8 | Não supõe distribuição normal |
| `m3m`, `m12m` | Variação dividida pelo desvio típico das variações daquela escala | Compara séries diferentes. Acima de 1.5 é forte |
| `esc` | Direção curta, média e longa. `--+` = alta longa que se inverteu | Limite de 0.5 desvio |
| `bits` | Quão rara é uma mudança do tamanho da que houve desde o último pacote. 4 = 1 em 16; 6 = 1 em 64 | Raro não é o mesmo que importante |
| `ciclo` | Distância da tendência, pelo filtro de Hamilton com 24 meses à frente | Só séries mensais longas |
| `vol`, `volpct` | Volatilidade de 63 dias, ao ano, e a posição histórica | Só preços diários |

`_12m` é o acumulado em 12 meses. `_r3m` é o ritmo dos últimos 3 meses, sem sazonalidade, ao ano.

## Previsões

- **Régua:** a regra simples que qualquer modelo precisa vencer. Focus para inflação e juros do Brasil, curva para os juros dos EUA, último valor para dólar, petróleo e juros longos, e metade da média histórica para bolsa.
- **Modelos:** regressão direta com poucos indicadores e modelo conjunto do Brasil, dos EUA e do mundo. Só aparecem se erraram menos que a régua em teste no passado, sem olhar o futuro.
- **Ganho:** quanto o erro diminuiu contra a régua. `sem ganho` = a previsão mostrada é a régua.
- **Faixa (p10 a p90):** sai do tamanho dos erros já cometidos. Deve conter o valor real 8 em cada 10 vezes. Em choque, contém bem menos.
- **`hist`:** `mercado` e `vintages` são testes honestos; `pseudo` usa números já revisados e é otimista.

## Cenários

- Partição: cinco situações que somam 100%, para os próximos 12 meses. `historia` é a frequência no passado, `modelo` é a parcela de 5.000 trajetórias simuladas e `usada` é a média das duas.
- Eventos: cada um tem a sua chance, e podem acontecer juntos.
- "E se": efeito médio do choque sobre as outras variáveis, segundo relações do passado. Não prova causa.
- Efeito dos cenários (`imp_`): média de duas contas, a reação histórica às variáveis e o que houve em trimestres parecidos. `inconclusivo` quer dizer que elas discordam no sinal: não escolha um lado.
- Se você discordar das probabilidades, use `gii_cenarios` com as suas. Sem o servidor, a tabela refeita vem no pacote seguinte, no arquivo 07.
- Épocas parecidas: poucos casos. Olhe a dispersão, e não só a mediana.

## Diagnósticos (`m` com número)

Contas por regra: difusão da atividade, alarme de recessão, ritmo e tendência da inflação, ancoragem das expectativas, juro real contra o neutro, regra de Taylor, impulso de crédito, condições financeiras, estresse, dívida, conta externa, câmbio real, ciclo mundial e China. Cada uma é um ponto de vista, e elas podem discordar. PIB em tempo real: estimativa do trimestre corrente por um fator comum a várias séries mensais, com o que cada dado novo mudou.

## Mercados

- **Regime:** votos de três métodos. 0 calmo, 1 atenção, 2 estresse provável, 3 estresse firme.
- **Perda possível (VaR):** perda que só é superada em 5% ou 1% dos casos. A perda média além dela é maior.
- **Absorção:** quanto do movimento de tudo vem de poucos fatores. Alta = diversificar protege menos.
- Ações dos EUA vêm do BDR negociado na B3, corrigido pelo dólar: são aproximações.

## Renda fixa

- **Folga:** quantos pontos a taxa pode subir em 12 meses antes de o título perder do Tesouro Selic.
- **Curva parada:** ganho em 12 meses se as taxas não mudarem.
- Quem leva o título até o vencimento recebe a taxa contratada. Quem vende antes pode perder.

## Estratégias

- **Nota:** chance de a ideia ser real, e não sorte. Junta os estudos publicados (L), o teste nos dados do GII depois de custos (T) e o resultado ao vivo (V). A a partir de 95%, B de 75%, C de 35%, D de 10%, X abaixo disso.
- "Real" quer dizer um prêmio pequeno e persistente. Mesmo uma estratégia boa vence a referência em um ano só cerca de 2 em cada 3 vezes.
- **Taxa de base:** em quantos por cento das vezes o grupo escolhido venceu a mediana. Em geral pouco acima de 50%. Diga isso ao usuário.
- `excesso` das estratégias de ações: acima da média do mesmo universo. Das estratégias entre classes: o que sobra depois de descontar a mesma dose de risco da referência.
- Nas ações dos EUA, a nota vem só da literatura.
- Com menos de 10 anos de dados locais, o teste aparece, mas não entra na nota.
