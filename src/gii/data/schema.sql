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

-- Versão 2.0 ----------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS texts (
  kind VARCHAR NOT NULL, ref_date DATE NOT NULL, title VARCHAR NOT NULL, body VARCHAR NOT NULL,
  available_at TIMESTAMP NOT NULL, capture_id VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS statements (        -- balanços da CVM, em reais
  cnpj VARCHAR NOT NULL, kind VARCHAR NOT NULL, ref_date DATE NOT NULL, version INTEGER NOT NULL,
  field VARCHAR NOT NULL, start_date DATE NOT NULL, end_date DATE NOT NULL,
  scope VARCHAR NOT NULL, received DATE NOT NULL, value DOUBLE NOT NULL,
  available_at TIMESTAMP NOT NULL, capture_id VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS share_counts (
  cnpj VARCHAR NOT NULL, ref_date DATE NOT NULL, version INTEGER NOT NULL,
  common BIGINT NOT NULL, preferred BIGINT NOT NULL, treasury BIGINT NOT NULL,
  received DATE NOT NULL, available_at TIMESTAMP NOT NULL, capture_id VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS listings (
  cnpj VARCHAR NOT NULL, ticker VARCHAR NOT NULL, ref_date DATE NOT NULL, security VARCHAR,
  available_at TIMESTAMP NOT NULL, capture_id VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS companies (
  cnpj VARCHAR NOT NULL, name VARCHAR NOT NULL, trade_name VARCHAR, sector VARCHAR,
  status VARCHAR, issuer_status VARCHAR,
  available_at TIMESTAMP NOT NULL, capture_id VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS filings (
  protocol VARCHAR NOT NULL, cnpj VARCHAR NOT NULL, delivered DATE NOT NULL, category VARCHAR,
  subject VARCHAR, link VARCHAR, available_at TIMESTAMP NOT NULL, capture_id VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS insiders (
  cnpj VARCHAR NOT NULL, ref_date DATE NOT NULL, version INTEGER NOT NULL, role VARCHAR NOT NULL,
  bought DOUBLE NOT NULL, sold DOUBLE NOT NULL,
  available_at TIMESTAMP NOT NULL, capture_id VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS fii_monthly (
  cnpj VARCHAR NOT NULL, ref_date DATE NOT NULL, version INTEGER NOT NULL, name VARCHAR,
  isin VARCHAR, segment VARCHAR, mandate VARCHAR, delivered DATE, net_worth DOUBLE, assets DOUBLE,
  quotas DOUBLE, book_quota DOUBLE, dividend_yield DOUBLE, holders DOUBLE,
  available_at TIMESTAMP NOT NULL, capture_id VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS us_tickers (
  cik BIGINT NOT NULL, ticker VARCHAR NOT NULL, name VARCHAR,
  available_at TIMESTAMP NOT NULL, capture_id VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS us_statements (
  cik BIGINT NOT NULL, field VARCHAR NOT NULL, concept VARCHAR NOT NULL,
  start_date DATE NOT NULL, end_date DATE NOT NULL, value DOUBLE NOT NULL,
  available_at TIMESTAMP NOT NULL, capture_id VARCHAR NOT NULL
);
