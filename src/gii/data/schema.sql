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

-- Fase 2 ---------------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS vintages (          -- a própria fonte publica as versões de cada época
  series_id VARCHAR NOT NULL, valid_start DATE NOT NULL, valid_end DATE NOT NULL,
  published_at DATE NOT NULL,                  -- último dia do mês da versão: nunca antes do real
  value DOUBLE NOT NULL, available_at TIMESTAMP NOT NULL, capture_id VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS fund_daily (
  cnpj VARCHAR NOT NULL, subclass VARCHAR NOT NULL,   -- '' quando não há subclasse
  ref_date DATE NOT NULL, net_worth DOUBLE, quota DOUBLE, inflow DOUBLE, outflow DOUBLE,
  holders INTEGER, available_at TIMESTAMP NOT NULL, capture_id VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS fund_registry (
  cnpj VARCHAR NOT NULL, name VARCHAR, fund_class VARCHAR NOT NULL, is_fund_of_funds BOOLEAN,
  available_at TIMESTAMP NOT NULL, capture_id VARCHAR NOT NULL
);
