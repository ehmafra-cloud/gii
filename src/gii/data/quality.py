"""Avisos de qualidade (seção 5.5). Cada aviso resume uma série numa captura."""

from gii.sources.base import ParsedCapture

JUMP_STD = 8
JUMP_WINDOW = 250

_DUPLICATED = """
INSERT INTO warnings
SELECT $capture_id, 'duplicado', series_id,
       count(*) || ' período(s) com dois valores; o primeiro é ' || min(valid_start)
       || '. Ficou o último valor.'
FROM (
  SELECT series_id, valid_start, valid_end FROM received
  GROUP BY series_id, valid_start, valid_end
  HAVING count(DISTINCT value) > 1
)
GROUP BY series_id
"""

_MISSING = """
INSERT INTO warnings
SELECT $capture_id, 'periodo_ausente', m.series_id, m.detail
FROM (
  SELECT series_id, count(*) || ' período(s) sumiram da fonte, de ' || min(valid_start)
         || ' a ' || max(valid_start) || '. O valor antigo permanece.' AS detail
  FROM (
    SELECT DISTINCT series_id, valid_start, valid_end FROM observations
    WHERE (series_id = $scope OR starts_with(series_id, $scope || ':'))
      AND valid_start >= $begin AND valid_end <= $end
    EXCEPT
    SELECT series_id, valid_start, valid_end FROM incoming
  )
  GROUP BY series_id
) m
WHERE NOT EXISTS (  -- a mesma ausência é avisada uma vez só
  SELECT 1 FROM warnings w
  WHERE w.kind = 'periodo_ausente' AND w.series_id = m.series_id AND w.detail = m.detail)
"""

_JUMPS = f"""
INSERT INTO warnings
WITH touched AS (
  SELECT DISTINCT o.series_id FROM observations o JOIN series s USING (series_id)
  WHERE o.capture_id = $capture_id AND s.frequency = 'diaria'
), latest AS (
  SELECT series_id, valid_start, value, capture_id FROM observations
  WHERE series_id IN (SELECT series_id FROM touched)
  QUALIFY ROW_NUMBER() OVER (
    PARTITION BY series_id, valid_start, valid_end ORDER BY available_at DESC) = 1
), measured AS (
  SELECT *, lag(value) OVER same AS previous,
         stddev_samp(value) OVER before AS spread, count(*) OVER before AS n
  FROM latest
  WINDOW same AS (PARTITION BY series_id ORDER BY valid_start),
         before AS (PARTITION BY series_id ORDER BY valid_start
                    ROWS BETWEEN {JUMP_WINDOW} PRECEDING AND 1 PRECEDING)
), found AS (
  SELECT series_id, valid_start, previous, value FROM measured
  WHERE capture_id = $capture_id AND n = {JUMP_WINDOW} AND spread > 0
    AND abs(value - previous) > {JUMP_STD} * spread
)
SELECT $capture_id, 'salto', series_id,
       count(*) || ' salto(s); o mais recente em ' || max(valid_start) || ', de '
       || arg_max(previous, valid_start) || ' para ' || arg_max(value, valid_start)
FROM found GROUP BY series_id
"""


def check_received(con, capture_id: str, parsed: ParsedCapture) -> None:
    """Antes de gravar: repetidos dentro da captura e períodos que sumiram."""
    con.execute(_DUPLICATED, {"capture_id": capture_id})
    if parsed.covers:
        begin, end = parsed.covers
        con.execute(
            _MISSING,
            {"capture_id": capture_id, "scope": parsed.scope, "begin": begin, "end": end},
        )


def check_jumps(con, capture_id: str) -> None:
    """Depois de gravar. Série que ficou constante nos 250 valores não tem desvio a comparar."""
    con.execute(_JUMPS, {"capture_id": capture_id})
