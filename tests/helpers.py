"""Peças comuns dos testes de captura. Tudo aqui é sintético, escrito à mão."""

from datetime import UTC, datetime
from pathlib import Path

import httpx

from gii.core.clock import FixedClock
from gii.core.config import load_config, load_env
from gii.data.state import State
from gii.sources.base import CaptureOnly, FetchTask
from gii.sources.runner import Runner
from gii.sources.terms import acknowledge

URL = "https://fonte.exemplo/dados"
YES = {"automation": "yes", "storage": "permanent", "ml_training": "unknown"}


def clock_at(*parts: int) -> FixedClock:
    return FixedClock(datetime(*parts, tzinfo=UTC))


def open_state(root: Path, clock: FixedClock, run_id: str = "teste") -> State:
    return State(root, clock, run_id, load_env(root).secrets)


def accept(root: Path, clock: FixedClock, *source_ids: str, **changes: str) -> None:
    """Aceite de mentira, só na pasta de exemplo dos testes."""
    for source in load_config(root).sources.ativas:
        if source.id in source_ids:
            answers = YES | changes
            if source.consulta == "na_hora":
                answers = {"automation": answers["automation"]}
            acknowledge(open_state(root, clock), source, answers)


def fake_connector(*tasks: tuple[str, str], **options):
    """Conector com os recursos pedidos: (nome, periodicidade)."""

    class Fake(CaptureOnly):
        def __init__(self, source) -> None:
            self.source_id = source.id

        def plan(self, now, instruments):
            return [
                FetchTask(
                    source_id=self.source_id,
                    resource=name,
                    ext=options.get("ext", "json"),
                    url=f"{URL}/{self.source_id}/{name}",
                    params=options.get("params", {}),
                    headers=options.get("headers", {}),
                    every=every,
                    may_be_missing=options.get("may_be_missing", False),
                )
                for name, every in tasks
            ]

    return Fake


def make_runner(root: Path, clock: FixedClock, connectors=None, run_id: str = "teste") -> Runner:
    return Runner(
        root,
        load_config(root),
        load_env(root),
        open_state(root, clock, run_id),
        clock,
        client=httpx.Client(),
        connectors=connectors,
    )


def attempts(root: Path) -> list[dict]:
    return open_state(root, clock_at(2027, 1, 1)).read("tentativas")


def raw_files(root: Path) -> dict[str, bytes]:
    folder = root / "dados" / "brutos"
    return {str(p.relative_to(folder)): p.read_bytes() for p in folder.rglob("*") if p.is_file()}
