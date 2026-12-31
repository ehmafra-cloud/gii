"""Medidas em várias escalas (Anexo A.4). Só o passado de cada série entra na conta."""

import numpy as np

SCALES = {  # frequência: escala -> número de observações
    "diaria": {
        "1d": 1,
        "1s": 5,
        "1m": 21,
        "3m": 63,
        "6m": 126,
        "12m": 252,
        "3a": 756,
        "5a": 1260,
        "10a": 2520,
    },
    "semanal": {"1s": 1, "1m": 4, "3m": 13, "6m": 26, "12m": 52, "3a": 156, "5a": 260},
    "mensal": {"1m": 1, "3m": 3, "6m": 6, "12m": 12, "3a": 36, "5a": 60, "10a": 120},
    "trimestral": {"3m": 1, "6m": 2, "12m": 4, "3a": 12, "5a": 20, "10a": 40},
}
MIN_OBS = {"diaria": 250, "semanal": 156, "mensal": 36, "trimestral": 20}


def align_last(x):
    """Desce cada coluna até a última observação ficar na última linha (T x N)."""
    out = np.full_like(x, np.nan, dtype=float)
    for j in range(x.shape[1]):
        seen = np.flatnonzero(np.isfinite(x[:, j]))
        if len(seen):
            out[len(x) - seen[-1] - 1 :, j] = x[: seen[-1] + 1, j]
    return out


def _median(d):
    """Mediana por coluna. Coluna sem nenhum valor dá NaN, sem aviso."""
    out = np.full(d.shape[1], np.nan)
    full = np.isfinite(d).any(0)
    if full.any():
        out[full] = np.nanmedian(d[:, full], 0)
    return out


def spread(d):
    """Desvio robusto. Se mais da metade é igual (juro fixado), desvio-padrão. Constante: NaN."""
    mad = 1.4826 * _median(np.abs(d - _median(d)))
    std = np.full(d.shape[1], np.nan)
    full = np.isfinite(d).any(0)
    if full.any():
        std[full] = np.nanstd(d[:, full], 0)
    s = np.where(mad > 1e-12, mad, std)
    return np.where(s > 1e-12, s, np.nan)


def scale_measures(x, scales, min_obs, skip=None):
    """x: matriz T x N já alinhada. Medidas da última linha, só com o passado de cada coluna.

    skip: T x N, True nas observações que não entram nos desvios (os meses da pandemia).
    """
    out, last, history = {}, x[-1], np.isfinite(x).sum(0)
    for name, k in scales.items():
        if len(x) <= k:
            continue
        d = x[k:] - x[:-k]
        used = d if skip is None else np.where(skip[k:] | skip[:-k], np.nan, d)
        n = np.isfinite(used).sum(0)
        rarer = np.maximum(np.nansum(np.abs(used) >= np.abs(d[-1]) - 1e-12, 0), 1)
        ok = (n >= min_obs) & np.isfinite(d[-1])
        out[f"d_{name}"] = d[-1]
        out[f"m_{name}"] = np.where(ok, np.clip(d[-1] / spread(used), -8, 8), np.nan)
        out[f"bits_{name}"] = np.where(ok, -np.log2(rarer / np.maximum(n, 1)), np.nan)
    enough = history >= min_obs
    z = np.clip((last - _median(x)) / spread(x), -8, 8)
    out["z"] = np.where(enough, z, np.nan)
    out["pct"] = np.where(enough, 100 * np.nansum(x <= last, 0) / np.maximum(history, 1), np.nan)
    return out


def scale_code(m, limit=0.5):
    """'+' sobe, '-' cai, '0' de lado, '?' sem história."""
    return "?" if not np.isfinite(m) else "+" if m > limit else "-" if m < -limit else "0"
