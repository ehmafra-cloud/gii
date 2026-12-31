"""Abre todas as telas com o Python instalado. Roda na conferência do instalador."""

import sys

from streamlit.testing.v1 import AppTest

from gii.core.paths import project_root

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
raise SystemExit(1 if failed else 0)
