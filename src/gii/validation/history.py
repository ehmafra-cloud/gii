"""Dados para teste histórico (seção 11.1). Única exceção à viagem no tempo comum (regra R1).

Responde "o que um observador poderia saber na época?", com o que o GII capturou até uma data.
"""

from datetime import date, datetime

import pandas as pd

from gii.core.config import SourceCatalog
from gii.core.errors import GiiError
from gii.data.db import to_db
from gii.sources.registry import find_source

LABEL = "Teste histórico: a série usada é a versão revisada de hoje."

_MARKET = """
SELECT series_id, valid_start, valid_end, arg_max(value, available_at) AS value,
       min(available_at) AS first_seen
FROM observations
WHERE series_id = $id AND available_at <= $captured_until AND valid_end < $until
GROUP BY series_id, valid_start, valid_end ORDER BY valid_start, valid_end
"""

_VINTAGES = """
SELECT series_id, valid_start, valid_end, value, first_seen FROM (
  SELECT series_id, valid_start, valid_end, published_at,
         arg_max(value, available_at) AS value, min(available_at) AS first_seen
  FROM vintages
  WHERE series_id = $id AND available_at <= $captured_until AND published_at < $until
  GROUP BY series_id, valid_start, valid_end, published_at
)
QUALIFY ROW_NUMBER() OVER (
  PARTITION BY series_id, valid_start, valid_end ORDER BY published_at DESC) = 1
ORDER BY valid_start, valid_end
"""


def history_for_test(
    con, catalog: SourceCatalog, series_ids: list[str], until: date, captured_until: datetime
) -> pd.DataFrame:
    """O que se podia usar no dia `until`, antes do pregão: nada do próprio dia."""
    frames = []
    for series_id in series_ids:
        source = find_source(catalog, series_id.partition(":")[0])
        if source.uso_historico == "nenhum":
            raise GiiError(
                f"{source.nome}: não pode entrar em teste histórico",
                "A fonte revisa os números e não publica as versões de cada época.",
            )
        query = _MARKET if source.uso_historico == "mercado" else _VINTAGES
        values = {"id": series_id, "until": until, "captured_until": to_db(captured_until)}
        frames.append(con.execute(query, values).df())
    return pd.concat(frames, ignore_index=True)
