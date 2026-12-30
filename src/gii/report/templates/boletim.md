# Boletim GII {{ b.week }}

Semana de {{ b.first_day }} a {{ b.last_day }}. Mostra só o que o GII sabia até {{ b.cutoff }}, horário de São Paulo.

## Resumo

| Indicador | Valor | Unidade | Período | Variação na semana |
|---|---|---|---|---|
{% for i in b.indicators %}
| {{ i.label|celula }} | {{ i.text }} | {{ i.unit|celula }} | {{ i.period }} | {{ i.change|celula }} |
{% endfor %}

A variação compara com o que o GII sabia no corte da semana anterior.

## Números revisados na semana

{% if not b.has_previous %}
Sem comparação: é a primeira semana com dados.
{% elif not b.revisions %}
Nenhum número já conhecido mudou nesta semana.
{% else %}
| Série | Período | Antes | Depois | Unidade |
|---|---|---|---|---|
{% for r in b.revisions %}
| {{ r.name|celula }} | {{ r.period }} | {{ r.old }} | {{ r.new }} | {{ r.unit|celula }} |
{% endfor %}
{% if b.more_revisions %}

E mais {{ b.more_revisions }} revisão(ões), que podem ser vistas no Explorador.
{% endif %}
{% endif %}

## Saúde dos dados

| Fonte | Última verificação | Situação |
|---|---|---|
{% for h in b.health %}
| {{ h.name|celula }} | {{ h.last_check }} | {{ h.status|celula }} |
{% endfor %}

{% if b.lost %}
Semanas perdidas, sem nenhuma verificação: {{ b.lost|join(', ') }}.
{% else %}
Nenhuma semana perdida.
{% endif %}

## Fontes e limites

{% for a in b.attributions %}
- {{ a }}
{% endfor %}

- O GII só conhece o que capturou. Uma mudança feita e desfeita entre duas capturas não aparece.
- "Sem dado" quer dizer que o GII não tinha o número no corte, e não que ele não existia.
- O IPCA em 12 meses é calculado pelo GII, compondo as 12 variações mensais.
- Este boletim não recomenda compra ou venda e não atribui causa a nenhuma variação.
