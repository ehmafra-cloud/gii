# GII: Especificação de implementação

| Campo | Valor |
|---|---|
| **Versão** | 1.4 (31/12/2026). O que mudou está nas seções 17 a 19. **As seções 18 e 19 valem sobre o resto do documento** |
| **Base de conhecimento** | `docs/01_base_conhecimento_V0.3.md` (visão e conceitos). **Onde houver divergência, vale esta especificação** (lista na seção 16) |
| **Destino** | Repositório `ehmafra-cloud/gii`, uma etapa por vez |
| **Idioma** | Interface, documentação, mensagens e logs em **português do Brasil**. Nomes no código em inglês |
| **Ambiente do usuário** | Windows, VS Code, PowerShell ou CMD, Python local |

> **Estado.** O programa ainda não existe. O código de referência deste documento (blocos SQL e Python das seções 5, 9, 10 e 11) foi executado e testado com dados sintéticos em Python 3.12 no Linux. As tabelas da E10 foram apenas criadas. Nenhum dado real foi processado e nada foi testado no Windows. Endereços, tamanhos e termos das fontes vêm de consulta às páginas em 30/12/2026.

---

## 0. Como usar este documento

### 0.1 Para você (usuário)

1. Use o **kit inicial da versão 1.2**. O kit antigo traz a especificação 1.0 e não serve mais.
2. Clone o repositório fora de pasta sincronizada pelo OneDrive (sugestão: `C:\dev\gii`).
3. Extraia **todo** o conteúdo do kit na raiz, inclusive os arquivos que começam com ponto (`.gitignore`, `.gitattributes`, `.env.example`, `.github`, `.streamlit`). Aceite substituir o `README.md`. Faça o commit e envie.
4. Prepare o ambiente (seção 13.1) e rode `rodar_testes.bat`. O kit já deve terminar **verde**, mesmo sem o programa.
5. Peça a etapa E0 com o texto da seção 13.2. Ao fim de cada etapa, siga o roteiro de "Aceite", faça o merge e passe à próxima.

### 0.2 Para quem implementa

- Uma etapa por vez, na ordem. Não adiante trabalho de outra etapa.
- **Copie o código de referência como está.** Ele resolve casos que já falharam em teste. Se precisar mudar, registre o motivo em `docs/DECISOES.md` e mantenha os testes obrigatórios passando.
- Se uma regra parecer ambígua, errada ou impossível, **pare e pergunte**. Não invente uma saída.
- Todo teste listado como obrigatório vira um teste automático com o mesmo caso.

**O que ler em cada etapa.** Sempre: 0.2, 2, 4, 8, 9 e a seção da própria etapa. Além disso:

| Etapa | Ler também |
|---|---|
| E0 | 3, 7 |
| E1 | 5.1 a 5.3, 5.10, 6, 7 |
| E2 | 5.1, 5.9, 5.10, 6, 7 |
| E3 | 5 inteira, 6.1, 6.4, 7 |
| E4 | 5.6, 5.10, 6.2, 6.4, 7 |
| E5 | 5.4 a 5.8, 6, 7 |
| E6 | 5.1, 5.6, 5.7, 5.10, 6.4, 7 |
| E7 | 5.9, 6.2, 6.3, 7 |
| E8 a E13 | 5, 6, 7 e 11 |

---

## 1. Objetivo, fases e escopo

**Objetivo.** Um programa local, de uso pessoal, que captura dados públicos guardando **o que se sabia em cada data**, organiza essa informação num boletim semanal e mostra os riscos da sua carteira. Numa segunda fase, testa sinais de investimento com rigor antes de chamá-los de achado.

| Fase | O que entrega | Etapas | Termina com |
|---|---|---|---|
| **1. Informação e carteira** | Captura diária com backup, viagem no tempo, boletim semanal, preços, carteira e um dossiê para analisar com uma IA | E0 a E7 | Versão `v0.1.0` e um **ponto de decisão**: usar por algumas semanas e só então decidir pela fase 2 |
| **2. Sinais e demais fontes** | Teste do primeiro sinal (A0), fundos e juros do Brasil, dados dos EUA, detecções e teses | E8 a E13 | Versão `v0.2.0` |

**Expectativa realista.** O resultado mais provável do teste de sinal é "não aprovado". O valor do GII está em informação rastreável, carteira transparente e registro honesto de hipóteses. A fase 1 é útil mesmo que nenhum sinal funcione.

**Fora do escopo das duas fases:** execução de ordens, recomendação de compra ou venda, dados pagos, preços intradiários, opções e chamadas a IA de dentro do programa. O dossiê da E7 é um arquivo que **você** leva à IA que quiser.

---

## 2. Regras invioláveis

Violação é defeito, mesmo que os testes passem.

| # | Regra | Como se verifica |
|---|---|---|
| R1 | **Nada do futuro.** Leitura para cálculo, boletim ou carteira só por `data/asof.py`, com `available_at <= known_at`. Única exceção: a função de teste histórico da seção 11.1 | T1, T2, T9 |
| R2 | **Testes sem internet.** A rede fica bloqueada nos testes comuns. Testes com rede têm o marcador `live` e comando próprio (8.3) | CI |
| R3 | **Termos primeiro.** Nada é capturado sem aceite seu que permita guardar, e nada é automático sem aceite que permita automatizar (6.2). Quem implementa **nunca** registra um aceite por você | Testes da E1 |
| R4 | **Todo erro aparece.** Exceção capturada vai para o log com contexto e marca a execução como parcial ou com falha | Testes da E0 e E1 |
| R5 | **Nunca inventar dado.** Não preencher com zero, não interpolar sem marcar, não trocar de fonte em silêncio | Revisão |
| R6 | **Bruto é imutável.** Grava uma vez, nunca sobrescreve. Única exceção: expurgo exigido por licença (5.9) | T6 |
| R7 | **Tudo na pasta do programa.** Única exceção: o backup, na pasta que você escolher no `.env` | Testes da E0 |
| R8 | **Transparência do que foi testado.** O `PROGRESS.md` separa sintético, amostra escrita à mão, amostra real, ao vivo e **não testado** | Revisão |
| R9 | **Programa executável ao fim de cada etapa** | Aceite |
| R10 | **Escopo estrito.** Ideia nova vai para `docs/DECISOES.md` e espera sua resposta | Revisão |
| R11 | **Chave nunca é gravada** em log, metadado, banco, boletim, dossiê, tela ou repositório. Só existe no `.env` | T12 |
| R12 | **Resultado honesto.** "Não aprovado", "causa indeterminada" e "sem dado" aparecem com a mesma dignidade de um acerto | Revisão |
| R13 | **Nada existe só no banco.** Apagar `gii.duckdb` e reconstruir devolve as mesmas respostas | T7 |
| R14 | **O programa não escreve em arquivo do repositório.** `configs/`, `docs/` e código são só leitura durante o uso | T13 |

---

## 3. Tecnologias e versões

As versões mínimas abaixo são as que passaram nos testes desta revisão. O arquivo `requirements.lock` fixa as versões exatas.

| Uso | Pacotes |
|---|---|
| Python | 3.12 |
| Dados | `pandas>=3.1`, `numpy>=2.6`, `duckdb>=2.0`, `pydantic>=2.14`, `pyyaml>=6.0`, `filelock>=4.7`, `exchange-calendars>=4.13`, `tzdata` |
| Rede e linha de comando | `httpx>=0.29`, `tenacity>=9.2`, `typer>=0.34`, `rich>=15`, `python-dotenv>=1.2` |
| Interface e relatórios | `streamlit>=1.52`, `plotly>=7.3`, `jinja2>=3.1` |
| Estatística (fase 2) | `scipy>=1.18`, `statsmodels>=0.15` |
| Testes | `pytest>=9.2`, `pytest-cov>=7.1`, `pytest-socket>=0.8`, `hypothesis>=6.179`, `respx>=0.23`, `ruff>=0.17` |

- `streamlit` abaixo de 1.52 não tem temas claro e escuro separados, e a 1.40 falha nos testes de página.
- Instale sempre com o arquivo de versões: `pip install -e ".[dev]" -c requirements.lock`. O CI faz o mesmo.
- Ao mudar uma dependência: instale sem `-c`, rode os testes e gere de novo pelo **CMD** (não pelo PowerShell, que grava em outra codificação): `.venv\Scripts\python -m pip freeze --exclude-editable > requirements.lock`.

---

## 4. Estrutura de pastas

```
gii/
├─ CLAUDE.md  PROGRESS.md  README.md
├─ pyproject.toml  requirements.lock
├─ .env.example  .gitignore  .gitattributes
├─ iniciar_gii.bat  atualizar_dados.bat  rodar_testes.bat
├─ .streamlit/config.toml            # temas claro e escuro
├─ .github/workflows/ci.yml          # Linux e Windows
├─ configs/                          # o programa SÓ LÊ
│  ├─ fontes.yaml                    # catálogo de fontes
│  ├─ app.yaml                       # preferências gerais
│  └─ experimento.yaml               # definição do experimento A0 (fase 2)
├─ docs/
│  ├─ 00_especificacao_implementacao.md
│  ├─ 01_base_conhecimento_V0.3.md
│  └─ DECISOES.md                    # escrito por pessoas, nunca pelo programa
├─ src/gii/
│  ├─ core/        paths.py  config.py  clock.py  logs.py  redact.py  errors.py
│  ├─ data/        vault.py  state.py  backup.py  schema.sql  db.py  normalize.py  asof.py  quality.py  calendars.py
│  ├─ sources/     base.py  http.py  registry.py  terms.py  runner.py  e um arquivo por fornecedor
│  ├─ calc/        returns.py  exposure.py   (fase 2: a0.py  curve_br.py  funds.py)
│  ├─ portfolio/   loader.py  valuation.py  simulate.py
│  ├─ report/      health.py  bulletin.py  svg.py  dossier.py  templates/
│  ├─ validation/  (fase 2) history.py  registry.py  stats.py  gates.py  decision.py  tracking.py
│  ├─ detect/      (fase 2) changes.py  breadth.py  divergence.py
│  ├─ thesis/      (fase 2) store.py
│  ├─ ui/          app.py  theme.py  components.py  views/
│  └─ cli.py
├─ tests/          unit/  integration/  ui/  fixtures/
├─ dados/          (git ignora)
│  ├─ brutos/      # capturas: verdade
│  ├─ estado/      # aceites, tentativas, execuções: verdade
│  ├─ carteira/    # cada versão da sua carteira: verdade
│  └─ gii.duckdb   # derivado: pode ser apagado
├─ resultados/     (git ignora)  boletins/  dossies/
└─ logs/           (git ignora)
```

As telas ficam em `ui/views/`, e não em `ui/pages/`, porque o Streamlit trata uma pasta `pages` de forma especial.

---

## 5. Contrato de dados

### 5.1 O que é verdade e o que é derivado

| Verdade (vai para o backup) | Derivado (pode ser apagado) |
|---|---|
| Brutos e seus metadados em `dados/brutos/` | `dados/gii.duckdb` |
| Registros em `dados/estado/` | |
| Versões da carteira em `dados/carteira/` | |
| Boletins e dossiês em `resultados/` | |

O banco é um índice rápido construído a partir dos brutos. Por isso não há migração: se a estrutura mudar, o GII refaz o banco inteiro.

### 5.2 Cofre de capturas (`data/vault.py`)

Cada captura gera dois arquivos na pasta `dados/brutos/<fonte>/<recurso>/`: o bruto e o metadado (`.captura.json`). O nome começa pelo instante em UTC, então a ordem alfabética é a ordem do tempo.

- **Recurso** é o nome fixo daquilo que se baixa, igual em todas as capturas: `sgs_433_recente`, `inf_diario_202612`. Nunca inclui a data da captura.
- **Repetição:** compara-se só com a **última** captura do mesmo recurso. Se for igual, nada é gravado e a verificação entra no registro de tentativas como `unchanged`. Comparar com qualquer captura antiga é erro: quando a fonte publica A, corrige para B e volta para A, o GII ficaria preso em B.
- A `url` chega aqui **já mascarada** (seção 9).
- **Conteúdo inválido não vira captura.** Antes de gravar, confira o tipo esperado: JSON precisa ser lido sem erro, ZIP começa com `PK`, CSV não começa com `<`. Página de erro com status 200 é comum. O início da resposta vai para o log.

```python
import gzip
import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path

SIDECAR = ".captura.json"


def _write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def save_capture(
    root: Path,
    source_id: str,
    resource: str,
    ext: str,
    content: bytes,
    captured_at: datetime,
    url: str,
    run_id: str,
) -> Path | None:
    """Grava o bruto e o metadado. Devolve None se o conteúdo é igual ao da ÚLTIMA captura."""
    if captured_at.utcoffset() is None or captured_at.utcoffset().total_seconds() != 0:
        raise ValueError("captured_at precisa estar em UTC")
    if not re.fullmatch(r"[a-z0-9_-]+", resource):
        raise ValueError(f"nome de recurso inválido: {resource}")
    folder = root / "dados" / "brutos" / source_id / resource
    folder.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(content).hexdigest()
    stamp = captured_at.strftime("%Y%m%dT%H%M%S%fZ")
    earlier = sorted(folder.glob("*" + SIDECAR))  # o nome começa pelo instante: ordem = tempo
    if earlier:
        if stamp <= earlier[-1].name[: len(stamp)]:
            raise ValueError("captura fora de ordem: confira o relógio do computador")
        if json.loads(earlier[-1].read_text("utf-8"))["sha256"] == digest:
            return None
    packed = ext.endswith("zip")
    raw = folder / f"{stamp}_{digest[:12]}.{ext}{'' if packed else '.gz'}"
    _write_atomic(raw, content if packed else gzip.compress(content, mtime=0))
    meta = {
        "capture_id": f"{source_id}/{resource}/{stamp}",
        "source_id": source_id,
        "resource": resource,
        "captured_at": captured_at.isoformat(timespec="microseconds"),
        "sha256": digest,
        "bytes": len(content),
        "file": raw.name,
        "url": url,
        "run_id": run_id,
    }
    # O metadado é gravado por último: bruto sem metadado é captura interrompida e é ignorado.
    _write_atomic(
        raw.with_name(f"{stamp}_{digest[:12]}{SIDECAR}"),
        json.dumps(meta, ensure_ascii=False, indent=2).encode("utf-8"),
    )
    return raw


def read_capture(sidecar: Path) -> tuple[dict, bytes]:
    meta = json.loads(sidecar.read_text("utf-8"))
    data = sidecar.with_name(meta["file"]).read_bytes()
    content = gzip.decompress(data) if meta["file"].endswith(".gz") else data
    if hashlib.sha256(content).hexdigest() != meta["sha256"]:
        raise ValueError(f"bruto corrompido: {meta['capture_id']}")
    return meta, content
```

### 5.3 Relógio único

- `available_at` é o **instante da captura**, sempre. Vale mesmo que o arquivo só seja lido meses depois.
- Não existe outro relógio de disponibilidade. A data que a fonte informa vai em `published_at` e não muda nada.
- O histórico baixado na primeira captura só é "conhecido" a partir daquele dia. Ao viajar para antes disso, a tela diz **"o GII ainda não capturava esta série"**. É a resposta honesta.
- Tudo é gravado em **UTC**. No Python, instantes têm fuso; no DuckDB são gravados sem fuso, já convertidos, e essa conversão acontece só dentro de `data/`. A tela mostra `America/Sao_Paulo`.
- Só `core/clock.py` lê o relógio do computador.

### 5.4 Banco derivado (`data/schema.sql`)

```sql
CREATE TABLE IF NOT EXISTS captures (          -- índice dos metadados já lidos
  capture_id VARCHAR PRIMARY KEY, source_id VARCHAR NOT NULL, resource VARCHAR NOT NULL,
  captured_at TIMESTAMP NOT NULL, parser_version INTEGER NOT NULL,
  rows_new INTEGER NOT NULL, error VARCHAR     -- NULL quando a leitura deu certo
);
CREATE TABLE IF NOT EXISTS series (
  series_id VARCHAR PRIMARY KEY, source_id VARCHAR NOT NULL, name VARCHAR NOT NULL,
  unit VARCHAR NOT NULL, currency VARCHAR, frequency VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS observations (
  series_id    VARCHAR   NOT NULL,             -- 'bcb_sgs:433'
  valid_start  DATE      NOT NULL,
  valid_end    DATE      NOT NULL,             -- igual a valid_start quando o dado é de um dia
  value        DOUBLE    NOT NULL,             -- ausente na fonte = nenhuma linha
  available_at TIMESTAMP NOT NULL,             -- instante da captura, em UTC (5.3)
  published_at TIMESTAMP,                      -- só se a própria fonte informar
  capture_id   VARCHAR   NOT NULL,
  PRIMARY KEY (series_id, valid_start, valid_end, available_at)
);
CREATE TABLE IF NOT EXISTS prices (            -- como a fonte entregou; o ajuste é feito na consulta
  source_id VARCHAR NOT NULL, instrument_id VARCHAR NOT NULL, trade_date DATE NOT NULL,
  open DOUBLE, high DOUBLE, low DOUBLE, close DOUBLE NOT NULL, volume DOUBLE,
  available_at TIMESTAMP NOT NULL, capture_id VARCHAR NOT NULL,
  PRIMARY KEY (source_id, instrument_id, trade_date, available_at)
);
CREATE TABLE IF NOT EXISTS corporate_actions ( -- cada captura guarda a LISTA COMPLETA daquele tipo
  source_id VARCHAR NOT NULL, instrument_id VARCHAR NOT NULL,
  kind VARCHAR NOT NULL CHECK (kind IN ('split', 'dividend')),
  available_at TIMESTAMP NOT NULL, seq INTEGER NOT NULL, ex_date DATE NOT NULL,
  ratio DOUBLE, amount DOUBLE, currency VARCHAR, capture_id VARCHAR NOT NULL,
  PRIMARY KEY (source_id, instrument_id, kind, available_at, seq),
  CHECK ((kind = 'split' AND ratio IS NOT NULL AND ratio > 0)     -- sem IS NOT NULL o NULL passaria
         OR (kind = 'dividend' AND amount IS NOT NULL AND amount > 0))
);
CREATE TABLE IF NOT EXISTS warnings (          -- avisos de qualidade, refeitos a cada leitura
  capture_id VARCHAR NOT NULL, kind VARCHAR NOT NULL, series_id VARCHAR, detail VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (key VARCHAR PRIMARY KEY, value VARCHAR NOT NULL);  -- schema_version
```

Tabelas da fase 2 são definidas na etapa que as cria, sempre com `available_at` e `capture_id`.

### 5.5 Normalização (`data/normalize.py`)

`normalize(now)` lê os brutos novos e atualiza o banco:

1. Se `meta.schema_version` for diferente da constante `SCHEMA_VERSION`, faça a reconstrução completa (5.9).
2. Para cada fonte com leitura implementada, compare a versão do leitor (`parser_version`) com a gravada em `captures`. Se mudou, apague as linhas daquela fonte e releia tudo.
3. Leia as capturas ainda ausentes de `captures`, **em ordem de tempo**, uma transação por captura. Abra e feche o banco a cada uma, para não prender a tela durante uma leitura longa.
4. A ordem de tempo vale para a **fonte inteira**, porque recursos diferentes trazem a mesma série. Se aparecer uma captura mais antiga que a última já lida daquela fonte (por exemplo, após restaurar um backup), refaça a fonte.
5. Se a leitura falhar, grave a linha em `captures` com `error`, registre no log e siga para a próxima. Corrigido o leitor, aumente `parser_version`: a regra 2 relê tudo na ordem certa.
6. Se a captura trouxer dois valores para o mesmo período, fique com o último **antes** de gravar, com aviso.
7. **Grave só o que mudou**, com o SQL abaixo. Sem isso, um arquivo com histórico completo geraria milhões de linhas repetidas por ano.

```sql
-- "incoming" tem as linhas de UMA captura. Processar as capturas em ordem de tempo.
INSERT INTO observations
SELECT n.series_id, n.valid_start, n.valid_end, n.value, n.available_at, n.published_at, n.capture_id
FROM incoming n
LEFT JOIN (
  SELECT series_id, valid_start, valid_end, arg_max(value, available_at) AS last_value
  FROM observations
  GROUP BY series_id, valid_start, valid_end
) o USING (series_id, valid_start, valid_end)
WHERE o.last_value IS DISTINCT FROM n.value;
```

Para preços:

```sql
INSERT INTO prices
SELECT n.source_id, n.instrument_id, n.trade_date, n.open, n.high, n.low, n.close, n.volume,
       n.available_at, n.capture_id
FROM incoming_prices n
LEFT JOIN (
  SELECT * FROM prices
  QUALIFY ROW_NUMBER() OVER (
    PARTITION BY source_id, instrument_id, trade_date ORDER BY available_at DESC) = 1
) o USING (source_id, instrument_id, trade_date)
WHERE o.close IS NULL
   OR o.open IS DISTINCT FROM n.open OR o.high IS DISTINCT FROM n.high
   OR o.low IS DISTINCT FROM n.low OR o.close IS DISTINCT FROM n.close
   OR o.volume IS DISTINCT FROM n.volume;
```

Para eventos societários, compare a lista completa recebida com a última lista daquele ativo e tipo. Se for igual, não grave. Se vier vazia depois de uma lista com eventos, **não apague**: grave o aviso `lista_vazia`.

**Avisos de qualidade** (`data/quality.py`, tabela `warnings`):

| Aviso | Quando |
|---|---|
| `periodo_ausente` | Um período que existia na captura anterior sumiu da nova, dentro do intervalo que ela cobre. O valor antigo permanece |
| `lista_vazia` | Ver acima |
| `salto` | Em série diária, variação maior que 8 desvios-padrão dos 250 valores anteriores |
| `duplicado` | A mesma captura traz dois valores para o mesmo período |

### 5.6 Viagem no tempo (`data/asof.py`)

| Função | Devolve |
|---|---|
| `asof_series(con, series_id, known_at)` | Um valor por período, como o GII conhecia em `known_at` |
| `asof_prices(con, source_id, instrument_id, known_at, basis)` | Preços por pregão, na base pedida (5.7) |
| `list_vintages(con, series_id, valid_start, valid_end)` | Todas as versões de um período, só para mostrar na tela |

```sql
SELECT valid_start, valid_end, value, available_at, published_at, capture_id
FROM observations
WHERE series_id = $series_id AND available_at <= $known_at
QUALIFY ROW_NUMBER() OVER (
  PARTITION BY valid_start, valid_end ORDER BY available_at DESC) = 1
ORDER BY valid_start, valid_end;
```

- O período é o par **início e fim**. Resultado do 1º trimestre e acumulado do semestre começam no mesmo dia e precisam conviver.
- **Valor atual** é o do último período que começa até a data de `known_at`. A fonte pode trazer datas futuras, como a meta Selic até a próxima reunião do Copom.
- `known_at` é obrigatório e tem fuso. Não existe valor padrão "agora" dentro da função: quem chama passa o relógio.
- **Não consulte o banco dentro de um laço.** Para várias datas, leia a série uma vez e corte em memória. Em teste, 98 mil consultas levariam cerca de 4 horas; a leitura única levou 0,4 segundo.

### 5.7 Preços e eventos societários

A fonte pode corrigir ou acrescentar proventos, e o preço ajustado de anos atrás muda junto. Por isso o GII guarda o preço como a fonte entregou e calcula o ajuste na hora, com os eventos conhecidos em `known_at`.

Cada fonte de preço declara `base_ajuste` no catálogo:

| `base_ajuste` | O que pode ser calculado |
|---|---|
| `sem_ajuste` | `raw`, `split` e `total_return`. Os dois últimos exigem eventos capturados |
| `ajustada_desdobramento` | Retorno de preço, com o rótulo "sem proventos" |
| `ajustada_total` | Retorno total, sempre de uma única captura; nunca misturar capturas |
| `desconhecida` | Só o **último preço**. Retornos são recusados com a mensagem "base de ajuste ainda não confirmada" |

- O último preço é válido em qualquer base, porque o ajuste só altera o passado.
- Descarte a barra do dia se a captura ocorreu antes do fechamento daquele pregão, pelo calendário do mercado (`XNYS` ou `BVMF`).
- `instrument_id` leva o sufixo do mercado: `SPY.US`, `PETR4.SA`. O sufixo é do GII: na chamada à fonte, ele sai.

Consulta dos preços e dos eventos conhecidos:

```sql
SELECT trade_date, open, high, low, close, volume, available_at, capture_id
FROM prices
WHERE source_id = $source_id AND instrument_id = $instrument_id AND available_at <= $known_at
QUALIFY ROW_NUMBER() OVER (PARTITION BY trade_date ORDER BY available_at DESC) = 1
ORDER BY trade_date;
```

```sql
SELECT ex_date, kind, ratio, amount, currency
FROM corporate_actions a
WHERE source_id = $source_id AND instrument_id = $instrument_id
  AND ex_date <= CAST($known_at AS DATE)
  AND available_at = (                       -- a última lista conhecida de CADA tipo de evento
    SELECT max(b.available_at) FROM corporate_actions b
    WHERE b.source_id = a.source_id AND b.instrument_id = a.instrument_id
      AND b.kind = a.kind AND b.available_at <= $known_at)
ORDER BY ex_date, kind, seq;
```

Ajuste. Eventos do mesmo dia são somados antes de calcular, e o provento pago junto com um desdobramento é tratado na base nova de ações (convenção do projeto, a mostrar na explicação):

```python
import pandas as pd


def adjusted_close(prices: pd.DataFrame, events: pd.DataFrame, basis: str) -> pd.Series:
    """prices: trade_date e close SEM ajuste, em ordem. events: ex_date, kind, ratio, amount."""
    if basis not in ("raw", "split", "total_return"):
        raise ValueError(basis)
    factor = pd.Series(1.0, index=prices.index)
    if basis != "raw":
        for ex_date, day in events.groupby("ex_date"):
            before = prices["trade_date"] < ex_date
            if not before.any():
                continue
            ratio = float(day.loc[day["kind"] == "split", "ratio"].prod())  # 1.0 sem desdobramento
            step = 1 / ratio
            if basis == "total_return":
                cash = float(day.loc[day["kind"] == "dividend", "amount"].sum())  # soma o dia todo
                previous = prices.loc[before, "close"].iloc[-1] / ratio  # na base nova de ações
                if cash >= previous:
                    raise ValueError(f"provento maior que o preço em {ex_date}")
                step *= 1 - cash / previous
            factor[before] *= step
    return prices["close"] * factor
```

### 5.8 Abertura do banco (`data/db.py`)

O DuckDB recusa dois processos ao mesmo tempo e também recusa, no mesmo processo, uma conexão de leitura junto com outra de gravação. Por isso há **uma só trava**, para ler e para gravar:

```python
from contextlib import contextmanager
from pathlib import Path

import duckdb
from filelock import FileLock, Timeout


class DatabaseBusy(RuntimeError):
    """Mensagem para o usuário: 'Banco em uso por outra tarefa. Tente de novo em instantes.'"""


@contextmanager
def open_db(path: Path, timeout: float = 30.0):
    """ÚNICA forma de abrir o banco, para ler ou gravar. Não aninhar chamadas."""
    lock = FileLock(str(path) + ".lock")
    try:
        lock.acquire(timeout=timeout)
    except Timeout as exc:
        raise DatabaseBusy(str(path)) from exc
    try:
        con = duckdb.connect(str(path))
        try:
            yield con
        finally:
            con.close()
    finally:
        lock.release()
```

- Ninguém chama `duckdb.connect` fora deste arquivo.
- Abrir, consultar e fechar. Nada de conexão guardada em `st.session_state` ou `st.cache_resource`.
- Rede e leitura de arquivos acontecem **antes** de abrir o banco.
- `DatabaseBusy` vira a mensagem "Banco em uso por outra tarefa. Tente de novo em instantes".
- No DuckDB 2, `fetchone()` deixa a consulta aberta, e a próxima operação na mesma conexão pode falhar com `ResourceInUseException`. Use `fetchall()` ou `df()`.

### 5.9 Backup, restauração, expurgo e reconstrução

| Comando | O que faz |
|---|---|
| `gii backup` | Copia `dados/brutos`, `dados/estado`, `dados/carteira` e `resultados` para `GII_BACKUP_DIR` (no `.env`) |
| `gii restore <pasta>` | Traz de volta, só se `dados/brutos` estiver vazia, e reconstrói o banco |
| `gii rebuild` | Refaz o banco a partir dos brutos, num arquivo novo, e troca no fim, com a trava. Se falhar no meio, o banco atual continua valendo |
| `gii purge <fonte>` | Apaga os dados de uma fonte quando a licença termina |

**Backup**
- A pasta de destino precisa ficar fora da pasta do GII. Pode ser um HD externo ou uma pasta do OneDrive, porque o banco não é copiado.
- Brutos, carteira, resultados e demais arquivos: copia só o que falta e confere o SHA-256 do que copiou.
- Registros `.jsonl` de `dados/estado/`: se o arquivo local for **menor** que o do backup, o GII para e avisa, porque registro nunca encolhe. Caso contrário copia, e uma vez por semana guarda também uma cópia datada.
- Arquivos de trava (`.lock`) e temporários ficam de fora. O backup nunca apaga nada, a não ser no expurgo.
- O `.env` **não** é copiado. Guarde suas chaves em outro lugar.

**Expurgo**
- Pede que você digite o nome da fonte. Apaga brutos e metadados da fonte aqui e no backup, apaga as linhas dela no banco e grava em `expurgos.jsonl` os códigos SHA-256, a data e o motivo.
- Boletins continuam intactos, porque nunca contêm dados de fonte com redistribuição proibida, só percentuais arredondados (E4).

### 5.10 Registros locais (`data/state.py`)

Ficam em `dados/estado/`, um registro JSON por linha, **só com acréscimo**. Toda linha tem `at` (UTC) e `run_id`. A gravação usa trava de arquivo e só termina depois de confirmada em disco.

| Arquivo | Conteúdo |
|---|---|
| `termos.jsonl` | Seus aceites (6.2) |
| `tentativas.jsonl` | Uma linha por recurso verificado: `source_id`, `resource`, `outcome`, `http_status`, `elapsed_ms`, `bytes`, `requests`, `capture_id`, `error_type`, `message` |
| `execucoes.jsonl` | Duas linhas por comando: `event: start` e `event: end`, com `kind`, `status`, `code_version` e `summary`. Início sem fim aparece como "interrompida" |
| `backups.jsonl`, `expurgos.jsonl` | Histórico das duas operações |
| Fase 2: `experimentos/`, `rupturas.jsonl`, `teses/` | Definidos na E9, na E11 e na E12. Entram no mesmo backup |

- `outcome`: `new`, `unchanged`, `failed`, `not_published` (arquivo que a fonte ainda não criou) e `quota`. Fonte não liberada não gera tentativa.
- `status`: `ok`, `partial`, `failed`, `busy`. Um `failed` ou `quota` torna a execução `partial`; `not_published` não. Se nenhuma tentativa der certo, é `failed`.
- `run_id`: `AAAAMMDDTHHMMSSZ-` seguido de quatro caracteres aleatórios.
- `code_version`: versão do pacote mais o código curto do commit, ou `sem-git`.

---

## 6. Fontes

### 6.1 Conectores

```python
@dataclass(frozen=True)
class FetchTask:
    source_id: str
    resource: str  # nome fixo do que se baixa (5.2)
    ext: str  # "json", "csv" ou "zip"
    url: str  # sem chave: ela vai no cabeçalho sempre que a fonte aceitar
    params: dict[str, str]
    headers: dict[str, str]
    every: str  # "once", "day", "week" ou "month"
    may_be_missing: bool = False  # 404 vira not_published, não falha


class Connector(Protocol):
    source_id: str
    parser_version: int  # 0 enquanto a fonte só captura

    def plan(self, now: datetime, instruments: list[str]) -> list[FetchTask]: ...
    def parse(self, meta: dict, content: bytes) -> ParsedCapture: ...
```

`ParsedCapture` traz as tabelas `series`, `observations`, `prices` e `actions` (as que se aplicarem) e o intervalo de datas coberto pela captura.

- **`plan`** devolve **tudo** o que a fonte acompanha naquela data, sem olhar o que já foi feito. **`parse`** recebe bytes e metadado. As duas são funções puras: sem rede, relógio ou outros arquivos.
- **Baixar é comum a todas as fontes** (`sources/http.py`): `httpx` com 30 s para conectar e 120 s para ler; até 4 tentativas com espera crescente para erro 429, 5xx e falha de conexão, respeitando `Retry-After`; nenhum outro erro 4xx é repetido.
- **Intervalo mínimo** entre requisições por fonte (`intervalo_minimo_s`) e **cota mensal** quando houver (`cota_mensal`). A cota conta `requests` em `tentativas.jsonl`; ao chegar a 90%, a fonte para no mês com `outcome: quota` e a tela avisa.
- Identifique o programa: `User-Agent: GII/<versão> (uso pessoal)`.
- As bibliotecas `httpx` e `httpcore` escrevem o endereço completo no log por conta própria, com a chave. Deixe as duas em nível `WARNING` e aplique `redact` em tudo o que for gravado.

**Quando um recurso está na hora.** O `runner` pula o recurso que já teve `new` ou `unchanged` no período, pela data de São Paulo: `day`, hoje; `week`, nesta semana ISO; `month`, neste mês; `once`, alguma vez. A regra vale **por recurso, não por fonte**: o que falhou ou ainda não foi publicado é tentado de novo na execução seguinte, sem repetir o que deu certo. O campo `frequencia` do catálogo serve só para medir atraso.

### 6.2 Termos de uso (`sources/terms.py`)

`gii terms ack <fonte>`, ou o botão "Li os termos", mostra o endereço dos termos, o resumo do que lemos neles e faz três perguntas. Cada aceite é uma linha nova em `termos.jsonl`; vale a última.

| Pergunta | Respostas (`campo: valores`) |
|---|---|
| Posso baixar por programa? | `automation: yes, no, unknown` |
| Posso guardar os dados? | `storage: permanent, license_bound, forbidden, unknown` |
| Posso treinar modelos? | `ml_training: yes, no, unknown` |

O estado da fonte é **calculado**, nunca digitado. A primeira linha que servir vale:

| Condição | Estado | Efeito |
|---|---|---|
| `situacao: bloqueada` no catálogo | Bloqueada | Não há conector |
| `situacao: opcional` e você não ligou | Desligada | Não captura |
| Sem aceite, ou o endereço dos termos mudou desde o aceite | Pendente | Não captura |
| `storage` igual a `forbidden` ou `unknown` | Impedida pelos termos | Não captura |
| Precisa de chave e ela não está no `.env` | Falta a chave | Não captura |
| `automation` diferente de `yes` | Só manual | Captura só com `gii fetch <fonte>` |
| Demais casos | Liberada | Entra no `gii update` |

- Fonte opcional é ligada no mesmo aceite, com a pergunta "Quer capturar esta fonte?" (`enabled: yes, no`). A tela mostra antes o espaço que ela ocupa por ano.
- **Licença ODbL** (Banco Central, Tesouro e CVM): permite baixar, guardar e usar, citando a fonte. Se você publicar uma base derivada, ela precisa manter a mesma licença.
- `license_bound` habilita `gii purge` e mostra na tela o lembrete de apagar os dados ao fim da licença.
- `ml_training` diferente de `yes` impede treinar modelos. Médias, volatilidade, regras fixas e regressões descritivas são tratadas como análise, não como treino. Essa leitura é do projeto; na dúvida, pergunte ao fornecedor.
- **Atribuição:** toda tela, boletim ou dossiê que mostra um dado mostra também o texto `atribuicao` da fonte.

### 6.3 Catálogo

Tabela gerada a partir de `configs/fontes.yaml`, que é a referência. Os termos foram lidos por resumo automático em 30/12/2026, sem revisão jurídica: **abra a página antes de aceitar**.

**Fontes da fase 1**

| Fonte | Dados | Captura / leitura | Acesso e limites | Termos: o que lemos | Espaço |
|---|---|---|---|---|---|
| `bcb_sgs` | Selic, CDI, dólar, IPCA, IGP-M e atividade | Diária. E1 / E3 | `https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados?formato=json&dataInicial={dd/MM/aaaa}&dataFinal={dd/MM/aaaa}`. Datas obrigatórias e no máximo 10 anos por consulta. Não usar SOAP. | A página do conjunto indica licença ODbL. [Abrir](https://dadosabertos.bcb.gov.br/dataset/432-taxa-de-juros---meta-selic-definida-pelo-copom) | Menos de 100 MB por ano |
| `bcb_focus` | Medianas para IPCA, PIB, Selic e câmbio | Diária. E1 / E3 | `https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/ExpectativasMercadoAnuais`. Publicado no primeiro dia útil da semana; verificar todo dia. Confirmar os nomes dos campos no Swagger da página. | Licença ODbL. [Abrir](https://dadosabertos.bcb.gov.br/dataset/expectativas-mercado) | Menos de 50 MB por ano |
| `tesouro_direto` | Taxas e preços de compra e venda por título, desde 2002 | Diária. E1 / E3 | `https://www.tesourotransparente.gov.br/ckan/dataset/df56aa42-484a-4a59-8184-7676580c81e3/resource/796d2059-14e9-44e3-80c9-2d9e30b405c1/download/precotaxatesourodireto.csv`. Um só arquivo, com o histórico completo. | Licença ODbL. [Abrir](https://www.tesourotransparente.gov.br/ckan/dataset/taxas-dos-titulos-ofertados-pelo-tesouro-direto) | Cerca de 1 GB por ano (14 MB por captura, compactados; estimativa) |
| `nefin_factors` | Mercado, tamanho, valor, momentum, iliquidez e taxa livre de risco, por dia, desde 2001 | Semanal. E1 / E8 | `https://nefin.com.br/nefindata/risk-factors/nefin_factors.csv`. Versão ponderada por valor. Retornos em fração (0,01 = 1%). Atualizado sem data fixa, com meses de atraso. Confirmar nomes das colunas. | Livre para acadêmicos e profissionais, com citação em trabalhos publicados. A página ensina a ler o arquivo por programa. Não fala de armazenamento nem de redistribuição. [Abrir](https://nefin.com.br/data/risk-factors/) | Menos de 20 MB por ano |
| `cvm_informe_diario` | Patrimônio, cota, captação, resgate e cotistas por fundo | Semanal. E2 / E10 | `https://dados.cvm.gov.br/dados/FI/DOC/INF_DIARIO/DADOS/inf_diario_fi_{AAAAMM}.zip`. Toda semana: mês atual e anterior. Todo mês: os dez meses antes desses. | Licença ODbL. [Abrir](https://dados.cvm.gov.br/dataset/fi-doc-inf_diario) | Cerca de 2,4 GB por ano (9 a 12 MB por arquivo mensal) |
| `cvm_cadastro` | Classificação de cada fundo e indicação de fundo de cotas | Mensal. E2 / E10 | `https://dados.cvm.gov.br/dados/FI/CAD/DADOS/registro_fundo_classe.zip` e `https://dados.cvm.gov.br/dados/FI/CAD/DADOS/cad_fi.csv`. Dois arquivos: fundos adaptados e não adaptados à Resolução CVM 175. | Licença ODbL. [Abrir](https://dados.cvm.gov.br/dataset/fi-cad) | Cerca de 0,2 GB por ano (7 MB e 17 MB por captura) |
| `massive_us_prices` | Preço diário sem ajuste, desdobramentos e dividendos | Diária. E5 / E5 | `https://api.massive.com/v2/aggs/ticker/{ticker}/range/1/day/{de}/{ate}?adjusted=false` ; `https://api.massive.com/stocks/v1/splits` ; `https://api.massive.com/stocks/v1/dividends`. Plano gratuito: 5 requisições por minuto e 2 anos de histórico. Chave no cabeçalho Authorization: Bearer. Chave: `MASSIVE_API_KEY`. | Uso pessoal e não comercial. Guardar é permitido enquanto durar a licença; apagar em até 30 dias depois do fim. Veda redistribuir e treinar modelos. [Abrir](https://massive.com/legal/market-data-terms-of-service) | Menos de 50 MB por ano |
| `brapi_br_prices` | Preço diário de ações e ETFs brasileiros | Diária. E5 / E5 | `https://brapi.dev/api/v2/stocks/historical?symbols={ticker}&range=1mo&interval=1d&sortOrder=asc`. Plano gratuito: 1 ativo por requisição e 3 meses de histórico. O site informa ora 1.000, ora 15.000 requisições por mês: usar 1.000. Histórico de FIIs exige plano Pro. Chave no cabeçalho Authorization: Bearer. Chave: `BRAPI_TOKEN`. | Veda revender e redistribuir. Não fala de armazenamento: perguntar ao fornecedor antes de aceitar. [Abrir](https://brapi.dev/terms-of-use) | Menos de 50 MB por ano |

**Opcionais, desligadas por padrão.** Guardam versões que se perdem, mas nenhuma tela as usa ainda.

| Fonte | Dados | Captura / leitura | Acesso e limites | Termos: o que lemos | Espaço |
|---|---|---|---|---|---|
| `cvm_dfp` | Balanços anuais das companhias abertas | Mensal. E2 / sem leitura | `https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/DFP/DADOS/dfp_cia_aberta_{AAAA}.zip`. Só captura: nenhuma página usa este dado ainda. | Página não aberta nesta revisão; os demais conjuntos da CVM usam ODbL. [Abrir](https://dados.cvm.gov.br/dataset/cia_aberta-doc-dfp) | Não medido |
| `cvm_itr` | Balanços trimestrais das companhias abertas | Mensal. E2 / sem leitura | `https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/ITR/DADOS/itr_cia_aberta_{AAAA}.zip`. Só captura: nenhuma página usa este dado ainda. | Página não aberta nesta revisão; os demais conjuntos da CVM usam ODbL. [Abrir](https://dados.cvm.gov.br/dataset/cia_aberta-doc-itr) | Cerca de 0,4 GB por ano (30 MB por captura) |
| `cvm_cda` | Composição mensal das carteiras | Mensal. E2 / sem leitura | `https://dados.cvm.gov.br/dados/FI/DOC/CDA/DADOS/cda_fi_{AAAAMM}.zip`. Últimos três meses. Só captura: nenhuma página usa este dado ainda. Os nomes internos mudam por período (cda_fiim_* e cda_fie_*). | Página não aberta nesta revisão; os demais conjuntos da CVM usam ODbL. [Abrir](https://dados.cvm.gov.br/dataset/fi-doc-cda) | Cerca de 0,8 GB por ano (15 a 26 MB por arquivo) |

**Fontes da fase 2** (detalhes de acesso são confirmados na etapa)

| Fonte | Dados | Captura / leitura | Acesso e limites | Termos: o que lemos | Espaço |
|---|---|---|---|---|---|
| `bls` | Inflação e emprego dos EUA | Mensal. E11 / E11 | API pública do BLS (confirmar na E11). Limites de uso a confirmar na documentação. Chave: `BLS_API_KEY`. | Exige citar a data de acesso e exibir um aviso. Não fala de armazenamento. [Abrir](https://www.bls.gov/developers/termsOfService.htm) | Pequeno |
| `bea` | PIB e renda dos EUA | Mensal. E11 / E11 | `https://apps.bea.gov/api/data`. 100 requisições por minuto, segundo terceiros; confirmar. Chave: `BEA_API_KEY`. | O cadastro da chave apresenta os termos de serviço. Não lidos nesta revisão. [Abrir](https://apps.bea.gov/api/signup/) | Pequeno |
| `fed_board` | Curva de juros dos EUA | Diária. E11 / E11 | `https://www.federalreserve.gov/datadownload/` (publicação H15, saída CSV). Pedir só as séries usadas: o pacote completo passa de 60 MB. | Domínio público, salvo indicação em contrário. Pede citar o Board como fonte. [Abrir](https://www.federalreserve.gov/disclaimer.htm) | Pequeno, se filtrado |
| `philly_rtdsm` | Versões históricas das séries macro dos EUA | Mensal. E11 / E11 | `https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/real-time-data-set-for-macroeconomists`. Arquivos por variável; escolher as usadas na E11. | Página de termos localizada, mas não lida por inteiro nesta revisão. [Abrir](https://www.philadelphiafed.org/about-us/privacy-notice) | Pequeno |
| `cftc_cot` | Posições compradas e vendidas por categoria | Semanal. E11 / E11 | API em `https://publicreporting.cftc.gov` (confirmar na E11). Publicado às sextas, com dados da terça anterior. | Informação do governo em domínio público. [Abrir](https://www.cftc.gov/WebPolicy/index.htm) | Pequeno |

**Bloqueadas. Não implementar conector.** Só mudam com autorização escrita, que cabe a você pedir.

| Fonte | Motivo |
|---|---|
| `fred_alfred` (FRED e ALFRED) | Os termos vedam guardar o conteúdo em banco, arquivo ou cache, mesmo para uso pessoal. Só com autorização escrita. [Termos](https://fred.stlouisfed.org/legal/terms/) |
| `anbima_ettj` (ANBIMA, curva de juros (ETTJ)) | Os termos do portal vedam ferramentas automatizadas. Só com autorização escrita ou contrato. [Termos](https://www.anbima.com.br/pt_br/termos-de-uso.htm) |
| `french_us` (Kenneth French, carteiras e fatores dos EUA) | Oferecida a acadêmicos, sem redistribuição e com permissão revogável. Uso pessoal não é mencionado. Só com autorização. [Termos](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html) |

**Fora do escopo. Não implementar.**

| Fonte | Motivo |
|---|---|
| `ici_etf_flows` | Dados estatísticos restritos a membros e assinantes |
| `sec_edgar` | Nenhuma página ou cálculo usa; os documentos têm data e não se perdem |
| `eodhd_prices` | Fonte paga opcional. As páginas do fornecedor divergem sobre guardar os dados após cancelar |
| `yfinance` | Termos vedam coleta automatizada; uso manual acontece fora do GII |
| `tiingo` | Plano gratuito veda armazenamento |
| `alpha_vantage` | 25 requisições por dia e 100 pregões |
| `finnhub` | Plano gratuito sem histórico de preços |
| `fmp` | Plano gratuito sem cobertura do Brasil |
| `google_finance` | Sem API |

**Baixadas por você** (seção 18): `b3_cotahist` e `stooq_us`. O programa não acessa esses sites. **Consultada na hora, sem gravar** (seção 18): `brapi_lista`.

**Lacunas assumidas.** Não existe fonte gratuita, permitida e **automática** para: histórico longo e proventos da B3, curva oficial de juros da ANBIMA, consenso macro histórico, fluxo por ETF e histórico longo de preços dos EUA. A tela diz "sem fonte"; ninguém inventa substituto.

### 6.4 Como cada fonte da fase 1 vira série

| Fonte | Recursos e periodicidade (`resource`, `every`) | Série e período |
|---|---|---|
| `bcb_sgs` | `sgs_<código>_recente`, últimos 120 dias, `day`. `sgs_<código>_<ano inicial>_<ano final>`, janelas de até 10 anos desde 2000, `month`. Exemplo: `sgs_433_2020_2029`, pedida até hoje | `bcb_sgs:<código>`. Série diária: início e fim iguais. Mensal: do primeiro ao último dia do mês |
| `bcb_focus` | `anuais_<indicador>_recente`, últimos 60 dias, `day` (a publicação é semanal, mas o dia varia com feriados). `anuais_<indicador>_<ano da pesquisa>`: ano atual e anterior `month`; mais antigos `once` | `bcb_focus:<indicador>:<ano-alvo>:mediana`. O período é a **data da pesquisa**, para que cada ano-alvo tenha uma linha do tempo. Usar `baseCalculo` igual a 0. Se vier `IndicadorDetalhe`, ele entra no nome da série, para não misturar fim de ano com média do ano |
| `tesouro_direto` | `precos_e_taxas`, `day` | `tesouro_direto:<título>:<vencimento>:<campo>`, com `campo` em `taxa_compra`, `taxa_venda`, `pu_compra`, `pu_venda`, `pu_base`. O período é a data-base |
| `nefin_factors` | `fatores_diarios`, `week` | Leitura só na E8: `nefin_factors:<fator>`, em fração. O período é o pregão |
| `cvm_informe_diario` | `inf_diario_<AAAAMM>`: mês atual e anterior `week`, com `may_be_missing`; os dez meses antes desses `month` | Leitura só na E10 |
| `cvm_cadastro` | `registro_fundo_classe` e `cad_fi`, `month` | Leitura só na E10 |
| `cvm_dfp`, `cvm_itr`, `cvm_cda` | Ano atual e anterior (DFP e ITR) ou últimos três meses (CDA), `month`, com `may_be_missing` | Sem leitura |
| `massive_us_prices` | `barras_<ticker>_recente`, 30 dias, `day`. `barras_<ticker>_completo`, 2 anos, `month`. `desdobramentos_<ticker>` e `dividendos_<ticker>`, `week` | Tabelas `prices` e `corporate_actions` |
| `brapi_br_prices` | `barras_<ticker>_recente`, 1 mês, `day`. `barras_<ticker>_completo`, 3 meses, `month` | Tabela `prices`. Guardar `close`; ignorar `adjustedClose` até a base ser confirmada |

- As janelas mensais cobrem buracos deixados por dias com o computador desligado.
- Nomes de recurso e de série vão em minúsculas, sem acento, com hífen no lugar de espaço e ponto. Exemplos: `barras_petr4-sa_recente` e `tesouro_direto:tesouro-ipca+-com-juros-semestrais:2035-05-15:taxa_compra`.
- Números brasileiros usam vírgula decimal e datas em `dd/MM/aaaa`. Valor ausente na fonte não gera linha.
- Nomes de campos ainda não confirmados estão marcados no catálogo. Confirme com uma chamada `live` na etapa e registre em `docs/DECISOES.md`.

---

## 7. Interface

**Princípio:** bonita, calma e legível. Cada tela responde o que é, de onde vem e o que não prova. Sem jargão sem explicação.

### 7.1 Sistema visual

Os dois temas ficam em `.streamlit/config.toml`. O app segue o tema do sistema, e você pode trocar no menu do Streamlit. Os gráficos usam um modelo Plotly próprio para cada tema.

| Cor | Escuro | Claro |
|---|---|---|
| Fundo | `#0E1A24` | `#F7FAFB` |
| Superfície | `#15242F` | `#FFFFFF` |
| Texto | `#E8EEF2` | `#14212B` |
| Destaque | `#2EC4B6` | `#0B7A70` |
| Alerta | `#F2B134` | `#8A5A00` |
| Erro | `#F0777A` | `#B3262B` |
| Informação | `#6FA8DC` | `#1F5FA8` |

Todas passam de 4,5 de contraste sobre o fundo e a superfície do próprio tema. **Nunca só cor:** sempre ícone ou texto junto.

### 7.2 Componentes (`ui/components.py`)

| Componente | Função |
|---|---|
| `kpi_card(titulo, valor, variacao, ajuda)` | Indicador com explicação curta |
| `status_badge(estado)` | Estado com ícone e texto |
| `explain_box(o_que, metodo, dados, limites)` | "Como isto foi calculado". **Obrigatório em toda tela** |
| `trace_panel(capture_id)` | Fonte, atribuição, captura, publicação, código SHA-256 e botão para baixar o bruto |
| `time_travel_bar()` | Escolha de "o que o GII sabia em", com o aviso de 5.3 |
| `empty_state(mensagem, acao)` | Tela vazia com próxima ação |
| `error_box(erro)` | Mensagem amigável, "Ver detalhes" e "Copiar diagnóstico" |

Exportar gráfico em imagem usa o botão do próprio Plotly. Tabelas têm botão de CSV.

### 7.3 Telas

| Fase | Tela | Etapa | Conteúdo |
|---|---|---|---|
| 1 | **Início** | E0 | Lista de primeiros passos, cada um com estado e botão |
| 1 | **Fontes e termos** | E1 | Catálogo, estado de cada fonte, aceite dos termos |
| 1 | **Saúde dos dados** | E1 | Última verificação e última novidade por fonte, falhas e atrasos; botão **Atualizar agora**. Espaço e backup, a partir da E2 |
| 1 | **Explorador** | E3 | Série, viagem no tempo, versões de um período |
| 1 | **Boletins** | E4 | Lista, leitura fiel e comparação entre dois |
| 1 | **Preços** | E5 | Em espera (seção 18). O gráfico por ativo está na tela Carteira |
| 1 | **Carteira** | E6 | Envio do CSV, valor, exposições, concentração e simulação de aporte |
| 1 | **Ajuda e auditoria** | E0 | Glossário, versões, execuções, erros recentes, diagnóstico |
| 2 | **Sinais** | E8 | Estado atual do sinal, **sem desempenho** |
| 2 | **Laboratório** | E9 | Experimentos, portões e decisão |
| 2 | **Juros do Brasil** | E10 | Selic, Focus e curva aproximada do Tesouro Direto |
| 2 | **Fundos** | E10 | Captação líquida por classe |
| 2 | **Macro EUA** | E11 | Inflação, atividade e juros |
| 2 | **Posicionamento** | E11 | Posições em futuros por categoria |
| 2 | **O que mudou** | E12 | Detecções e divergências |
| 2 | **Teses** | E12 | Hipóteses, versões e avaliação |

### 7.4 Regras de interação

- Cálculo pesado usa `st.cache_data`, com chave que inclui `known_at` e o número da última captura lida.
- Gravações rápidas (aceite, carteira, tese) chamam a função Python direto. **Atualizar agora** roda `gii update` em outro processo e mostra o andamento.
- Nada é apagado sem confirmação. Toda gravação mostra o que foi gravado.
- Meta: cada tela abre em até 2 segundos com os dados de exemplo.

---

## 8. Testes

### 8.1 Níveis

| Nível | Cobre | Marcador |
|---|---|---|
| Unidade | Funções puras | (nenhum) |
| Integração | Captura, leitura, banco e comandos, com `respx` | `integration` |
| Interface | `AppTest` em cada tela, vazia e com exemplos | `ui` |
| Ao vivo | Fontes reais | `live` |

Cobertura mínima total: **80%**, cobrada no CI. Ela não substitui os testes obrigatórios abaixo.

### 8.2 Testes obrigatórios de comportamento

| ID | O que precisa ser verdade | Etapa |
|---|---|---|
| T1 | Nenhuma consulta devolve linha com `available_at > known_at` | E3 |
| T2 | Captura posterior a `t` não muda a resposta para `t` | E3 |
| T3 | A fonte publica 10, depois 99, depois 10 de novo: em cada data o GII responde 10, 99 e 10 | E1 e E3 |
| T4 | Períodos com o mesmo início e fins diferentes aparecem os dois | E3 |
| T5 | Reler uma captura não cria linhas | E3 |
| T6 | Duas capturas do mesmo recurso no mesmo dia ficam guardadas; nenhum bruto muda depois de gravado | E1 |
| T7 | Apagar o banco e reconstruir devolve as mesmas respostas | E3 |
| T8 | Backup, perda da pasta `dados`, restauração e reconstrução devolvem as mesmas respostas | E3 |
| T9 | Captura de fevereiro lida só em junho aparece na viagem para fevereiro | E3 |
| T10 | Provento conhecido depois de `t` não altera o preço ajustado consultado em `t` | E5 |
| T11 | Dois processos e várias telas usando o banco ao mesmo tempo: nenhum erro e nenhuma linha perdida | E3 |
| T12 | Com uma chave falsa no `.env`, depois de capturar, falhar, gerar diagnóstico, boletim e dossiê, a chave não aparece em nenhum arquivo de `dados/`, `logs/` ou `resultados/` | E1, E4 e E7 |
| T13 | Depois de usar comandos e telas, nenhum arquivo de `configs/`, `docs/` ou `src/` mudou | E0 em diante |
| T14 | Nenhum módulo além de `core/clock.py` lê o relógio, e nenhum além de `data/db.py` abre o banco | E0 e E3 |
| T15 | Boletim da semana só usa dados até o corte, e gerar de novo produz o mesmo arquivo, byte a byte | E4 |
| T16 | Sem aceite, `gii update` não faz nenhuma requisição | E1 |

T1, T2, T5 e T7 são testes de propriedade (`hypothesis`) comparados com uma segunda implementação simples, em Python puro.

### 8.3 Dados de teste e comandos

- Amostras ficam em `tests/fixtures/<fonte>/`, pequenas (até 20 linhas), com um `LEIA-ME.md` que diz se são **reais** ou **escritas à mão**. Nunca chame de real o que foi inventado.
- **Amostra real só de fonte com `redistribuicao: livre`.** Para as demais, escreva à mão imitando o formato, porque publicar no repositório é redistribuir.
- Testes comuns: `rodar_testes.bat`.
- Testes ao vivo, só no seu computador: `.venv\Scripts\python -m pytest -m live -o addopts=""`. Eles exigem o aceite dos termos.

### 8.4 Verificação automática no GitHub

A cada envio, o CI roda no **Linux e no Windows**: instalação com `requirements.lock`, `ruff check`, `ruff format --check` e testes com a rede externa bloqueada (`--allow-hosts=127.0.0.1,::1`). A pasta `docs/` fica fora do `ruff`, que também formata código dentro de Markdown.

### 8.5 Quando uma etapa está pronta

1. `rodar_testes.bat` verde (ou os comandos equivalentes no Linux) e CI verde nos dois sistemas.
2. Todos os testes obrigatórios da etapa existem e passam.
3. Um erro provocado aparece no log e na tela, com explicação.
4. `PROGRESS.md` atualizado (seção 12) e dúvidas em `docs/DECISOES.md`.
5. PR aberto com o roteiro de "Aceite" para você seguir.

---

## 9. Log, segredos e diagnóstico

- **Um arquivo por processo:** `logs/<AAAA-MM-DD>_<interface|rotina|comando>_<pid>.log` (legível) e o mesmo nome com `.jsonl` (estruturado). O Python não oferece gravação segura de dois processos no mesmo arquivo. Arquivos com mais de 90 dias são apagados ao iniciar.
- **Campos do `.jsonl`:** `at`, `level`, `run_id`, `event`, `source_id`, `resource`, `url`, `http_status`, `attempt`, `elapsed_ms`, `error_type`, `error_message`, `traceback`, `hint` (sugestão em português).
- Nenhum `except` engole erro: ou relança, ou registra **e** marca a execução como `partial` ou `failed`.
- **Segredos:** `redact` é aplicado no formatador do log, na URL e na mensagem de cada tentativa, no metadado da captura, no diagnóstico e em qualquer texto de erro mostrado na tela.

```python
import re

_QUERY = re.compile(r"(?i)([?&](?:api_?key|api_token|token|userid|registrationkey)=)[^&\s\"']+")


def redact(text: str, secrets: tuple[str, ...]) -> str:
    """Remove chaves de um texto. Aplicar ANTES de gravar em log, metadado, estado ou tela."""
    for secret in sorted((s for s in secrets if len(s) >= 6), key=len, reverse=True):
        text = text.replace(secret, "***")
    return _QUERY.sub(r"\1***", text)
```

- **`gii diagnose`** grava `logs/diagnostico_<data>.md` com versões, configuração sem segredos, estado dos termos, últimas execuções e últimos erros. É o texto a colar quando pedir ajuda.
- **`gii logs --last-error`** mostra o último erro completo.

---

## 10. Fase 1: informação e carteira

Cada etapa é uma branch `etapa/E<n>-<nome>` e um PR.

| Etapa | Nome | Você passa a ter |
|---|---|---|
| E0 | Fundação | O app abre, com tema, ajuda e diagnóstico |
| E1 | Cofre, termos e primeiras capturas | **A captura começa a acumular histórico** |
| E2 | Rotina diária, CVM e backup | Captura automática e cópia de segurança |
| E3 | Banco e Explorador | Viagem no tempo sobre os dados capturados |
| E4 | Boletim semanal | Boletim automático, reabrível |
| E5 | Preços | **Em espera** (seção 18): exigia cadastro e chaves |
| E6 | Carteira | Valor, exposições e simulação de aporte |
| E7 | Dossiê e fechamento | Dossiê para IA e versão `v0.1.0` |

A captura vem antes do banco de propósito: versão perdida não volta, e o banco pode ser construído depois a partir dos brutos.

---

### E0. Fundação

**Objetivo.** App executável, com configuração, relógio, log e diagnóstico.

**Arquivos.** `core/` completo, `cli.py`, `ui/app.py`, `ui/theme.py`, `ui/components.py`, `ui/views/inicio.py`, `ui/views/ajuda.py`.

**Comportamento**
- `core/paths.py`: `project_root()` encontra a raiz pela pasta que contém `pyproject.toml`; nos testes, a raiz é informada. `inside(root, path)` devolve o caminho resolvido ou levanta `PathOutsideRoot`.
- `core/config.py`: lê `configs/*.yaml` e `.env` com Pydantic. Campo desconhecido ou ausente gera mensagem em português com o arquivo e o campo. Chave ausente não é erro: só desliga a fonte que precisa dela.
- `core/clock.py`: `Clock.now()` devolve instante com fuso UTC. `FixedClock` para testes.
- `core/logs.py` e `core/redact.py`: seção 9.
- Ative o comando `gii` no `pyproject.toml` (a linha já está lá, comentada). `python -m gii.cli` também precisa funcionar, porque é assim que `atualizar_dados.bat` chama.
- Comandos: `gii version`, `gii diagnose`, `gii logs --last-error`.
- Telas: **Início**, com a lista de passos (termos, backup, chaves, primeira atualização, carteira) marcados como pendentes, e **Ajuda e auditoria**, com glossário, versões e botão de diagnóstico.
- `iniciar_gii.bat` já existe no kit e passa a abrir o app.

**Testes obrigatórios**
1. `inside(root, "dados/x")` funciona; `inside(root, "../fora")` e um caminho absoluto externo levantam `PathOutsideRoot`.
2. YAML com campo escrito errado gera mensagem que cita arquivo e campo.
3. Dois processos registram 200 linhas cada um ao mesmo tempo: dois arquivos, 200 linhas válidas em cada.
4. T13 e T14 (parte do relógio).
5. `gii diagnose` com uma chave falsa no ambiente não mostra a chave.
6. `AppTest` abre as duas telas sem exceção, e as duas têm `explain_box`.

**Aceite (você)**
1. Rode `rodar_testes.bat`: verde.
2. Abra `iniciar_gii.bat`: o app aparece em português. Troque entre claro e escuro no menu.
3. Em Ajuda, clique em **Gerar diagnóstico** e abra o arquivo em `logs/`.

**Fora desta etapa:** qualquer acesso à internet e qualquer banco.

---

### E1. Cofre, termos e primeiras capturas

**Objetivo.** Começar a guardar o que se sabe em cada data, dentro dos termos.

**Arquivos.** `data/vault.py`, `data/state.py`, `sources/base.py`, `http.py`, `registry.py`, `terms.py`, `runner.py`, `bcb.py`, `tesouro.py`, `nefin.py` (só `plan`), `report/health.py`, `ui/views/fontes.py`, `ui/views/saude.py`.

**Comportamento**
- Fontes: `bcb_sgs`, `bcb_focus`, `tesouro_direto`, `nefin_factors`.
- Comandos: `gii terms list`, `gii terms ack <fonte>`, `gii fetch <fonte>`, `gii update`.
- `gii update`:
  1. Pega a trava `dados/estado/update.lock`. Se já houver uma atualização, avisa e sai com código 3.
  2. Para cada fonte liberada, executa os recursos que estão na hora (6.1). Falha em um recurso não interrompe os outros.
  3. Registra tentativas e execução. Sai com 0 (`ok`) ou 1 (`partial` ou `failed`). Sem nenhuma fonte liberada, avisa e sai com 0.
- `gii fetch <fonte>` ignora a periodicidade, mas respeita os termos, o intervalo e a cota.
- `report/health.py` calcula, a partir dos registros e com um `known_at` informado: última verificação, última novidade, falhas seguidas e atraso. Há **atraso** quando a última verificação passou de 4 dias (`diaria`), 10 dias (`semanal`) ou 40 dias (`mensal`).
- Confirme nome e unidade das séries do SGS marcadas com `conferido: false` na página `https://dadosabertos.bcb.gov.br` de cada uma e corrija o catálogo no PR.

**Testes obrigatórios**
1. T3 (no cofre), T6, T12 e T16.
2. Resposta 200 com HTML no lugar de JSON: `failed`, nada gravado em `dados/brutos/`, trecho no log.
3. 429 com `Retry-After: 2`, depois 200: uma captura, `requests` igual a 2.
4. 500 quatro vezes: `failed`, execução `partial` se outra fonte funcionou, `failed` se nenhuma.
5. 404: uma só tentativa.
6. Todos os estados da tabela de 6.2, inclusive endereço dos termos alterado depois do aceite.
7. Relógio fixo: recurso `day` já verificado hoje não é baixado de novo; no dia seguinte é. Recurso `week` verificado no domingo volta na segunda. Na mesma fonte, o recurso que falhou é tentado de novo e o que deu certo, não.
8. Duas chamadas simultâneas de `gii update`: a segunda sai com código 3.
9. SGS desde 2000 gera janelas de no máximo 10 anos, sem buraco nem sobreposição.
10. Relógio atrasado em relação à última captura: erro claro, nada sobrescrito.

**Aceite (você)**
1. Em **Fontes e termos**, abra os termos do Banco Central, responda às perguntas e confirme.
2. Em **Saúde dos dados**, clique em **Atualizar agora** e veja a captura aparecer.
3. Repita com Focus, Tesouro e NEFIN, se concordar com os termos de cada um.
4. Clique em **Atualizar agora** de novo: nada é baixado outra vez.

**Fora desta etapa:** interpretar o conteúdo dos arquivos.

---

### E2. Rotina diária, CVM e backup

**Objetivo.** A captura roda sozinha e tem cópia de segurança.

**Arquivos.** `sources/cvm.py` (só `plan`), `data/backup.py`, melhorias em `report/health.py` e nas telas.

**Comportamento**
- `cvm_informe_diario` e `cvm_cadastro`, conforme 6.4. `cvm_dfp`, `cvm_itr` e `cvm_cda`: só se você ligar.
- `gii backup`, `gii restore <pasta>` e `gii purge <fonte>`, conforme 5.9. O `gii update` faz o backup ao final, uma vez por dia, se `GII_BACKUP_DIR` estiver preenchido. A parte de `restore` e `purge` que mexe no banco entra na E3.
- **Espaço:** ao passar de 80% de `limite_disco_gb`, a tela avisa. Ao chegar a 100%, a captura **para e avisa**. Nada é apagado sozinho.
- **Avisos visíveis:** faixa no topo de todas as telas quando houver fonte atrasada, três falhas seguidas, backup com mais de 7 dias ou não configurado, ou espaço perto do limite.
- **Agendamento:** escreva no `README.md` o passo a passo do Agendador de Tarefas do Windows para rodar `atualizar_dados.bat` todo dia às 20h, com a opção de executar assim que possível após um início perdido.

**Testes obrigatórios**
1. Backup em pasta vazia copia tudo; repetir não copia nada.
2. Registro local menor que o do backup: para, avisa e não toca no backup.
3. Arquivo copiado com conteúdo diferente do SHA-256: falha com aviso.
4. Pasta de backup dentro da pasta do GII: recusada.
5. `restore` com `dados/brutos` não vazia: recusado.
6. `purge` com nome digitado errado: nada acontece. Certo: some daqui e do backup, e `expurgos.jsonl` guarda os códigos.
7. Limite de disco atingido: a captura não roda e a tela mostra o motivo.
8. O plano da CVM em 04/01/2027 pede dezembro de 2026 e janeiro de 2027. Se o arquivo de janeiro ainda não existir (404), registra `not_published`, a execução continua `ok` e ele é tentado de novo no dia seguinte.

**Aceite (você)**
1. Escreva `GII_BACKUP_DIR=` com uma pasta sua no `.env`, rode `gii backup` e confira os arquivos.
2. Siga o passo a passo do Agendador e, no dia seguinte, veja a execução em **Saúde dos dados**.

---

### E3. Banco e Explorador

**Objetivo.** Transformar brutos em séries e permitir a viagem no tempo.

**Arquivos.** `data/schema.sql`, `data/db.py`, `data/normalize.py`, `data/asof.py`, `data/quality.py`, `parse` de `bcb.py` e `tesouro.py`, `ui/views/explorador.py`.

**Comportamento**
- Seções 5.4 a 5.6 e 5.8, com o código de referência. `gii rebuild` refaz o banco. `gii update` passa a normalizar depois de capturar, `restore` termina reconstruindo e `purge` apaga também as linhas do banco.
- **Explorador:** escolha da série; gráfico; barra "o que o GII sabia em"; comparação com o que se sabe hoje; lista de versões de um período; painel de origem com botão para baixar o bruto.
- Série sem captura antes da data escolhida mostra o texto de 5.3, não um gráfico vazio.

**Testes obrigatórios**
1. T1 a T5, T7 a T9, T11 e T14 (parte do banco).
2. Falha de leitura no meio: as capturas seguintes são lidas; aumentar `parser_version` relê tudo e o resultado é igual ao de quem nunca falhou.
3. Captura antiga que aparece depois (backup restaurado): a fonte é refeita e a ordem fica certa.
4. `0,45` vira `0.45`; `01/11/2026` em série mensal vira o período de 01/11 a 30/11/2026.
5. Período que some na captura seguinte: valor mantido e aviso `periodo_ausente`.
6. Na tela, mudar a data muda o valor mostrado, com dados de exemplo.
7. Arquivo do Tesouro em tamanho real, gerado com 250 mil linhas: a segunda leitura, com uma linha alterada, grava uma linha e termina em até 15 segundos. Nesta revisão levou 2 segundos; um ano de capturas diárias deve levar cerca de 10 minutos para reconstruir.

**Aceite (você)**
1. Abra o **Explorador**, escolha a meta Selic e confira o último valor no site do Banco Central.
2. Mova a data para antes da primeira captura: a tela explica que o GII ainda não capturava.
3. Apague `dados/gii.duckdb`, rode `gii rebuild` e veja tudo de volta.

---

### E4. Boletim semanal

**Objetivo.** O primeiro produto pronto: um resumo da semana que reabre exatamente como foi publicado.

**Arquivos.** `report/bulletin.py`, `report/svg.py`, `report/templates/`, `ui/views/boletins.py`.

**Semana e corte.** A semana é a ISO, de segunda a domingo, no horário de São Paulo. O corte é o último instante do domingo:

```python
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

SAO_PAULO = ZoneInfo("America/Sao_Paulo")


def week_cutoff(iso_year: int, iso_week: int) -> datetime:
    """Último instante do domingo da semana ISO em São Paulo, convertido para UTC."""
    next_monday = date.fromisocalendar(iso_year, iso_week, 1) + timedelta(days=7)
    return datetime.combine(next_monday, time.min, SAO_PAULO).astimezone(UTC) - timedelta(
        microseconds=1
    )
```

**Comportamento**
- `gii update` gera sozinho o boletim de cada semana **já encerrada** que teve ao menos uma verificação bem-sucedida e ainda não tem boletim. Semana sem nenhuma verificação entra na saúde dos dados como **semana perdida**, sem boletim.
- Cada valor é o conhecido no corte. A **variação** compara com o conhecido no corte da semana anterior, recalculado pelos dados. Não depende de outro boletim existir. Na primeira semana, mostra "sem comparação".
- Conteúdo:
  1. **Resumo:** meta Selic, CDI, dólar, IPCA do mês e em 12 meses, IGP-M, IBC-Br; medianas do Focus para o ano corrente e o seguinte; taxa de compra do Tesouro Prefixado com vencimento mais próximo de 3 anos e do IPCA+ mais próximo de 10 anos.
  2. **Números revisados na semana:** períodos antigos cujo valor mudou, com antes e depois.
  3. **Saúde dos dados** no corte: fontes atrasadas, falhas, semanas perdidas.
  4. **Fontes, atribuições e limites.**
- **Sem sinal, sem recomendação e sem causa atribuída.**
- Saída em `resultados/boletins/<ano>-S<semana>/`: `boletim.html`, `boletim.md` e `manifesto.json` (corte, SHA-256 dos dois arquivos, `code_version`, capturas usadas e data de geração). A data de geração fica **só** no manifesto.
- Gráficos são **SVG próprio** embutido no HTML. O Plotly gera um código aleatório a cada vez e acrescenta quase 5 MB.
- Boletim publicado não muda. `gii bulletin --republish 2027-S03` cria `2027-S03-r2` ao lado do original.
- Dado de fonte com `redistribuicao: proibida` só aparece como percentual arredondado a uma casa.

**Testes obrigatórios**
1. T12 e T15.
2. `week_cutoff(2027, 3)` é `2027-01-25 02:59:59.999999` em UTC; a semana 53 de 2026 termina em 03/01/2027.
3. Rodar duas vezes na mesma semana não cria nem altera boletim.
4. Computador desligado por três semanas: gera o boletim da última semana com captura e registra as outras como perdidas.
5. Um valor antigo corrigido na semana aparece em "Números revisados", com antes e depois.
6. Boletim alterado à mão é acusado na tela, pelo SHA-256.
7. Abrir um boletim antigo não consulta o banco.

**Aceite (você)**
1. Rode `gii update` numa segunda-feira e abra **Boletins**.
2. Compare dois números com os sites de origem.
3. Abra o HTML fora do app, sem internet.

---

### E5. Preços

> **Em espera desde a versão 1.3.** Você preferiu não se cadastrar em nenhuma fonte. Os preços vêm como descrito na seção 18, na E6. Esta etapa só volta se você pedir.

**Objetivo.** Preços diários do que você acompanha, com a base de ajuste sempre declarada.

**Arquivos.** `sources/massive.py`, `sources/brapi.py`, `data/calendars.py`, `calc/returns.py`, `ui/views/precos.py`.

**Comportamento**
- Ativos capturados: a lista `acompanhar` de `configs/app.yaml`. Na E6 entram também os da carteira.
- `calendars.py`: `exchange-calendars`, `XNYS` para `.US` e `BVMF` para `.SA`. Funções `is_session`, `session_close_utc` e `sessions_between`.
- Massive e brapi, conforme 6.4, com o intervalo e a cota de 6.1. Em dia sem pregão, `plan` não pede `_recente`. Com 900 requisições por mês, cabem cerca de 35 ativos brasileiros; acima disso, a tela avisa antes de começar. Proporção do desdobramento é `ações depois / ações antes`.
- `calc/returns.py`: `daily_returns(...)` escolhe `total_return` se houver eventos; senão `split`; e recusa quando a base é `desconhecida`. O resultado sempre informa a base usada.
- **Confirmar a base da brapi:** `gii prices check PETR4.SA` captura o ativo, se ainda não houver bruto, e mostra `close` e `adjustedClose` em volta de uma data de provento conhecida. Quem implementa leva o resultado a você e, com seu acordo, muda `base_ajuste` no catálogo por PR. O programa não altera o catálogo.

**Testes obrigatórios**
1. T10.
2. Preços 100, 100, 50 com desdobramento 2 para 1 no terceiro dia: base `split` dá 50, 50, 50.
3. Preços 100, 100, 95 com provento de 5 no terceiro dia: `total_return` dá 95, 95, 95; `split` mantém 100, 100, 95. Dois proventos, de 3 e 2, no mesmo dia dão o mesmo resultado.
4. Preços 100, 100, 48 com desdobramento 2 para 1 e provento de 2 no mesmo dia: `total_return` dá 48, 48, 48.
5. Provento corrigido de 1,00 para 1,50 numa captura posterior: antes dela vale 1,00; depois, 1,50, e nunca 2,50.
6. Capturar às 15h de um pregão descarta a barra do dia; às 20h, guarda.
7. Base `desconhecida`: último preço aparece; retorno é recusado com a mensagem de 5.7.
8. Cota da brapi em 900 de 1.000: a fonte para com `quota` e a tela avisa.
9. Massive respeita 13 segundos entre requisições, com relógio simulado.

**Aceite (você)**
1. Crie as chaves da Massive e da brapi, coloque no `.env` e aceite os termos. Antes, **pergunte à brapi se pode guardar os dados**.
2. Compare o último preço de dois ativos com o da sua corretora.

---

### E6. Carteira

**Objetivo.** Mostrar quanto você tem, onde está concentrado e o que muda com um aporte.

**Arquivos.** `portfolio/loader.py`, `portfolio/valuation.py`, `portfolio/simulate.py`, `calc/exposure.py`, `calc/risk.py`, `sources/price_files.py`, `sources/quotes.py`, `ui/views/carteira.py`.

**Arquivo de entrada (CSV)**

| Coluna | Obrigatória | Exemplo |
|---|---|---|
| `ticker` | Sim | `PETR4`, `SPY`, `Tesouro IPCA+ 2035`, `CDB Banco X` |
| `quantidade` | Sim | `100` |
| `moeda` | Sim | `BRL` ou `USD` |
| `classe` | Sim | `acao`, `etf`, `fii`, `bdr`, `tesouro`, `renda_fixa`, `fundo`, `caixa`, `outro` |
| `setor` | Não | `Energia` |
| `custo_medio` | Não | `31,20` |
| `corretora` | Não | `Corretora A` |
| `valor_atual` e `data_valor` | Não, mas sempre juntas | `10500,00` e `2027-01-15` |

**Comportamento**
- Aceita separador `,` ou `;`, vírgula ou ponto decimal, e UTF-8 ou Windows-1252. Erro cita linha, coluna e correção sugerida.
- Cada envio vira uma versão nova em `dados/carteira/`, com a data a partir da qual vale. Nada é sobrescrito. A viagem no tempo usa a versão válida na data.
- `acao`, `etf`, `fii` e `bdr` em BRL viram `<ticker>.SA`; em USD, `<ticker>.US`. Os preços vêm como na seção 18.
- **Valor da posição**, na primeira opção que servir: `caixa` vale a própria quantidade; `valor_atual` informado, com a data à vista; Tesouro Direto pelo `pu_venda` do título com aquele nome e ano (se houver mais de um vencimento no ano, pede a data completa; Renda+ e Educa+ sempre pedem, porque o ano do nome não é o do vencimento); último preço consultado na hora, se a data for hoje; último fechamento dos arquivos baixados, com até 10 dias; senão, **"sem preço"**.
- Ativo que nenhuma fonte trouxer: a tela oferece um botão que abre a página dele no Yahoo, no seu navegador, e você informa `valor_atual`. O programa não lê o Yahoo.
- Posição sem preço nunca é avaliada pelo custo. A tela mostra quantas ficaram de fora e que os percentuais valem só para a parte com preço.
- Câmbio: `bcb_sgs:1`, último valor conhecido, com a data à vista.
- **Exposições:** por ativo, classe, moeda e setor (`não informado` quando vazio). **Concentração:** soma dos quadrados dos pesos (HHI), número efetivo de ativos (`1 / HHI`) e os cinco maiores. **Correlação:** só entre ativos com 60 pregões em comum; senão, "histórico insuficiente".
- **Simulação de aporte:** valor em reais e distribuição definida por você, somando 100%. Mostra pesos e concentração antes e depois. Não grava nada e não sugere o que comprar.
- O boletim ganha a seção **Carteira**, só com percentuais, se `incluir_carteira` for verdadeiro. Entram caixa, valores informados e Tesouro. Preço consultado na hora ou lido de arquivo não entra, porque não é guardado e o boletim não poderia ser refeito igual (T15).

**Testes obrigatórios**
1. Três posições de 50, 30 e 20: HHI 0,38 e número efetivo 2,63.
2. 10 ações a US$ 100 com dólar a 5,00 e R$ 5.000 em caixa: 50% em cada moeda.
3. CSV com `;` e vírgula decimal em Windows-1252 é lido certo; coluna trocada gera mensagem com a linha.
4. `valor_atual` sem `data_valor` é recusado.
5. Posição sem preço aparece à parte e não altera os percentuais das demais.
6. Duas versões da carteira: a data escolhida usa a versão certa.
7. Aporte de R$ 1.000 em um ativo muda os pesos como na conta à mão e não grava nada.
8. "Tesouro IPCA+ 2035" com dois vencimentos em 2035 pede a data completa.

**Aceite (você)**
1. Envie sua carteira real. Confira o total com o das corretoras, posição por posição.
2. Simule um aporte e veja a concentração mudar.

---

### E7. Dossiê e fechamento da fase 1

**Objetivo.** Levar a informação do GII para uma IA, com segurança, e fechar a primeira versão.

**Arquivos.** `report/dossier.py`, `ui/views/ajuda.py` completa, `README.md`.

**Comportamento**
- `gii dossier`, ou o botão em **Boletins** e **Carteira**, grava `resultados/dossies/<data>_dossie.md` com:
  1. Instruções para a IA: usar só os números do arquivo, separar fato, inferência e hipótese, apresentar evidência contrária e dizer quando faltar dado.
  2. Indicadores do último corte, com fonte, data e variação.
  3. Carteira em percentuais. Valores em reais só se você marcar a opção.
  4. Lacunas conhecidas e espaço para sua pergunta.
- **Só entram valores de fonte com `redistribuicao: livre`.** De brapi, B3 e Stooq entram apenas os percentuais da carteira.
- A tela lembra que o conteúdo sairá do seu computador quando você o colar em outro serviço.
- Ajuda e auditoria completa, `README.md` revisado, percurso inteiro com dados de exemplo e tag `v0.1.0`.

**Testes obrigatórios**
1. T12 com o dossiê.
2. Nenhum preço de brapi, B3 ou Stooq aparece no dossiê, procurando pelos valores.
3. Percurso automático: pasta vazia, aceite, captura simulada, banco, boletim, carteira, dossiê, backup e restauração, sem erro.

**Aceite (você)**
1. Gere o dossiê, leia inteiro e só então cole numa IA.
2. Use o GII por algumas semanas antes do ponto de decisão.

**Ponto de decisão da fase 2.** Responda em `docs/DECISOES.md`:
- O boletim mudou alguma decisão sua?
- A captura rodou sem semanas perdidas?
- Vale investir tempo em testar sinais, sabendo que a chance de aprovação é pequena?

---

## 11. Fase 2: sinais e demais fontes

**Só comece depois do ponto de decisão da E7.**

| Etapa | Nome | Você passa a ter |
|---|---|---|
| E8 | Fatores e tela Sinais | O estado atual do sinal, sem desempenho |
| E9 | Laboratório | O teste do primeiro sinal, com decisão |
| E10 | Brasil | Curva aproximada de juros e captação de fundos |
| E11 | EUA e posicionamento | Macro dos EUA e posições em futuros |
| E12 | Detecção e teses | O que mudou e registro de hipóteses |
| E13 | Acompanhamento e fechamento | Sinal aprovado seguido com dados novos e versão `v0.2.0` |

E10, E11 e E12 não dependem do resultado da E9.

### 11.1 Regra para dados históricos

A viagem no tempo normal só conhece o que o GII capturou. Um teste sobre 25 anos precisa de outra pergunta: "o que um observador poderia saber na época?". Isso só é permitido em `validation/`, pela função `history_for_test(con, series_ids, until, captured_until)`, e depende do campo `uso_historico` da fonte:

| `uso_historico` | Quando se aplica | Dado do dia `d` é usado a partir de |
|---|---|---|
| `mercado` | Séries calculadas com preços de fechamento, como as do NEFIN | O pregão seguinte a `d` |
| `vintages` | Fonte oficial que publica as versões de cada época, como o Fed da Filadélfia | O dia seguinte a `published_at` |
| `nenhum` | Todo o resto, inclusive séries macro revisadas | Nunca: a função recusa |

- `captured_until` congela o conjunto de capturas usado. Experimento repetido com o mesmo valor e o mesmo código dá o mesmo resultado.
- Todo resultado mostra o rótulo **"teste histórico: a série usada é a versão revisada de hoje"**.

### 11.2 Experimento A0: momentum com risco gerenciado no Brasil

**Pergunta.** Ajustar o tamanho da posição pela volatilidade recente deixa o momentum brasileiro com ganho líquido, já descontados mercado, tamanho, valor e iliquidez?

| Item | Definição |
|---|---|
| Dados | NEFIN, versão ponderada por valor, diária, desde 02/01/2001 |
| Ativo | Fator WML: carteira teórica comprada nas ações que mais subiram e vendida nas que mais caíram |
| Peso | `0,12 / volatilidade` dos últimos 126 pregões, no máximo 2. Definido no primeiro pregão do mês, só com retornos até o pregão anterior |
| Custos | 0,20% por lado; troca de 40% de cada ponta por mês; aluguel de 2% ao ano na ponta vendida. **Premissas declaradas, sem fonte** |
| Referência | Zero. A carteira se financia sozinha, então o retorno já é excedente. O momentum simples (peso 1) aparece ao lado, para comparação |
| Controle | Regressão semanal em Rm−Rf, SMB, HML e IML. **WML fica fora:** controlar momentum por momentum apagaria o que se quer medir |
| Série avaliada | Retorno semanal líquido menos o que os quatro fatores explicam |
| Desenvolvimento | Do primeiro mês com 126 pregões de histórico (por volta de agosto de 2001) até dezembro de 2020 |
| Período reservado | De janeiro de 2021 em diante, oculto até a abertura |

Os valores ficam em `configs/experimento.yaml`. Retornos semanais são os diários compostos dentro da semana ISO.

```python
import pandas as pd


def _month_starts(index: pd.DatetimeIndex) -> pd.Series:
    month = pd.Series(index.to_period("M"), index=index)
    return month.ne(month.shift())


def managed_weights(wml: pd.Series, target_vol: float, window: int, cap: float) -> pd.Series:
    """Peso do mês, definido no 1º pregão só com retornos até o pregão ANTERIOR."""
    vol = wml.pow(2).rolling(window).mean().pow(0.5) * 252**0.5
    weight = (target_vol / vol).clip(upper=cap).shift(1)
    return weight.where(_month_starts(wml.index)).ffill()


def net_returns(
    wml: pd.Series,
    weight: pd.Series,
    side_cost: float,
    turnover: float,
    borrow_year: float,
    stress: float = 1.0,
) -> pd.Series:
    """Retorno diário líquido da carteira. stress=2 dobra todos os custos."""
    w = weight.fillna(0.0)
    resize = 2 * w.diff().abs().fillna(w)  # mudança de tamanho, duas pontas
    renewal = (4 * turnover * w).where(_month_starts(w.index), 0.0)  # vende e compra em cada ponta
    cost = side_cost * (resize + renewal) + borrow_year / 252 * w
    return (w * wml - stress * cost)[weight.notna()]
```

**O que A0 não é.** WML não é um produto que se compra, e o aluguel de ações pode custar mais do que a premissa. Aprovar A0 mostra que o método se sustenta nos dados, **não** que você deva comprar algo. Uma versão investível fica no backlog.

### 11.3 Como o teste acontece

1. **Escolha a regra** em `experimento.yaml`, antes de tudo. Com `regra: null`, o registro é recusado.
2. **`gii exp register`** congela a configuração, o código, as capturas usadas e a hora. Mesma configuração devolve o mesmo registro.
3. **`gii exp run <id>`** calcula só o desenvolvimento. A execução entra na conta de tentativas da família `momentum_br`.
4. **`gii exp open <id>`** abre o período reservado, com confirmação digitada, só se no desenvolvimento o ganho for positivo e `t ≥ 1,0`. As estatísticas finais usam o período **inteiro**.
5. O período reservado é aberto **uma vez por família**. Depois disso, novas configurações da mesma família ainda rodam, mas o portão `estatistica` falha com o motivo "período reservado já usado", e o resultado só pode ser "contexto" ou "descartado".

| Regra | Exige | Aprova um sinal sem valor | Aprova um sinal modesto (Sharpe 0,3) | Aprova um sinal bom (Sharpe 0,5) |
|---|---|---|---|---|
| `rigida` | `t ≥ 3,0` e DSR ≥ 0,95 | 0,1% das vezes | 7% | 33% |
| `moderada` | DSR ≥ 0,95 | 3% das vezes | 34% | 72% |

- As chances vêm de simulação com dados artificiais, uma única configuração e todos os testes estatísticos juntos, inclusive a robustez. O Sharpe é o verdadeiro, já descontados os custos e os quatro fatores.
- O limite `t ≥ 3` foi proposto na literatura para **novos** fatores; momentum é conhecido há décadas. A decisão é sua.
- **Os custos pesam muito.** Com peso 1, as premissas somam cerca de 6% ao ano: 3,8% de troca de ações e 2% de aluguel. Confira esses números antes de registrar.

**Ganho** é o termo constante da regressão (alfa). **Estatística t:** desse ganho, com erro-padrão Newey–West de 8 defasagens. A mesma regressão produz a série avaliada: o ganho mais o resíduo de cada semana.

**DSR** (Bailey e López de Prado, 2014), sobre a série avaliada, em Sharpe semanal. `trial_sharpes` recebe um valor por configuração já rodada na família, medido no desenvolvimento, inclusive a atual:

```python
import math

import numpy as np
from scipy.stats import kurtosis, norm, skew

EULER = 0.5772156649015329


def deflated_sharpe(returns: np.ndarray, trial_sharpes: list[float]) -> float:
    """returns: por período, sem sobreposição. trial_sharpes: um por configuração já testada."""
    n, t = len(trial_sharpes), len(returns)
    sr = returns.mean() / returns.std(ddof=1)
    if n <= 1:
        sr0 = 0.0  # caso à parte: a fórmula daria menos infinito
    else:
        spread = float(np.std(trial_sharpes, ddof=1))
        sr0 = spread * ((1 - EULER) * norm.ppf(1 - 1 / n) + EULER * norm.ppf(1 - 1 / (n * math.e)))
    g3, g4 = skew(returns), kurtosis(returns, fisher=False)
    return float(
        norm.cdf((sr - sr0) * math.sqrt(t - 1) / math.sqrt(1 - g3 * sr + (g4 - 1) / 4 * sr**2))
    )
```

**Medidas mostradas:** ganho anualizado, volatilidade, Sharpe, t, DSR, maior queda, pior ano, giro, custo, resultado em seis subperíodos iguais, exposição a cada fator e comparação com o momentum simples.

**Sem validação cruzada combinatória (CPCV).** Numa regra fixa, sem parâmetro ajustado, todos os caminhos do CPCV são idênticos: em teste, os cinco coincidiram. Ela volta ao plano quando houver modelo treinado.

### 11.4 Portões e decisão

| Portão | Passa quando |
|---|---|
| `dados` | Só séries com `uso_historico` diferente de `nenhum`; nenhum peso usa retorno do próprio dia ou posterior |
| `reproducao` | Duas execuções com as mesmas capturas e código dão resultados idênticos |
| `robustez` | O ganho continua positivo com os custos dobrados **e** mantém `t ≥ 1,0` sem as 52 semanas seguidas mais favoráveis |
| `estatistica` | A regra escolhida em 11.3 |
| `llm` | Nenhum dado de entrada foi gerado por IA |
| `termos` | Todas as fontes estão liberadas. Modelo treinado exige `ml_training: yes` |
| `incremental` | Só para sinais de fluxo e posicionamento. Em A0, não se aplica |
| `operacao` | Pelo menos 8 boletins semanais publicados |

**Portões ainda sem resposta.** Antes da abertura, `robustez` e `estatistica` ficam `pendente`. Se o desenvolvimento não atingir o mínimo para abrir, `estatistica` passa a `falhou` e a decisão sai ali mesmo.

**Como calcular a robustez.** Custos dobrados: refaça a regressão com `stress=2`. Semanas favoráveis: retire da série avaliada o bloco de 52 semanas seguidas com a maior soma e recalcule o t do que sobrou.

```python
GATES = (
    "dados",
    "reproducao",
    "robustez",
    "estatistica",
    "llm",
    "termos",
    "incremental",
    "operacao",
)


def decide(gates: dict[str, str], tracking: str, useful: bool) -> str:
    """gates: 'passou' | 'falhou' | 'pendente' | 'nao_se_aplica'. A PRIMEIRA regra que casar vence.
    tracking: 'poucos_dados' | 'coerente' | 'contrariado'."""
    if set(gates) != set(GATES):
        raise ValueError("informe os oito portões")
    if any(gates[g] == "falhou" for g in ("dados", "reproducao", "llm", "termos")):
        return "descartado"
    if any(gates[g] == "falhou" for g in ("robustez", "estatistica", "incremental")):
        return "contexto" if useful else "descartado"
    if any(v != "passou" and v != "nao_se_aplica" for v in gates.values()):
        return "em_validacao"
    return "contrariado" if tracking == "contrariado" else "aprovado_em_acompanhamento"
```

| Resultado | Texto na tela |
|---|---|
| `descartado` | Descartado |
| `contexto` | Só contexto |
| `em_validacao` | Em validação |
| `aprovado_em_acompanhamento` | Aprovado no histórico, em acompanhamento |
| `contrariado` | Contrariado pelos dados novos |

"Útil" (`useful`) é uma marca sua, registrada com justificativa. Não existe o rótulo "promovido": nenhum resultado aqui vira recomendação.

### 11.5 Acompanhamento com dados novos

- Contam as semanas **posteriores ao registro**, com dados capturados depois dele. A configuração está congelada, então o teste é honesto sem gravar posições toda semana.
- A série avaliada das semanas novas usa os coeficientes da regressão histórica, sem recalcular.
- O NEFIN atualiza com meses de atraso. Vinte e seis semanas novas podem levar cerca de dez meses para chegar.
- Com menos de 26 semanas: `poucos_dados`. A partir daí, `contrariado` se a média ficar abaixo do limite inferior; senão, `coerente`.

```python
import numpy as np


def lower_bound(
    history: np.ndarray, weeks: int, block: int = 8, draws: int = 5000, seed: int = 2027
) -> float:
    """5º percentil da média semanal de 'weeks' semanas, por blocos do histórico avaliado."""
    rng = np.random.default_rng(seed)
    n_blocks = -(-weeks // block)
    starts = rng.integers(0, len(history), size=(draws, n_blocks))
    idx = (starts[:, :, None] + np.arange(block)) % len(history)  # bloco circular
    return float(np.quantile(history[idx.reshape(draws, -1)[:, :weeks]].mean(axis=1), 0.05))
```

- **É um teste de operação, não uma prova de retorno.** Com 26 semanas, um sinal sem valor só é acusado em cerca de 8% dos casos. A tela diz isso.

---

### E8. Fatores e tela Sinais

**Objetivo.** Ler o NEFIN e mostrar o estado atual do sinal, sem revelar resultado.

**Arquivos.** `parse` de `nefin.py`, `calc/a0.py`, `validation/history.py`, `ui/views/sinais.py`.

**Comportamento**
- Séries `nefin_factors:<fator>`, em fração. Confirme nomes de colunas no primeiro arquivo real.
- **Sinais** mostra: última data disponível, atraso do NEFIN, volatilidade recente e peso atual. **Não mostra** retorno, Sharpe, gráfico de resultado nem controle para variar parâmetros. Traz o aviso "sinal não validado" até haver decisão na E9.
- Até a abertura do período reservado, as séries do NEFIN **não aparecem no Explorador**: ver o gráfico já seria olhar o resultado.

**Testes obrigatórios**
1. Mudar retornos futuros não muda nenhum peso passado (teste de propriedade).
2. WML constante de 1% ao dia: peso `0,12 / (0,01 × √252)`. Volatilidade muito baixa: peso 2.
3. Custos dobrados reduzem o retorno exatamente no dobro do custo.
4. `history_for_test` recusa fonte com `uso_historico: nenhum`.
5. Com dados de exemplo, calcule à parte o ganho acumulado, o Sharpe e a maior queda: nenhum desses números aparece na tela. O Explorador não lista as séries do NEFIN.

**Aceite (você)**
1. Abra **Sinais** e confirme que não há nenhum número de desempenho.

---

### E9. Laboratório

**Objetivo.** Executar o A0 com regras definidas antes e mostrar a decisão.

**Arquivos.** `validation/registry.py`, `stats.py`, `gates.py`, `decision.py`, `ui/views/laboratorio.py`.

**Comportamento**
- Registros em `dados/estado/experimentos/<id>.json` e resultados em `<id>.resultados.jsonl`, só com acréscimo.
- Antes da abertura, a tela mostra apenas o desenvolvimento e quantas tentativas a família já tem.
- Cada portão aparece com ícone, texto, evidência e limite. A tela sempre traz "O que este resultado não prova".

**Testes obrigatórios**
1. `regra: null` recusa o registro. Mudar um valor depois do registro cria outra configuração; ao rodá-la, o número de tentativas aumenta.
2. DSR com uma configuração é igual ao Sharpe probabilístico contra zero; com mais tentativas, o DSR cai.
3. `decide` devolve exatamente um resultado para todas as combinações de portões; falha em `termos` e em `robustez` ao mesmo tempo dá `descartado`.
4. Ruído puro com 20 sementes fixas: a regra rígida não aprova nenhum.
5. Sinal artificial forte (Sharpe 1,5 antes dos custos, volatilidade de 15% ao ano, 25 anos) com 20 sementes fixas: aprovado pelas duas regras.
6. Abrir o período reservado sem `t ≥ 1,0` é recusado, e a decisão sai como `descartado` ou `contexto`; abrir duas vezes na família é recusado.
7. Nenhum retorno de 2021 em diante aparece em tela ou arquivo de resultado antes da abertura.
8. Restaurar o backup e repetir o experimento dá o mesmo resultado.

**Aceite (você)**
1. Escolha a regra, aprove os custos em `experimento.yaml` e registre.
2. Rode o desenvolvimento, leia os portões e decida se abre o período reservado.

**Se A0 não for aprovado:** é um resultado válido. Registre a conclusão e siga para as etapas que quiser. A parte de acompanhamento da E13 deixa de existir.

---

### E10. Brasil: juros e fundos

**Objetivo.** Usar os arquivos da CVM acumulados desde a E2.

**Arquivos.** `parse` de `cvm.py`, `calc/funds.py`, `calc/curve_br.py`, `ui/views/juros.py`, `ui/views/fundos.py` (telas **Juros do Brasil** e **Fundos**).

**Comportamento**
- **Fundos.** Leitura do informe diário e do cadastro, com os nomes de colunas mapeados **por período** (a CVM mudou `CNPJ_FUNDO` para `CNPJ_FUNDO_CLASSE`, entre outros). Tabelas próprias:

```sql
CREATE TABLE IF NOT EXISTS fund_daily (
  cnpj VARCHAR NOT NULL, subclass VARCHAR NOT NULL,   -- '' quando não há subclasse
  ref_date DATE NOT NULL, net_worth DOUBLE, quota DOUBLE, inflow DOUBLE, outflow DOUBLE,
  holders INTEGER, available_at TIMESTAMP NOT NULL, capture_id VARCHAR NOT NULL,
  PRIMARY KEY (cnpj, subclass, ref_date, available_at)
);
CREATE TABLE IF NOT EXISTS fund_registry (
  cnpj VARCHAR NOT NULL, name VARCHAR, fund_class VARCHAR NOT NULL, is_fund_of_funds BOOLEAN,
  available_at TIMESTAMP NOT NULL, capture_id VARCHAR NOT NULL,
  PRIMARY KEY (cnpj, available_at)
);
```

- Valem as regras de 5.5: grava só o que mudou.
- **Captação líquida** = (captação − resgate) / patrimônio do dia anterior, somada por classe. **Fundos de cotas ficam fora da soma**, para não contar o mesmo dinheiro duas vezes. A tela mostra quanto do patrimônio foi classificado.
- **Juros.** Selic, Focus e uma curva aproximada, por interpolação linear das taxas de compra do Tesouro Prefixado e do IPCA+, com o rótulo fixo **"curva aproximada do Tesouro Direto; não é a ETTJ da ANBIMA"**.

**Testes obrigatórios**
1. T2, T5 e T9 com arquivos da CVM escritos à mão, no formato antigo e no novo.
2. Reapresentação muda o valor sem apagar o anterior, e a viagem no tempo mostra os dois.
3. Fundo de cotas que investe em outro fundo não é somado.
4. Curva conferida à mão com três títulos; o rótulo está presente.

---

### E11. EUA e posicionamento

**Objetivo.** Contexto dos EUA, com fontes permitidas.

**Arquivos.** `sources/bls.py`, `bea.py`, `fed_board.py`, `philly.py` e `cftc.py`, `ui/views/macro_eua.py`, `ui/views/posicionamento.py`.

**Comportamento**
- `bls`, `bea`, `fed_board`, `philly_rtdsm` e `cftc_cot`. Se a etapa ficar grande, separe em E11a (macro) e E11b (posicionamento).
- **Macro EUA** indica quais séries têm versões históricas oficiais e quais só têm as capturas do GII.
- **Posicionamento:** posição líquida por categoria dividida pelo total de contratos em aberto, variação semanal e percentil do histórico.
- Avisos da CFTC sobre reclassificação entram à mão em `dados/estado/rupturas.jsonl`, pela tela, e aparecem no gráfico.

**Testes obrigatórios**
1. Duas versões do mesmo período em `philly_rtdsm`; `history_for_test` usa a da época.
2. Relatório da CFTC com dados de terça só aparece na viagem no tempo a partir da captura, e a tela mostra as duas datas: a de referência e a de divulgação. `history_for_test` recusa a fonte.
3. Todas as atribuições obrigatórias aparecem na tela.
4. Não existe conector para FRED, ALFRED ou ICI.

---

### E12. Detecção e teses

**Objetivo.** Apontar o que mudou e registrar hipóteses que possam ser cobradas depois.

**Arquivos.** `detect/changes.py`, `detect/breadth.py`, `detect/divergence.py`, `thesis/store.py`, `ui/views/mudancas.py`, `ui/views/teses.py`.

**Comportamento**
- **O que mudou:** variação fora do padrão (mais de 3 desvios dos últimos 250 pregões), mudança de volatilidade (a de 20 pregões passa do dobro ou cai abaixo da metade da de 250), amplitude da alta (quantos dos ativos acompanhados subiram na semana) e retorno que sobra depois de descontar o índice do mercado (`BOVA11.SA` ou `SPY.US`). Cada item é um **convite a investigar**, nunca um sinal. "Causa indeterminada" é resposta válida.
- **Teses** em `dados/estado/teses/<id>/v0001.json`: hipótese principal e concorrente, evidência a favor e contra, critério de invalidação, horizonte, referência e fontes. Alterar cria nova versão. No vencimento, três respostas separadas: o cenário ocorreu? o preço reagiu? houve ganho líquido?
- O boletim passa a listar detecções e teses abertas. Os antigos não mudam.

**Testes obrigatórios**
1. Choque artificial de 10% é detectado; série calma, não.
2. Versão antiga da tese continua idêntica depois de uma nova.
3. Tese vencida sem avaliação aparece em destaque.
4. Boletins anteriores à E12 reabrem iguais.

---

### E13. Acompanhamento e fechamento da fase 2

**Objetivo.** Seguir o sinal aprovado com dados novos e fechar a versão.

**Arquivos.** `validation/tracking.py`, ajustes no Laboratório e no boletim, `README.md`.

**Comportamento**
- **Só se houver sinal aprovado na E9:** `validation/tracking.py`, conforme 11.5, com seção no Laboratório e no boletim. Sem sinal aprovado, pule esta parte e registre o motivo.
- Revisão geral, percurso completo com dados de exemplo e tag `v0.2.0`.

**Testes obrigatórios**
1. Só entram semanas posteriores ao registro, com captura também posterior.
2. Com 25 semanas, `poucos_dados`; com 26, há avaliação.
3. Queda artificial forte marca `contrariado`; o texto sobre o limite do teste está presente.
4. O limite inferior é o mesmo a cada execução, com a mesma semente.

---

## 12. Modelo do `PROGRESS.md`

```markdown
## E<n>: <nome> (<data>)
**Status:** concluída | parcial | bloqueada
**Implementado:** ...
**Testado com dados sintéticos:** ...
**Testado com amostras escritas à mão:** ...
**Testado com amostras reais:** ...
**Testado ao vivo:** sim | NÃO (motivo)
**Testado no Windows:** CI | você | NÃO
**NÃO testado:** ...
**Decisões e dúvidas:** ver docs/DECISOES.md
**Pendências para o usuário:** ...
**Como retomar:** ...
```

---

## 13. Fluxo de trabalho

### 13.1 Preparar o ambiente (PowerShell ou CMD)

```powershell
cd C:\dev
git clone https://github.com/ehmafra-cloud/gii.git
cd gii
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -e ".[dev]" -c requirements.lock
copy .env.example .env
rodar_testes.bat
```

No PowerShell, chame o último como `.\rodar_testes.bat`. O resultado deve ser verde.

### 13.2 Pedido padrão de etapa

Troque `E0` pela etapa desejada:

```
Leia CLAUDE.md, PROGRESS.md e, em docs/00_especificacao_implementacao.md, as seções 0.2, 2, 4, 8, 9
e as indicadas para a etapa E0 na tabela da seção 0.2.
Implemente SOMENTE a etapa E0.
1) Mostre um plano de até 10 linhas e espere meu "ok".
2) Trabalhe na branch etapa/E0-fundacao, em commits pequenos em português.
3) Copie o código de referência como está e transforme cada teste obrigatório em teste automático.
4) Rode ruff e pytest até ficar verde e confira o CI no Linux e no Windows.
5) Atualize PROGRESS.md e docs/DECISOES.md, dizendo o que NÃO foi testado.
6) Abra o PR com o roteiro de "Aceite" para eu seguir.
Se algo for ambíguo, errado ou impossível, pare e pergunte. Não registre aceite de termos por mim.
```

### 13.3 Corrigir um erro

```
Leia o diagnóstico mais recente em logs/. Diga o que falhou, com que evidência e o que ainda é incerto.
Escreva primeiro um teste que reproduza o erro, depois a correção mínima, e rode todos os testes.
```

### 13.4 Retomar depois de uma interrupção

```
Leia PROGRESS.md e os últimos commits da branch atual. Diga onde paramos e o que falta.
Continue daí, sem refazer o que já está pronto.
```

### 13.5 GitHub

- Uma branch e um PR por etapa. **Ninguém envia direto para a `main`**, com exceção do kit inicial.
- **Só faça merge com o CI verde.** No plano gratuito do GitHub, a proteção automática da `main` só existe em repositório público. Se o seu for privado, a regra depende de você.
- Repositório **privado** é o recomendado. Seus dados, carteira e chaves ficam fora dele de qualquer forma, pelo `.gitignore`.
- Chaves só no `.env`. O kit traz `.env.example` com os nomes: `GII_BACKUP_DIR`, `MASSIVE_API_KEY`, `BRAPI_TOKEN`, `BLS_API_KEY` e `BEA_API_KEY`. Quem implementa não cria contas nem preenche chaves.

### 13.6 Trabalho em Linux na nuvem

O Claude Code pode rodar em Linux, sem os `.bat` e sem acesso às fontes. Nesse caso:

- Use `python -m ruff check .`, `python -m ruff format --check .` e `python -m pytest`.
- O CI cobre o Windows, menos os `.bat`, o Agendador e a aparência das telas, que dependem de você.
- Testes `live` rodam só no seu computador. Até lá, o `PROGRESS.md` os marca como não testados.

---

## 14. Decisões e tarefas suas

| Quando | O que | Por que só você |
|---|---|---|
| Antes da E0 | Decidir se o repositório fica privado | É sua conta |
| Na E1 | Ler e aceitar os termos de Banco Central, Focus, Tesouro e NEFIN | Nada é capturado sem isso |
| Na E2 | Aceitar os termos da CVM, escolher a pasta de backup e agendar a rotina | Usa cerca de 4 GB por ano no total, mais a cópia |
| Na E6 | Ler os termos e baixar os arquivos da B3 e do Stooq (este **até 31/12/2026**); responder os termos da lista da brapi; preencher a carteira | O programa não baixa arquivos desses sites nem aceita termos por você |
| Depois da E7 | Ponto de decisão da fase 2 | |
| Na E9 | Escolher a regra rígida ou moderada e aprovar as premissas de custo | Mudar depois de ver o resultado invalida o teste |
| Quando quiser | Pedir autorização escrita ao FRED, à ANBIMA, à B3 ou a Kenneth French | Sem ela, seguem bloqueados |

O Claude Code exige assinatura paga ou conta de API; o plano gratuito não o inclui.

**Riscos que continuam**
- Formatos e endereços podem mudar. Cada etapa confirma antes de codificar.
- Com o computador desligado, não há captura, e o que a fonte mudar nesse período se perde.
- O histórico próprio começa no dia da primeira captura. A viagem no tempo só fica interessante depois de algumas semanas.

---

## 15. Fora do escopo (backlog)

Versão investível do sinal, com ETFs ou ações, que exige fonte paga; modelos treinados (A1 a D), com CPCV; leitura de DFP, ITR, CDA e EDGAR; radar de small caps; nowcast, BVAR e modelos de séries temporais; IA dentro do programa; busca em documentos; execução em nuvem; modo com vários usuários.

---

## 16. Relação com a base de conhecimento

| Base V0.3 | Nesta especificação |
|---|---|
| Camada 0, governança | Seções 2, 6.2 e 9 |
| Camada 1, dados | Seções 5 e 6; E1 a E3 e E5 |
| Camada 2, cálculo | E5, E6, E8, E10 e E11 |
| Camada 3, detecção | E12 |
| Camada 4, investigação por IA | Dossiê da E7; o resto no backlog |
| Camada 5, validação | Seção 11; E9 |
| Camada 6, decisão e carteira | E6; centro de decisão no backlog |
| Camada 7, interface e rotina | Seção 7; E2 e E4 |
| Camada 8, memória | Teses da E12 |

**Onde a especificação diverge da base, e vale a especificação:**

| Base V0.3 | Especificação 1.2 |
|---|---|
| FRED, ALFRED e ANBIMA como fontes | Bloqueadas pelos termos de uso |
| ICI e EDGAR como fontes iniciais | Fora do escopo |
| Snapshot diário do informe da CVM | Semanal: a captura diária ocuparia mais de 6 GB por ano |
| Parquet e DuckDB | Brutos em arquivo e DuckDB como índice |
| Qualidade temporal por linha (`timing_quality`) | Relógio único, mais `uso_historico` por fonte |
| Experimento com 15 a 25 instrumentos dos EUA | A0 com fatores do NEFIN, no Brasil |
| CPCV no primeiro teste | Adiado para quando houver modelo treinado |
| Modo sombra de 8 a 12 semanas como portão | Oito boletins como teste de operação e acompanhamento contínuo depois |
| Sinal "promovido" | "Aprovado no histórico, em acompanhamento" |

---

## 17. Mudanças da V1.1 para a V1.2

### 17.1 Erros corrigidos

| # | Problema na V1.1 | Correção | Onde |
|---|---|---|---|
| 1 | Arquivo lido meses depois da captura era datado pelo dia da leitura, e o histórico da CVM se perderia | O dado vale desde o instante da captura | 5.3, T9 |
| 2 | A validação dependia da biblioteca de Kenneth French, oferecida a acadêmicos | NEFIN no lugar; French bloqueada até haver autorização | 6.3, 11.2 |
| 3 | O sinal era testado num universo e confirmado em outro, e a data de corte fixa impedia usar dados novos | Mesma série e mesma configuração; acompanhamento com dados posteriores ao registro | 11.2, 11.5 |
| 4 | A confirmação de 8 semanas quase não filtrava | Virou teste de operação, com o limite escrito na tela. "Promovido" deixou de existir | 11.4, 11.5 |
| 5 | O experimento A0 não estava definido | Ativo, peso, custos, referência, controles, períodos e estatística definidos | 11.2, 11.3 |
| 6 | Se a fonte voltasse a um valor antigo, o GII ficaria preso no errado | Compara só com a última captura | 5.2, T3 |
| 7 | O 1º trimestre sumia quando chegava o acumulado do semestre | O período é o par início e fim | 5.4, 5.6, T4 |
| 8 | Duas capturas no mesmo dia tinham o mesmo caminho | Nome com instante e código do conteúdo | 5.2, T6 |
| 9 | Ler e gravar ao mesmo tempo pela interface dava erro | Uma só trava para as duas operações | 5.8, T11 |
| 10 | A chave de acesso ia para o log e para o banco | Mascarada antes de qualquer gravação; enviada no cabeçalho | 6.1, 9, T12 |
| 11 | Cada aceite de termos reescrevia um arquivo do repositório | Aceites na pasta de dados; o programa não escreve em arquivo do repositório | 5.10, 6.2, T13 |
| 12 | O kit trazia a versão errada da especificação, e a instalação falhava | Kit novo, que instala e termina verde | 0.1, 13.1 |
| 13 | A tela Sinais revelava o período reservado e permitia testar à vontade | Tela sem desempenho, tentativas contadas e abertura única | 11.3, E8, E9 |
| 14 | A regra de dados históricos excluía a própria base do teste, e o controle por fatores anulava o momentum | Regra por fonte (`uso_historico`) e momentum fora dos controles | 11.1, 11.2 |

### 17.2 Lacunas preenchidas

| # | Lacuna na V1.1 | Solução | Onde |
|---|---|---|---|
| 15 | Sem backup | Cópia automática, restauração e teste das duas | 5.9, E2, T8 |
| 16 | Mudar a estrutura do banco perderia o histórico | O banco é derivado e pode ser refeito | 5.1, 5.5, T7 |
| 17 | Recapturas gerariam milhões de linhas repetidas | Grava só o que mudou | 5.5, T5 |
| 18 | Consultas em laço levariam horas | Leitura única e corte em memória | 5.6 |
| 19 | Banco Central sem datas obrigatórias e sem lista de séries | Janelas de até 10 anos e séries no catálogo | 6.4 |
| 20 | Captação por classe sem o cadastro de fundos | `cvm_cadastro` | 6.3, E10 |
| 21 | Amostras reais de fontes restritas em repositório público | Só de fonte com redistribuição livre | 8.3 |
| 22 | Eventos societários duplicavam ao recarregar | Chave única e lista completa por captura | 5.4, 5.7 |
| 23 | Boletim com gráficos não saía idêntico, e a comparação dependia do boletim anterior | SVG próprio; compara os dois cortes | E4, T15 |
| 24 | O CI falhava com o kit sem código | O kit traz um esqueleto que passa nos testes | 0.1 |
| 25 | Nada agendava o boletim | Gerado pelo próprio `gii update` | E4 |
| 26 | A saúde dos dados só ficava completa na E10 | Desde a E1, com avisos em todas as telas na E2 | E1, E2 |
| 27 | Havia situações sem resultado e outras com dois | Função única de decisão, com ordem definida | 11.4 |
| 28 | O estado dos termos podia contradizer as permissões | Estado calculado a partir das respostas | 6.2 |
| 29 | 15 das 19 fontes sem endereço dos termos | Todas têm | 6.3 |
| 30 | Boletins imutáveis contra a obrigação de apagar dados da Massive | Boletim nunca traz dado restrito; o expurgo alcança o backup | 5.9, E4 |
| 31 | Carteira sem setor, sem local para guardar, sem câmbio e sem valor para renda fixa | Colunas opcionais, versões guardadas, dólar PTAX e valor informado por você | E6 |
| 32 | A versão mínima do Streamlit falhava, e o tema claro não tinha cores | Mínimo 1.52 e duas paletas com contraste conferido | 3, 7.1 |
| 33 | O calendário de pregões nascia depois de ser necessário | Criado na E5, onde é usado pela primeira vez | E5 |
| 34 | Dois processos gravavam no mesmo log | Um arquivo por processo | 9 |
| 35 | A proteção da `main` e o Claude Code eram tratados como gratuitos | Limites dos planos descritos | 13.5, 14 |
| 36 | Avisos obrigatórios das fontes sem lugar | Atribuição em toda tela, boletim e dossiê | 6.2 |
| 37 | Medidas pedidas pela base estavam ausentes | Maior queda, giro, subperíodos e exposição a fatores | 11.3 |
| 38 | Fontes sem uso ou restritas no plano | ICI, EDGAR e `yfinance` fora; DFP, ITR e CDA opcionais | 6.3 |
| 39 | O teste de ajuste de preços gravava num documento que o programa não lê | `base_ajuste` no catálogo, alterada por PR | 5.7, E5 |
| 40 | Duas atualizações podiam rodar juntas | Trava de execução | E1 |
| 41 | Itens sem uso: Parquet, pastas vazias, arquivo de versões ignorado, cobertura sem cobrança | Removidos ou ligados ao CI | 3, 4, 8 |

### 17.3 Mudanças de escopo e ordem

- Duas fases, com ponto de decisão entre elas.
- A captura vem antes do banco, para o histórico começar já na E1.
- A carteira passou da E11 para a E6, e o dossiê para IA entrou na E7.
- O CI roda também no Windows.
- O acompanhamento só existe se houver sinal aprovado.

### 17.4 Ajustes encontrados ao escrever esta versão

Não constavam das avaliações anteriores:

- Informe da CVM **semanal**, porque a captura diária passaria de 6 GB por ano.
- **CPCV adiado**, porque numa regra fixa todos os caminhos são idênticos.
- Tentativas somadas **por família** de experimento, para não recomeçar a conta a cada registro.
- Página de erro com status 200 não vira captura.
- Barra de preço de um pregão ainda aberto é descartada.
- Dividendos e desdobramentos vêm de endereços diferentes: vale a última lista conhecida de cada tipo.
- A periodicidade vale por recurso, e não por fonte, para que só o que falhou seja repetido.
- Reconstrução do banco num arquivo novo, trocado no fim.
- Renda+ e Educa+ pedem a data de vencimento, porque o ano do nome é outro.
- Chances de aprovação do sinal medidas por simulação com todos os testes juntos (11.3).
- Séries do NEFIN fora do Explorador até a abertura do período reservado.
- Sinal que não passa nem no desenvolvimento recebe decisão na hora, em vez de ficar "em validação" para sempre.

### 17.5 Correspondência das etapas

| V1.1 | V1.2 |
|---|---|
| E0 Fundação | E0 |
| E1 Base bitemporal | E3 |
| E2 Termos, captura e rotina | E1 e E2 |
| E3 Boletim | E4 |
| E4 Histórico longo e cálculo | E8 |
| E5 Validação | E9 |
| E6 Brasil | E10 |
| E7 EUA e posicionamento | E11 |
| E8 Preços | E5 |
| E9 Detecção e teses | E12 |
| E10 Confirmação prospectiva | E13 |
| E11 Carteira e acabamento | E6 e E7 |
| E12 Nowcast | Backlog |

---

## 18. Mudanças da V1.2 para a V1.3: de onde vêm os preços

Pedido seu, em 30/12/2026: nenhum cadastro, preço de hoje consultado na hora e descartado, e histórico em arquivos baixados por você, com link direto no programa. A E5 fica em espera, e a E6 passa a cuidar dos preços.

### 18.1 As três origens

| Fonte | O que traz | Como chega | O que fica guardado |
|---|---|---|---|
| `brapi_lista` | Último preço da B3 (ações, FIIs, ETFs, BDRs) | O programa consulta ao abrir a Carteira, no máximo a cada 15 minutos | Nada. Fica na memória e é descartado |
| `b3_cotahist` | Fechamento diário da B3, um arquivo por ano | **Você** baixa, pelo botão que abre o link no seu navegador | Só o seu arquivo, na sua pasta |
| `stooq_us` | Fechamento diário de ações e ETFs dos EUA | **Você** baixa na página oficial, aberta pelo botão | Só o seu arquivo, na sua pasta |

### 18.2 Regras

- **O programa nunca faz requisição** à B3, ao Stooq nem ao Yahoo. Ele mostra links, que abrem no navegador. A tela oferece os termos antes dos botões de download.
- Catálogo: `situacao: manual` para as fontes que você baixa; `consulta: na_hora` para a que não é guardada. Nenhuma das duas entra em `gii update`.
- `brapi_lista` exige aceite, com uma pergunta só: se os termos permitem consulta automática. Resposta diferente de "sim" desliga a fonte.
- A consulta pede a **lista inteira** e filtra no seu computador, para a fonte não saber o que você tem. Falha vira aviso na tela e linha no log, sem nova tentativa automática.
- Preço de `brapi_lista`, B3 ou Stooq **nunca** vai para `dados/`, `logs/`, `resultados/`, banco, boletim ou backup. É a exceção à regra de ler dados só por `data/asof.py`: esses preços não têm data de captura e não servem para teste de sinal.
- Para uma data passada, usa-se o fechamento do arquivo até aquela data. A consulta na hora só vale para hoje.

### 18.3 Arquivos

- Exceção à R7, só para leitura. Pasta: `GII_PRICES_DIR` no `.env`; se vazia, `arquivos.pasta` de `configs/app.yaml` (`C:/dados_bolsa`). O programa também procura na pasta Downloads, só pelos nomes exatos. Leitura apenas, sem copiar nem alterar.
- **B3:** `https://bvmf.bmfbovespa.com.br/InstDados/SerHist/COTAHIST_A{AAAA}.ZIP`, um botão por ano, para os últimos cinco. Linhas de 245 posições: tipo 1 a 2 (`01`), data 3 a 10, código 13 a 24, mercado 25 a 27 (só `010`, à vista), fechamento 109 a 121 com duas decimais implícitas, fator de cotação 211 a 217. Arquivo sem a linha final `99` é recusado como incompleto. Preço **sem ajuste**.
- **Stooq:** página `https://stooq.com/db/h/`, linha U.S., coluna Daily, ASCII: arquivo `d_us_txt.zip`. Dentro, um texto por ativo (`spy.us.txt`), com cabeçalho `<TICKER>,<PER>,<DATE>,<TIME>,<OPEN>,<HIGH>,<LOW>,<CLOSE>,<VOL>,<OPENINT>`. Critério de ajuste **não confirmado**, e a tela diz isso. **A oferta termina em 01/01/2027.** Depois disso, o arquivo já baixado serve para o histórico, e o valor atual dos ativos dos EUA precisa ser informado por você.

### 18.4 Risco (`calc/risk.py`)

- Variação em 1 e 12 meses, volatilidade anual (desvio-padrão dos retornos diários do último ano, vezes a raiz de 252, com 60 retornos no mínimo), maior queda e correlação (regra da E6). É variação de preço, **sem dividendos**.
- Preço do dia até 0,6 ou a partir de 1,6 vez o anterior, ou mais de 30 dias sem dados: possível desdobramento ou lacuna. A tela avisa, e a conta recomeça nesse dia.

### 18.5 Testes acrescentados à E6

1. O preço consultado não aparece em nenhum arquivo da pasta do programa.
2. A consulta não envia o código de nenhum ativo.
3. Arquivo da B3: só mercado à vista, com fator de cotação; arquivo cortado vira aviso e não impede os outros.
4. Arquivo do Stooq: ativo certo e colunas conferidas.
5. Preço de arquivo posterior à data escolhida não é usado.

---

## 19. Mudanças da V1.3 para a V1.4

- A pedido seu, as etapas E7 a E13 foram feitas de uma vez, antes do ponto de decisão, para testar tudo junto. O ponto de decisão continua valendo para **usar** a fase 2.
- **BLS** pela API 1.0, sem cadastro, com três anos de histórico. **BEA** segue exigindo chave e fica desligado sem ela.
- **CFTC:** `https://publicreporting.cftc.gov/resource/gpe5-46if.json`, seis contratos. **Fed:** só o pacote de títulos por prazo. **Filadélfia:** `routputMvQd.xlsx` e `pcpiMvMd.xlsx`.
- Tabela `vintages`, para as versões que a própria fonte publica. A versão vale a partir do dia seguinte ao fim do mês do rótulo.
- `fund_daily` e `fund_registry` sem PRIMARY KEY, porque a leitura já garante a chave.
- No boletim, detecções só do dólar e do juro de 10 anos dos EUA, porque preços de ativos não são guardados.
- `gii verify` e `testar_tudo.bat` conferem cada etapa com os dados reais. O roteiro está em `docs/ROTEIRO_DE_TESTES.md`.
