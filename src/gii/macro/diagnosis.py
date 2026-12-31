"""Diagnósticos da economia por regra (seção 7): um número, e o que ele quer dizer."""

from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from gii.core.config import Country, ScenarioConfig
from gii.features.derived import MissingData
from gii.forecast.history import History
from gii.forecast.targets import sahm_gap
from gii.macro.credit import common_factor, stress_index

ACTIVITY = {
    "br": ("br_industria", "br_varejo", "br_servicos", "br_empregos_formais", "br_energia",
           "br_credito_real", "br_renda", "br_desemprego", "gl_cli_brasil"),
    "us": ("us_emprego", "us_industria", "us_consumo", "us_renda", "us_casas_novas", "us_vagas",
           "us_desemprego", "gl_cli_eua"),
}  # fmt: skip
FALLS_WHEN_GOOD = {"br_desemprego", "us_desemprego"}
LEADING = ("gl_cli_eua", "gl_cli_brasil", "gl_cli_china", "gl_cli_alemanha", "gl_cli_japao",
           "gl_cli_india", "gl_cli_mexico", "gl_cli_uk", "gl_cli_coreia")  # fmt: skip
STRESS = {  # segmento: (indicador, conta, sinal). O estresse sobe com o valor
    "br": {
        "câmbio": ("br_dolar", "vol", 1),
        "bolsa": ("at_bolsa_br", "queda", 1),
        "juro longo": ("br_juro_real_10a", "sobe", 1),
        "crédito externo": ("us_premio_credito", "nivel", 1),
        "commodities": ("gl_indice_commodities", "queda", 1),
    },
}
CONDITIONS = {  # condições financeiras do Brasil: maior = mais apertado
    "br_juro_real_curto": 1,
    "br_juro_real_10a": 1,
    "br_dolar": 1,
    "us_premio_credito": 1,
    "us_juro_10a": 1,
    "at_bolsa_br": -1,
}


@dataclass(frozen=True)
class Reading:
    id: str
    name: str
    value: float
    unit: str
    text: str  # leitura por regra, com as palavras do programa
    inputs: str = ""
    module: str = "brasil"
    key: bool = False  # aparece também no nível 1


@dataclass
class Diagnosis:
    """Um método por função. O que falta de dado vira lacuna, e não número."""

    history: History
    day: pd.Timestamp
    scenarios: ScenarioConfig
    gaps: dict[str, str] = field(default_factory=dict)

    def run(self) -> list[Reading]:
        found: list[Reading] = []
        for name, method in METHODS.items():
            try:
                found.extend(method(self))
            except MissingData as exc:
                self.gaps[name] = str(exc)
        return found

    def known(self, name: str, least: int = 24) -> pd.Series:
        data = self.history.monthly(name)
        values = data.at(self.day).astype("float64") if data else pd.Series(dtype="float64")
        if len(values) < least:
            raise MissingData(f"sem história de {name}")
        return values

    def country(self, code: str) -> Country:
        return self.scenarios.brasil if code == "br" else self.scenarios.eua


def _module(code: str) -> str:
    return "brasil" if code == "br" else "eua"


NAMES = {"br": "Brasil", "us": "EUA"}


# ------------------------------------------------------------------------- atividade


def _diffusion(d: Diagnosis) -> list[Reading]:
    found = []
    for code, series in ACTIVITY.items():
        up = []
        for name in series:
            try:
                values = d.known(name)
            except MissingData:
                continue
            change = values.iloc[-1] - values.iloc[-4]
            up.append((-change if name in FALLS_WHEN_GOOD else change) > 0)
        if len(up) < 4:
            continue
        share = 100 * float(np.mean(up))
        text = "a melhora está espalhada" if share >= 60 else "poucos componentes melhoram"
        text = text if share >= 60 or share <= 40 else "dividido"
        found.append(
            Reading(f"m03_{code}", f"Difusão da atividade, {NAMES[code]}", share,
                    f"% de {len(up)} séries em alta em 3 meses", text, " ".join(series),
                    _module(code), code == "br")
        )  # fmt: skip
    if not found:
        raise MissingData("menos de quatro séries de atividade")
    return found


def _sahm(d: Diagnosis) -> list[Reading]:
    found = []
    for code, name in (("us", "us_desemprego"), ("br", "br_desemprego")):
        try:
            values = d.known(name)
        except MissingData:
            continue
        gap = float(sahm_gap(values.to_numpy()[-15:])[-1])
        text = "alarme ligado" if gap >= 0.5 else f"desligado; faltam {0.5 - gap:.2f} pontos"
        found.append(
            Reading(f"m05_{code}", f"Alarme de recessão pelo desemprego, {NAMES[code]}", gap,
                    "pontos acima da mínima", text, name, _module(code), code == "us")
        )  # fmt: skip
    if not found:
        raise MissingData("sem desemprego")
    return found


def _probit(d: Diagnosis) -> list[Reading]:
    """Recessão = alarme de Sahm em algum mês dos próximos 12. Curva e prêmio de crédito."""
    from scipy.optimize import minimize
    from scipy.stats import norm

    slope, unemployment = d.known("us_inclinacao_3m", 240), d.known("us_desemprego", 240)
    values = unemployment.to_numpy()
    gap = pd.Series(np.nan, index=unemployment.index)
    gap.iloc[14:] = sahm_gap(values)
    alarm = (gap >= 0.5).astype(float).where(gap.notna())
    ahead = alarm[::-1].rolling(12, min_periods=12).max()[::-1].shift(-1)
    columns = {"curva": slope}
    try:
        columns["credito"] = d.known("us_premio_credito", 240)
    except MissingData:
        pass
    x = pd.DataFrame(columns).dropna()
    both = x.join(ahead.rename("y"), how="inner").dropna()
    if len(both) < 200 or both["y"].nunique() < 2:
        raise MissingData("poucas recessões na história disponível")
    mean, size = both[x.columns].mean(), both[x.columns].std()
    z = np.column_stack([np.ones(len(both)), (both[x.columns] - mean) / size])
    y = both["y"].to_numpy()

    def loss(b):
        p = np.clip(norm.cdf(z @ b), 1e-6, 1 - 1e-6)
        return -(y * np.log(p) + (1 - y) * np.log(1 - p)).sum() + 0.5 * (b[1:] ** 2).sum()

    beta = minimize(loss, np.zeros(z.shape[1]), method="BFGS").x
    now = np.r_[1.0, ((x.iloc[-1] - mean) / size).to_numpy()]
    chance = 100 * float(norm.cdf(now @ beta))
    base = 100 * float(y.mean())
    text = f"média histórica {base:.0f}%"
    try:
        official = d.known("us_prob_recessao_ny").iloc[-1]
        text += f"; pelo Fed de Nova York, {official:.0f}%"
    except MissingData:
        pass
    return [
        Reading("m04_us", "Chance de recessão nos EUA em 12 meses", chance, "%", text,
                "us_inclinacao_3m us_premio_credito", "eua", True)
    ]  # fmt: skip


# -------------------------------------------------------------------------- inflação


def _core(d: Diagnosis) -> list[Reading]:
    found = []
    for code, name in (("br", "br_nucleo_r3m"), ("us", "us_cpi_nucleo_r3m")):
        try:
            pace = float(d.known(name).iloc[-1])
        except MissingData:
            continue
        goal = d.country(code).meta_inflacao
        gap = pace - goal
        text = "acima da meta" if gap > 0.5 else "abaixo da meta" if gap < -0.5 else "perto da meta"
        found.append(
            Reading(f"m10_{code}", f"Ritmo do núcleo menos a meta, {NAMES[code]}", gap, "pontos",
                    f"{text} de {goal:g}%", name, _module(code), True)
        )  # fmt: skip
    if not found:
        raise MissingData("sem núcleos de inflação")
    return found


def local_level(values: np.ndarray) -> float:
    """Tendência de um modelo de nível local. A razão entre os choques sai da verossimilhança."""
    y = np.asarray(values, float)
    best = (np.inf, y[-1])
    for ratio in np.geomspace(0.001, 2.0, 25):  # choque da tendência / ruído do mês
        level, spread, score, total = y[:12].mean(), 1.0, 0.0, 0.0
        for v in y:
            spread += ratio
            f = spread + 1
            gap = v - level
            total += gap**2 / f
            score += np.log(f)
            level += spread / f * gap
            spread -= spread**2 / f
        loss = score + len(y) * np.log(total / len(y))
        if loss < best[0]:
            best = (loss, level)
    return float(best[1])


def _trend(d: Diagnosis) -> list[Reading]:
    found = []
    for code, name in (("br", "br_nucleo"), ("us", "us_cpi_nucleo")):
        try:
            values = d.known(name, 72).tail(180).to_numpy()
        except MissingData:
            continue
        yearly = 100 * ((1 + local_level(values) / 100) ** 12 - 1)
        gap = yearly - d.country(code).meta_inflacao
        text = f"{'acima' if gap > 0 else 'abaixo'} da meta em {abs(gap):.1f} ponto"
        found.append(
            Reading(f"m11_{code}", f"Tendência da inflação, {NAMES[code]}", yearly, "% ao ano",
                    text, name, _module(code), code == "br")
        )  # fmt: skip
    if not found:
        raise MissingData("sem núcleos de inflação")
    return found


def _anchor(d: Diagnosis) -> list[Reading]:
    long = d.known("br_focus_ipca_longo")
    goal, limit = d.scenarios.brasil.meta_inflacao, d.scenarios.brasil.teto_inflacao
    gap = float(long.iloc[-1] - goal)
    risen = float(long.iloc[-1] - long.iloc[-13])
    if gap <= 0.25:
        text = "ancorada"
    elif long.iloc[-1] < limit and risen <= 0.25:
        text = "sob pressão: acima da meta, sem piorar em 12 meses"
    elif long.iloc[-1] < limit:
        text = "sob pressão, e piorando em 12 meses"
    else:
        text = "desancorada"
    return [
        Reading("m15_br", "Expectativa de inflação para 3 anos menos a meta", gap, "pontos", text,
                "br_focus_ipca_longo", "brasil", True)
    ]  # fmt: skip


def _implied(d: Diagnosis) -> list[Reading]:
    market = float(d.known("br_inflacao_embutida_3a").iloc[-1])
    survey = float(d.known("br_focus_ipca_12m").iloc[-1])
    gap = market - survey
    text = "o título cobra um prêmio de risco" if gap > 0 else "o título paga pouco pela inflação"
    return [
        Reading("m16_br", "Inflação embutida nos títulos menos a do Focus", gap, "pontos", text,
                "br_inflacao_embutida_3a br_focus_ipca_12m", "juros_brasil", True)
    ]  # fmt: skip


# ----------------------------------------------------------------------------- juros


def _real_rate(d: Diagnosis) -> list[Reading]:
    found = []
    pairs = (("br", "br_juro_real_curto", None), ("us", "us_juro_1a", "us_cpi_nucleo_12m"))
    for code, rate, prices in pairs:
        try:
            now = float(d.known(rate).iloc[-1])
            if prices:
                now -= float(d.known(prices).iloc[-1])
        except MissingData:
            continue
        low, high = d.country(code).juro_neutro
        gap = now - high if now > high else min(now - low, 0.0)
        text = "aperta a economia" if gap > 0 else "estimula a economia" if gap < 0 else "neutro"
        found.append(
            Reading(f"m20_{code}", f"Juro real de 1 ano fora da faixa neutra, {NAMES[code]}", gap,
                    "pontos", f"{text}; juro real {now:.1f}%, neutro de {low:g}% a {high:g}%",
                    rate, "juros_brasil" if code == "br" else "eua", True)
        )  # fmt: skip
    if not found:
        raise MissingData("sem juro de 1 ano")
    return found


def _taylor(d: Diagnosis) -> list[Reading]:
    found = []
    pairs = (("br", "br_selic", "br_ipca_12m", "br_focus_ipca_12m", "br_desemprego"),
             ("us", "us_juro_3m", "us_cpi_nucleo_12m", "us_inflacao_embutida_5a",
              "us_desemprego"))  # fmt: skip
    for code, rate, actual, expected, work in pairs:
        try:
            now, prices = float(d.known(rate).iloc[-1]), float(d.known(actual).iloc[-1])
            ahead = float(d.known(expected).iloc[-1])
        except MissingData:
            continue
        slack = 0.0
        try:
            history = d.known(work, 60).tail(120)
            slack = float(history.mean() - history.iloc[-1])  # positivo: economia aquecida
        except MissingData:
            pass
        country = d.country(code)
        neutral, goal = float(np.mean(country.juro_neutro)), country.meta_inflacao
        rules = [
            neutral + prices + 0.5 * (prices - goal) + slack,
            neutral + ahead + 0.5 * (ahead - goal) + slack,
            neutral + goal + 2.0 * (ahead - goal) + 0.5 * slack,
        ]
        gap = now - float(np.median(rules))
        text = f"três versões da regra dão de {min(rules):.1f}% a {max(rules):.1f}%"
        found.append(
            Reading(f"m22_{code}", f"Juro básico menos a regra de Taylor, {NAMES[code]}", gap,
                    "pontos", text, f"{rate} {actual} {expected} {work}",
                    "juros_brasil" if code == "br" else "eua")
        )  # fmt: skip
    if not found:
        raise MissingData("sem juro básico ou inflação")
    return found


def _premium(d: Diagnosis) -> list[Reading]:
    values = d.known("br_premio_prazo")
    now, place = float(values.iloc[-1]), 100 * float((values <= values.iloc[-1]).mean())
    text = f"maior que em {place:.0f}% dos meses"
    return [
        Reading("m24_br", "Juro de 5 anos acima da Selic média esperada", now, "pontos", text,
                "br_premio_prazo", "juros_brasil", True)
    ]  # fmt: skip


# ------------------------------------------------------------- crédito e condições


def _credit(d: Diagnosis) -> list[Reading]:
    values = d.known("br_impulso_credito", 30)
    now = float(values.iloc[-1] - values.iloc[-13])
    text = "o crédito acelera a economia" if now > 0 else "o crédito freia a economia"
    return [
        Reading("m30_br", "Impulso de crédito: mudança em 12 meses", now, "pontos do PIB", text,
                "br_impulso_credito", "brasil", True)
    ]  # fmt: skip


def _conditions(d: Diagnosis) -> list[Reading]:
    columns = {}
    for name, sign in CONDITIONS.items():
        try:
            values = d.known(name, 72)
        except MissingData:
            continue
        if name in ("br_dolar", "at_bolsa_br"):
            values = 100 * np.log(values).diff(12)
        columns[name] = sign * values
    table = pd.DataFrame(columns).ffill(limit=2).dropna()
    if table.shape[1] < 4 or len(table) < 72:
        raise MissingData("menos de quatro séries de condições financeiras")
    factor = common_factor(
        table, "br_juro_real_10a" if "br_juro_real_10a" in table else table.columns[0]
    )
    now = float(factor.iloc[-1])
    text = "apertadas" if now > 0.5 else "frouxas" if now < -0.5 else "normais"
    before = float(factor.iloc[-4])
    text += ", apertando" if now > before + 0.2 else ", afrouxando" if now < before - 0.2 else ""
    return [
        Reading("m32_br", "Condições financeiras do Brasil (maior = mais apertado)", now,
                "desvios", text, " ".join(table.columns), "brasil", True)
    ]  # fmt: skip


def _stress(d: Diagnosis) -> list[Reading]:
    weeks = pd.date_range(end=d.day, periods=52 * 15, freq="7D")
    columns = {}
    for segment, (name, kind, sign) in STRESS["br"].items():
        data = d.history.monthly(name)
        if data is None:
            continue
        series = data.daily if data.daily is not None else pd.Series(
            data.values.to_numpy("float64"), index=data.known)  # fmt: skip
        series = series[~series.index.duplicated(keep="last")].astype("float64")
        if kind == "vol":
            series = (
                np.log(series).diff().rolling(42).std() if len(series) > 200 else series * np.nan
            )
        elif kind == "queda":
            top = series.rolling("730D").max()
            series = 1 - series / top
        elif kind == "sobe":
            series = series - series.rolling("365D").min()
        columns[segment] = sign * series.dropna().reindex(weeks, method="ffill", limit=None)
    table = pd.DataFrame(columns)
    table = table.dropna(axis=1, thresh=208).dropna()
    if table.shape[1] < 3 or len(table) < 160:
        raise MissingData("menos de três segmentos de mercado com história")
    values = table.to_numpy()
    index = stress_index(values, np.full(values.shape[1], 1 / values.shape[1]))
    place = [(values[:, k] <= values[-1, k]).mean() for k in range(values.shape[1])]
    worst = list(table.columns)[int(np.argmax(place))]
    now = float(index[-1])
    history = index[np.isfinite(index)]
    rank = 100 * float((history <= now).mean())
    text = f"maior que em {rank:.0f}% das semanas; quem mais puxa: {worst}"
    return [
        Reading("m33_estresse_br", "Estresse dos mercados, Brasil", now, "0 a 1", text,
                " ".join(v[0] for v in STRESS["br"].values()), "brasil", True)
    ]  # fmt: skip


# --------------------------------------------------------- contas públicas e externas


def _debt(d: Diagnosis) -> list[Reading]:
    debt = float(d.known("br_divida_bruta").iloc[-1])
    interest = float(d.known("br_juros_divida").iloc[-1])
    prices = float(d.known("br_focus_ipca_12m").iloc[-1])
    growth = d.scenarios.brasil.crescimento_padrao
    try:
        growth = float(d.known("br_focus_pib_12m").iloc[-1])
    except MissingData:
        pass
    deficit = float(d.known("br_primario").iloc[-1])  # positivo = déficit
    nominal = 100 * interest / debt
    real = 100 * ((1 + nominal / 100) / (1 + prices / 100) - 1)
    needed = debt * (real - growth) / (100 + growth)
    path = debt
    for _ in range(5):
        path = path * (1 + real / 100) / (1 + growth / 100) + deficit
    return [
        Reading("m40_superavit", "Superávit primário que estabiliza a dívida do Brasil", needed,
                "% do PIB", f"hoje há {'déficit' if deficit > 0 else 'superávit'} de "
                f"{abs(deficit):.1f}%", "br_divida_bruta br_juros_divida br_primario", "brasil",
                True),
        Reading("m40_divida_5a", "Dívida bruta em 5 anos, se nada mudar", path, "% do PIB",
                f"hoje {debt:.0f}%; juro real da dívida {real:.1f}%, crescimento {growth:.1f}%",
                "br_divida_bruta br_juros_divida br_primario br_focus_pib_12m", "brasil"),
    ]  # fmt: skip


def _external(d: Diagnosis) -> list[Reading]:
    account = float(d.known("br_conta_corrente").iloc[-1])
    investment = float(d.known("br_investimento_direto").iloc[-1])
    now = account + investment
    text = "o investimento direto cobre o déficit" if now >= 0 else "falta cobrir por outra via"
    return [
        Reading("m41_br", "Transações correntes mais investimento direto", now, "% do PIB", text,
                "br_conta_corrente br_investimento_direto", "brasil", True)
    ]  # fmt: skip


def _real_currency(d: Diagnosis) -> list[Reading]:
    values = np.log(d.known("br_cambio_real", 121))
    now = 100 * float(values.iloc[-1] - values.tail(120).mean())
    gap = values - values.rolling(120, min_periods=60).mean()
    clean = gap.dropna()
    half = np.nan
    if len(clean) > 60:
        speed = float(np.polyfit(clean[:-1], clean[1:], 1)[0])
        half = np.log(0.5) / np.log(speed) if 0 < speed < 1 else np.nan
    side = "real barato" if now > 0 else "real caro"
    text = f"{side} contra a média de 10 anos"
    if np.isfinite(half):
        text += f"; metade da distância costuma sumir em {half / 12:.1f} anos, e não em meses"
    return [
        Reading("m42_br", "Câmbio real contra a média de 10 anos", now, "%", text,
                "br_cambio_real", "brasil", True)
    ]  # fmt: skip


def _terms(d: Diagnosis) -> list[Reading]:
    values = np.log(d.known("br_commodities", 24))
    now = 100 * float(values.iloc[-1] - values.iloc[-13])
    text = (
        "vento a favor do Brasil" if now > 3 else "vento contra o Brasil" if now < -3 else "neutro"
    )
    return [
        Reading("m43_br", "Commodities exportadas pelo Brasil em 12 meses", now, "%", text,
                "br_commodities", "brasil")
    ]  # fmt: skip


# ----------------------------------------------------------------------------- mundo


def _global_cycle(d: Diagnosis) -> list[Reading]:
    above = rising = count = 0
    for name in LEADING:
        try:
            values = d.known(name)
        except MissingData:
            continue
        count += 1
        above += values.iloc[-1] >= 100
        rising += values.iloc[-1] > values.iloc[-4]
    if count < 5:
        raise MissingData("menos de cinco países no indicador antecedente")
    share_up, share_above = 100 * rising / count, 100 * above / count
    names = (("contração", "perda de força"), ("recuperação", "expansão"))
    phase = names[int(share_up >= 50)][int(share_above >= 50)]
    return [
        Reading("m50_global", "Países com indicador antecedente em alta", share_up,
                f"% de {count} países", f"{phase}; {share_above:.0f}% acima da tendência",
                " ".join(LEADING), "mundo", True)
    ]  # fmt: skip


def _china(d: Diagnosis) -> list[Reading]:
    marks, used = [], []
    for name in ("gl_cli_china", "gl_minerio", "gl_cobre"):
        try:
            values = d.known(name)
        except MissingData:
            continue
        marks.append(values.iloc[-1] > values.iloc[-4])
        used.append(name)
    if len(marks) < 2:
        raise MissingData("menos de dois sinais da China")
    text = "melhorando" if all(marks) else "piorando" if not any(marks) else "sinais mistos"
    return [
        Reading("m51_china", "Sinais da China em alta em 3 meses", float(sum(marks)),
                f"de {len(marks)}", text, " ".join(used), "mundo", True)
    ]  # fmt: skip


def _uncertainty(d: Diagnosis) -> list[Reading]:
    places, used = [], []
    for name in ("gl_geopolitica", "gl_incerteza"):
        try:
            values = d.known(name, 60)
        except MissingData:
            continue
        places.append(100 * float((values <= values.iloc[-1]).mean()))
        used.append(name)
    if not places:
        raise MissingData("sem índices de incerteza")
    now = max(places)
    text = "muito alta" if now >= 90 else "alta" if now >= 75 else "normal"
    return [
        Reading("m53_incerteza", "Incerteza e geopolítica: posição na história", now, "0 a 100",
                text, " ".join(used), "mundo", True)
    ]  # fmt: skip


METHODS: dict[str, Callable[[Diagnosis], list[Reading]]] = {
    "difusão da atividade (M03)": _diffusion,
    "chance de recessão nos EUA (M04)": _probit,
    "alarme de recessão (M05)": _sahm,
    "ritmo do núcleo (M10)": _core,
    "tendência da inflação (M11)": _trend,
    "ancoragem das expectativas (M15)": _anchor,
    "inflação embutida (M16)": _implied,
    "juro real e neutro (M20)": _real_rate,
    "regra de Taylor (M22)": _taylor,
    "prêmio de prazo (M24)": _premium,
    "impulso de crédito (M30)": _credit,
    "condições financeiras (M32)": _conditions,
    "estresse (M33)": _stress,
    "dívida pública (M40)": _debt,
    "conta externa (M41)": _external,
    "câmbio real (M42)": _real_currency,
    "termos de troca (M43)": _terms,
    "ciclo global (M50)": _global_cycle,
    "China (M51)": _china,
    "incerteza (M53)": _uncertainty,
}
