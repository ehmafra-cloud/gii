"""Desdobramentos, grupamentos e bonificações, no dia em que o papel muda de direitos (A.2)."""

import math

SPLITS = sorted(
    {float(k) for k in (2, 3, 4, 5, 6, 8, 10, 15, 20, 25, 30, 50, 100)}
    | {1 / k for k in (2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30, 40, 50, 100, 1000)}
    | {1.05, 1.1, 1.15, 1.2, 1.25, 1.3, 1.5}
)


def split_factor(prev_close, today_open, market_gap, sigma, share_change=None, flags=""):
    """F = quantas ações novas cada ação antiga virou, no dia em que o número de direitos mudou.

    market_gap: salto noturno mediano do mercado (log). sigma: desvio dos saltos do papel.
    share_change: razão entre as quantidades de ações oficiais, depois e antes (CVM), se houver.
    flags: letras depois do E na especificação do papel (D, J, R = dinheiro; B, G = ações;
    S = direito de subscrição).
    """
    gap = math.log(today_open / prev_close) - market_gap
    in_shares = any(f in flags for f in "BG")
    if share_change is not None and abs(math.log(share_change)) > 0.02:
        near = min(SPLITS, key=lambda f: abs(math.log(f / share_change)))
        agrees = abs(gap + math.log(near)) < max(0.08, 4 * sigma)
        if abs(math.log(near / share_change)) < 0.01 and agrees:
            return near, "confirmado"
        # Bonificação de tamanho incomum, como 12,5%: vale o número oficial, se o preço concorda.
        if in_shares and share_change > 1 and abs(gap + math.log(share_change)) < 0.04:
            return share_change, "confirmado"
    quiet = abs(gap) < max(0.06, 3 * sigma)
    if share_change is not None and abs(math.log(share_change)) <= 0.005 and quiet:
        return 1.0, "sem_ajuste"  # a quantidade oficial não mudou
    if "B" in flags and "G" not in flags and quiet and gap > -0.02:
        return 1.0, "sem_ajuste"  # a marca ficou de um evento anterior: ação nova baixaria o preço
    if "S" in flags and not in_shares and quiet:
        return 1.0, "subscricao"
    if any(f in flags for f in "DJR") and not in_shares:
        if abs(gap) < max(0.12, 5 * sigma):
            return 1.0, "provento_em_dinheiro"
        # Dividendo extraordinário: a queda é dinheiro entregue, e não perda nem desdobramento.
        return math.exp(-gap), "provento_grande"
    ranked = sorted(SPLITS, key=lambda f: abs(gap + math.log(f)))
    best, error = ranked[0], abs(gap + math.log(ranked[0]))
    if abs(gap) > max(0.25, 6 * sigma) and error < max(0.06, 3 * sigma):
        return best, "provavel"
    if "G" in flags and gap > 0.25:  # a própria B3 diz que é grupamento: só falta o tamanho
        groups = sorted((abs(gap + math.log(f)), f) for f in SPLITS if f < 1)
        if groups[0][0] < 0.12 and groups[1][0] - groups[0][0] > 0.04:
            return groups[0][1], "provavel"
    if in_shares or abs(gap) > max(0.12, 5 * sigma):
        return math.nan, "ambiguo"  # a série quebra neste dia, e nenhum retorno é calculado
    return 1.0, "sem_ajuste"
