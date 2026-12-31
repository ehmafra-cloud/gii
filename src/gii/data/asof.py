"""Viagem no tempo (seção 5.6). Única porta de leitura para cálculo, boletim e telas (regra R1)."""

from datetime import date, datetime

import pandas as pd

from gii.core.clock import to_local
from gii.data.db import from_db, to_db

_ASOF = """
SELECT valid_start, valid_end, value, available_at, published_at, capture_id
FROM observations
WHERE series_id = $series_id AND available_at <= $known_at
QUALIFY ROW_NUMBER() OVER (
  PARTITION BY valid_start, valid_end ORDER BY available_at DESC) = 1
ORDER BY valid_start, valid_end;
"""

_VINTAGES = """
SELECT value, available_at, published_at, capture_id
FROM observations
WHERE series_id = $series_id AND valid_start = $valid_start AND valid_end = $valid_end
ORDER BY available_at;
"""


def asof_series(con, series_id: str, known_at: datetime) -> pd.DataFrame:
    """Um valor por período, como o GII conhecia em `known_at`."""
    return con.execute(_ASOF, {"series_id": series_id, "known_at": to_db(known_at)}).df()


def list_vintages(con, series_id: str, valid_start: date, valid_end: date) -> pd.DataFrame:
    """Todas as versões de um período. Só para mostrar na tela, nunca para cálculo."""
    values = {"series_id": series_id, "valid_start": valid_start, "valid_end": valid_end}
    return con.execute(_VINTAGES, values).df()


def first_known(con, series_id: str) -> datetime | None:
    """Quando o GII passou a conhecer a série."""
    query = "SELECT min(available_at) FROM observations WHERE series_id = $id"
    instant = con.execute(query, {"id": series_id}).fetchall()[0][0]
    return from_db(instant) if instant else None


def list_revised(con, series_id: str, known_at: datetime) -> pd.DataFrame:
    """Períodos com mais de uma versão conhecida até `known_at`, do mais recente ao mais antigo."""
    query = """
        SELECT valid_start, valid_end, count(*) AS versions,
               arg_min(value, available_at) AS first_value,
               arg_max(value, available_at) AS last_value
        FROM observations
        WHERE series_id = $id AND available_at <= $known_at
        GROUP BY valid_start, valid_end HAVING count(*) > 1
        ORDER BY valid_start DESC
    """
    return con.execute(query, {"id": series_id, "known_at": to_db(known_at)}).df()


def revised_between(con, before: datetime, after: datetime) -> pd.DataFrame:
    """Períodos já conhecidos em `before` cujo valor conhecido em `after` é outro."""
    query = """
        WITH known AS (
          SELECT series_id, valid_start, valid_end,
                 arg_max(value, available_at) FILTER (available_at <= $before) AS old_value,
                 arg_max(value, available_at) AS new_value,
                 arg_max(capture_id, available_at) AS capture_id
          FROM observations WHERE available_at <= $after
          GROUP BY series_id, valid_start, valid_end
        )
        SELECT k.*, s.source_id, s.name, s.unit FROM known k JOIN series s USING (series_id)
        WHERE old_value IS NOT NULL AND old_value <> new_value
        ORDER BY valid_start DESC, series_id
    """
    return con.execute(query, {"before": to_db(before), "after": to_db(after)}).df()


def latest_by_prefix(con, prefix: str, suffix: str, known_at: datetime) -> pd.DataFrame:
    """Valor atual, em `known_at`, de cada série cujo código começa e termina assim."""
    query = """
        SELECT series_id, valid_start, valid_end, value, capture_id FROM (
          SELECT * FROM observations
          WHERE starts_with(series_id, $prefix) AND ends_with(series_id, $suffix)
            AND available_at <= $known_at AND valid_start <= $today
          QUALIFY ROW_NUMBER() OVER (
            PARTITION BY series_id, valid_start, valid_end ORDER BY available_at DESC) = 1
        )
        QUALIFY ROW_NUMBER() OVER (
          PARTITION BY series_id ORDER BY valid_start DESC, valid_end DESC) = 1
        ORDER BY series_id
    """
    values = {
        "prefix": prefix,
        "suffix": suffix,
        "known_at": to_db(known_at),
        "today": to_local(known_at).date(),
    }
    return con.execute(query, values).df()


def unread_captures(con, known_at: datetime) -> dict[str, int]:
    """Capturas que não puderam ser lidas, por fonte."""
    query = """
        SELECT source_id, count(*) FROM captures
        WHERE error IS NOT NULL AND captured_at <= $known_at GROUP BY 1 ORDER BY 1
    """
    return dict(con.execute(query, {"known_at": to_db(known_at)}).fetchall())


def list_series(con) -> pd.DataFrame:
    query = "SELECT series_id, source_id, name, unit, frequency FROM series ORDER BY name"
    return con.execute(query).df()


def list_warnings(con, series_id: str, known_at: datetime) -> pd.DataFrame:
    """Avisos de qualidade de uma série."""
    query = """
        SELECT c.captured_at, w.kind, w.detail FROM warnings w JOIN captures c USING (capture_id)
        WHERE w.series_id = $id AND c.captured_at <= $known_at ORDER BY c.captured_at DESC
    """
    return con.execute(query, {"id": series_id, "known_at": to_db(known_at)}).df()


def captures_stamp(con) -> str:
    """Muda sempre que o banco lê algo novo. Serve de chave para o cache das telas."""
    query = "SELECT count(*), max(captured_at), max(parser_version) FROM captures"
    return str(con.execute(query).fetchall()[0])


def current_row(series: pd.DataFrame, known_at: datetime) -> pd.Series | None:
    """Valor atual: o do último período que começa até a data de `known_at`.

    A fonte pode trazer datas futuras, como a meta Selic até a próxima reunião do Copom.
    """
    today = pd.Timestamp(to_local(known_at).date())
    started = series[series["valid_start"] <= today]
    return None if started.empty else started.iloc[-1]


def list_all_vintages(con, series_id: str, known_at: datetime) -> pd.DataFrame:
    """Versões que a própria fonte publicou, como capturadas até `known_at`. Só para a tela."""
    query = """
        SELECT valid_start, valid_end, published_at, value FROM vintages
        WHERE series_id = $id AND available_at <= $known_at
        QUALIFY ROW_NUMBER() OVER (PARTITION BY valid_start, valid_end, published_at
                                   ORDER BY available_at DESC) = 1
        ORDER BY valid_start, published_at
    """
    return con.execute(query, {"id": series_id, "known_at": to_db(known_at)}).df()


_FUND_FLOWS = """
WITH daily AS (
  SELECT * FROM fund_daily WHERE available_at <= $known_at
    AND ref_date BETWEEN $since AND $today
  QUALIFY ROW_NUMBER() OVER (PARTITION BY cnpj, subclass, ref_date ORDER BY available_at DESC) = 1
), registry AS (
  SELECT * FROM fund_registry WHERE available_at <= $known_at
  QUALIFY ROW_NUMBER() OVER (PARTITION BY cnpj ORDER BY available_at DESC) = 1
), measured AS (
  SELECT cnpj, ref_date, net_worth, coalesce(inflow, 0) - coalesce(outflow, 0) AS net,
         lag(net_worth) OVER same AS previous, lag(ref_date) OVER same AS previous_date
  FROM daily WINDOW same AS (PARTITION BY cnpj, subclass ORDER BY ref_date)
)
SELECT m.ref_date, r.fund_class, coalesce(r.is_fund_of_funds, FALSE) AS is_fund_of_funds,
       (r.cnpj IS NOT NULL AND r.is_fund_of_funds IS NOT NULL) AS classified,
       sum(m.net_worth) AS net_worth,
       sum(m.net) FILTER (m.previous > 0 AND m.ref_date - m.previous_date <= 10) AS net,
       sum(m.previous) FILTER (m.previous > 0 AND m.ref_date - m.previous_date <= 10) AS previous,
       count(DISTINCT m.cnpj) AS funds
FROM measured m LEFT JOIN registry r USING (cnpj)
GROUP BY ALL ORDER BY m.ref_date, r.fund_class
"""


def asof_fund_flows(con, since: date, known_at: datetime) -> pd.DataFrame:
    """Por dia e classe: patrimônio, captação menos resgate e patrimônio do dia anterior."""
    values = {"since": since, "known_at": to_db(known_at), "today": to_local(known_at).date()}
    return con.execute(_FUND_FLOWS, values).df()


_ASOF_MANY = """
SELECT o.series_id, o.valid_start, o.valid_end, arg_max(o.value, o.available_at) AS value,
       min(o.available_at) AS first_known
FROM observations o SEMI JOIN wanted w ON o.series_id = w.series_id
WHERE o.available_at <= $known_at AND o.valid_start <= $today
GROUP BY ALL ORDER BY o.series_id, o.valid_end
"""


def asof_many(con, series_ids: list[str], known_at: datetime) -> dict[str, pd.DataFrame]:
    """Várias séries de uma vez, como o GII conhecia em `known_at`."""
    con.register("wanted_ids", pd.DataFrame({"series_id": sorted(set(series_ids))}, dtype="str"))
    con.execute("CREATE OR REPLACE TEMP TABLE wanted AS SELECT * FROM wanted_ids")
    values = {"known_at": to_db(known_at), "today": to_local(known_at).date()}
    data = con.execute(_ASOF_MANY, values).df()
    con.unregister("wanted_ids")
    return {name: part.reset_index(drop=True) for name, part in data.groupby("series_id")}


def ids_like(con, prefix: str, suffix: str, known_at: datetime) -> list[str]:
    """Séries com esse começo e esse fim que já tinham algum dado em `known_at`."""
    query = """
        SELECT s.series_id FROM series s
        WHERE starts_with(s.series_id, $prefix) AND ends_with(s.series_id, $suffix)
          AND EXISTS (SELECT 1 FROM observations o
                      WHERE o.series_id = s.series_id AND o.available_at <= $known_at)
        ORDER BY 1
    """
    values = {"prefix": prefix, "suffix": suffix, "known_at": to_db(known_at)}
    return [row[0] for row in con.execute(query, values).fetchall()]


def asof_table(con, table: str, known_at: datetime) -> pd.DataFrame:
    """Última versão conhecida de cada linha de uma tabela própria."""
    from gii.data.normalize import TABLES

    keys, values = TABLES[table]
    columns = ", ".join((*keys, *values))
    query = f"""
        SELECT {columns} FROM {table} WHERE available_at <= $known_at
        QUALIFY ROW_NUMBER() OVER (
          PARTITION BY {", ".join(keys)} ORDER BY available_at DESC, capture_id DESC) = 1
        ORDER BY {", ".join(keys)}
    """
    return con.execute(query, {"known_at": to_db(known_at)}).df()


def last_captures(con, known_at: datetime) -> dict[str, datetime]:
    """Última captura lida de cada fonte."""
    query = "SELECT source_id, max(captured_at) FROM captures WHERE captured_at <= $k GROUP BY 1"
    return {s: from_db(t) for s, t in con.execute(query, {"k": to_db(known_at)}).fetchall()}


def first_known_after(
    con, series_ids: list[str], end: date, known_at: datetime, inclusive: bool
) -> datetime | None:
    """Primeiro instante em que TODAS as séries já cobriam a data `end`, até `known_at`."""
    sign = ">=" if inclusive else ">"
    query = f"""
        SELECT count(*), max(first_at) FROM (
          SELECT series_id, min(available_at) AS first_at FROM observations
          WHERE series_id IN (SELECT unnest($ids)) AND valid_end {sign} $end
            AND available_at <= $known_at GROUP BY series_id)
    """
    values = {"ids": series_ids, "end": end, "known_at": to_db(known_at)}
    count, instant = con.execute(query, values).fetchall()[0]
    return from_db(instant) if instant is not None and count == len(series_ids) else None
