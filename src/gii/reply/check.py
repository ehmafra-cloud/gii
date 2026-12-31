"""Confere a resposta da IA contra o pacote e registra as previsões (seção 15.6)."""

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from gii.core.errors import GiiError
from gii.core.paths import inside
from gii.data.state import State
from gii.forecast.ledger import Prediction, register
from gii.package.publish import FOLDER, read_facts, read_manifest, read_private
from gii.reply.schema import SCENARIOS, TOLERANCE, Reply, find_block, parse_reply

CITE = re.compile(r"\[([a-z0-9_]+(?:\.[a-z0-9_]+)+)\]")
NUMBER = re.compile(r"(?<![\w.,])[-+\u2212]?(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d+)?")
REPLIES = "dados/estado/respostas"
MAX_AGE = timedelta(days=45)


def check_answer(text, facts):
    """Cada [id] precisa existir, e o número logo antes dele precisa bater com o pacote."""
    problems = []
    for m in CITE.finditer(text):
        fact = m.group(1)
        if fact not in facts:
            problems.append((fact, "id inexistente", None))
            continue
        before = text[max(0, m.start() - 60) : m.start()]
        numbers = NUMBER.findall(before[before.rfind("]") + 1 :])
        if not numbers:
            problems.append((fact, "sem número antes da citação", None))
            continue
        shown = numbers[-1].replace("\u2212", "-")
        value = float(shown.replace(".", "").replace(",", "."))
        half = 0.5 * 10 ** -(len(shown.split(",")[1]) if "," in shown else 0) + 1e-9
        signed = shown[0] in "+-"
        real = facts[fact] if signed else abs(facts[fact])
        if abs((value if signed else abs(value)) - real) > half:
            problems.append((fact, "número diferente", shown))
    return problems


def same_number(given: float, real: float) -> bool:
    """O número citado bate com o pacote no arredondamento em que foi escrito."""
    text = repr(float(given))
    if "e" in text:
        return abs(given - real) <= abs(real) * 1e-3
    decimals = len(text.partition(".")[2].rstrip("0"))
    return abs(given - real) <= 0.5 * 10**-decimals + 1e-9 + abs(real) * 1e-9


@dataclass
class CheckResult:
    reply: Reply
    refused: list[str] = field(default_factory=list)  # impedem o registro
    problems: list[str] = field(default_factory=list)  # aparecem, mas não impedem
    cited: int = 0
    cited_right: int = 0
    registered: int = 0

    @property
    def accepted(self) -> bool:
        return not self.refused

    def summary(self) -> str:
        if self.refused:
            return f"A resposta foi recusada: {len(self.refused)} problema(s) a corrigir."
        text = f"Resposta aceita. {self.registered} previsão(ões) registrada(s)."
        if self.cited:
            text += f" Números citados: {self.cited_right} de {self.cited} conferem."
        return text

    def correction(self) -> str:
        """Texto pronto para colar de volta na conversa com a IA."""
        wrong = [*self.refused, *self.problems]
        if not wrong:
            return ""
        lines = "\n".join(f"{n}. {text}" for n, text in enumerate(wrong[:20], 1))
        return (
            f"O GII conferiu a sua resposta sobre {self.reply.pacote}. Corrija só estes pontos, "
            f"conferindo de novo no pacote, e reenvie o bloco técnico inteiro:\n{lines}"
        )


def goal_table(folder: Path) -> dict[tuple[str, str], dict]:
    """Alvos que o pacote ofereceu: (alvo, data) -> detalhes da máquina."""
    return {
        (g["alvo"], g["data_alvo"]): g for g in read_private(folder, "alvos.json").get("alvos", [])
    }


def check(root: Path, text: str, now: datetime) -> CheckResult:
    """Lê só o bloco técnico. O resto do texto serve apenas para conferir números citados."""
    block, prose = find_block(text)
    reply = parse_reply(block)
    folder = root / FOLDER / reply.pacote
    if not (folder / "manifesto.json").is_file():
        raise GiiError(
            f"não encontrei o pacote {reply.pacote} neste computador",
            "A resposta precisa ser sobre um pacote gerado aqui.",
        )
    result = CheckResult(reply)
    known = datetime.fromisoformat(read_manifest(folder)["conhecido_ate"])
    if now - known > MAX_AGE:
        result.refused.append("o pacote tem mais de 45 dias: gere um novo e refaça a análise")
    _check_reading(result, folder)
    _check_numbers(result, read_facts(folder), prose)
    _check_scenarios(result)
    _check_forecasts(result, goal_table(folder))
    return result


def _check_reading(result: CheckResult, folder: Path) -> None:
    codes = read_private(folder, "codigos.json")
    for name, given in result.reply.codigos_lidos.items():
        real = next((c for path, c in codes.items() if path.startswith(name[:2])), None)
        if real is None or given.strip().upper() != real:
            result.problems.append(
                f"o código de leitura do arquivo {name} não confere: leia o arquivo até o fim"
            )
    missing = [p[:2] for p in codes if p[:2] not in {k[:2] for k in result.reply.codigos_lidos}]
    level_1 = [m for m in missing if m.isdigit() and m != "06"]
    if level_1:
        result.problems.append(f"faltam os códigos de leitura de: {', '.join(sorted(level_1))}")
    for name, (question, answer) in read_private(folder, "controle.json").items():
        given = result.reply.controle.get(name)
        right = given is not None and (
            str(given).strip().lower() == answer.lower()
            if isinstance(answer, str)
            else _as_float(given) == answer
        )
        if not right:
            result.problems.append(f"pergunta de controle {name} sem resposta certa: {question}")


def _as_float(value: object) -> float | None:
    try:
        return float(str(value).replace(",", "."))
    except ValueError:
        return None


def _check_numbers(result: CheckResult, facts: dict[str, float], prose: str) -> None:
    for name, value in result.reply.citados.items():
        result.cited += 1
        if name not in facts:
            result.problems.append(f"[{name}]: este código não existe no pacote")
        elif not same_number(value, facts[name]):
            result.problems.append(
                f"[{name}]: você escreveu {value:g}, e o pacote diz {facts[name]:.6g}"
            )
        else:
            result.cited_right += 1
    for name, why, shown in check_answer(prose, facts):
        text = f"[{name}] no texto: {why}"
        text += f" (você escreveu {shown}; o pacote diz {facts[name]:.6g})" if shown else ""
        result.problems.append(text)


def _check_scenarios(result: CheckResult) -> None:
    for country, chances in result.reply.cenarios.items():
        unknown = sorted(set(chances) - set(SCENARIOS))
        missing = sorted(set(SCENARIOS) - set(chances))
        if country not in ("br", "us"):
            result.refused.append(f"cenários de '{country}': use 'br' ou 'us'")
        elif unknown or missing:
            wrong = ", ".join([*unknown, *missing])
            result.refused.append(f"cenários de {country}: nomes a corrigir: {wrong}")
        elif any(not 0 <= p <= 1 for p in chances.values()):
            result.refused.append(f"cenários de {country}: cada chance precisa estar entre 0 e 1")
        elif abs(sum(chances.values()) - 1) > TOLERANCE:
            total = 100 * sum(chances.values())
            result.refused.append(f"cenários de {country}: somam {total:.0f}%, e não 100%")


def _check_forecasts(result: CheckResult, goals: dict[tuple[str, str], dict]) -> None:
    for forecast in result.reply.previsoes:
        dates = sorted(date for name, date in goals if name == forecast.alvo)
        if not dates:
            result.refused.append(f"alvo '{forecast.alvo}' não está em resposta/modelo.md")
            continue
        date = forecast.data_alvo or (dates[0] if len(dates) == 1 else "")
        if date not in dates:
            options = ", ".join(dates)
            result.refused.append(f"{forecast.alvo}: a data-alvo precisa ser uma destas: {options}")
            continue
        is_event = goals[forecast.alvo, date]["tipo"] == "evento"
        if is_event != (forecast.prob is not None):
            need = "'prob'" if is_event else "'p10', 'p50' e 'p90'"
            result.refused.append(f"{forecast.alvo}: este alvo pede {need}")


def accept(state: State, result: CheckResult, text: str) -> CheckResult:
    """Guarda a resposta e registra as previsões e os cenários da IA. Só chamar se foi aceita."""
    if not result.accepted:
        raise GiiError("a resposta tem problemas a corrigir antes do registro")
    reply = result.reply
    folder = state.root / FOLDER / reply.pacote
    origin = read_manifest(folder)["conhecido_ate"]
    goals = goal_table(folder)
    predictions = []
    for f in reply.previsoes:
        date = f.data_alvo or next(d for name, d in sorted(goals) if name == f.alvo)
        predictions.append(
            Prediction(
                alvo=f.alvo,
                data_alvo=date,
                autor="ia",
                pacote=reply.pacote,
                origem=origin,
                inicio=goals[f.alvo, date].get("inicio"),
                p10=f.p10,
                p50=f.p50,
                p90=f.p90,
                prob=f.prob,
                motivo=f.motivo[:300],
            )
        )
    target = inside(state.root, REPLIES)
    target.mkdir(parents=True, exist_ok=True)
    stamp = f"{state.clock.now():%Y%m%dT%H%M%SZ}"
    saved = {
        "recebida_em": state.clock.now().isoformat(timespec="seconds"),
        "resposta": reply.model_dump(mode="json"),
        "conferencia": {"citados": result.cited, "certos": result.cited_right},
    }
    path = target / f"{reply.pacote}_{stamp}.json"
    path.write_text(json.dumps(saved, ensure_ascii=False, indent=1) + "\n", "utf-8", newline="\n")
    path.with_suffix(".md").write_text(text, "utf-8", newline="\n")
    result.registered = register(state.root, predictions)
    return result
