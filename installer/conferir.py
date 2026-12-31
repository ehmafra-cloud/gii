"""Abre todas as telas com o Python instalado. Roda na conferência do instalador."""

import asyncio
import sys

from streamlit.testing.v1 import AppTest

from gii.core.clock import Clock
from gii.core.paths import project_root
from gii.data.state import State
from gii.server.app import make_server
from gii.server.bundle import build_bundle

root = project_root()
print("Pasta do programa:", root, "| Python:", sys.executable)
app = root / "src/gii/ui/app.py"
failed = []
for view in sorted((root / "src/gii/ui/views").glob("*.py")):
    if view.name == "__init__.py":
        continue
    screen = AppTest.from_file(str(app), default_timeout=120).run()
    screen = screen.switch_page(f"views/{view.name}").run()
    ok = not screen.exception and not screen.error
    print("OK    " if ok else "FALHOU", view.stem)
    if not ok:
        failed.append(view.stem)
        print([e.value for e in [*screen.exception, *screen.error]])
# O servidor que a extensão do Claude usa precisa abrir com o Python do instalador.
server = make_server(State(root, Clock(), "conferencia"))
print("OK     servidor local com", len(asyncio.run(server.list_tools())), "ferramentas")
print("OK     extensão com", len(build_bundle(root)), "bytes")
raise SystemExit(1 if failed else 0)
