"""List every user-visible source string that needs an Arabic translation."""
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def collect():
    out = set()
    for f in (ROOT / "app").rglob("*.py"):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "id", getattr(node.func, "attr", ""))
            args = node.args
            if name in ("tr", "warn", "UserError", "note", "_say", "Card", "notify") and args:
                items = [args[-1] if name == "warn" else args[0]]
            elif name in ("card",) and len(args) == 2:
                items = [args[1]]
            elif name in ("combo", "line", "path", "check") and len(args) >= 3:
                items = [args[2]] + list(args[3:])
            else:
                continue
            for item in items:
                for c in ast.walk(item):
                    if isinstance(c, ast.Constant) and isinstance(c.value, str):
                        if re.search("[A-Za-z]{2}", c.value):
                            out.add(c.value)
    from app.automation.workflow_models import TEMPLATES
    from app.engines.registry import OPS
    from app.ui.pages.editor import MODES
    from app.ui.pages.library import COLUMNS
    from app.ui.pages.settings import SHORTCUTS
    from app.ui.pages.tools import GROUPS
    from app.ui.sidebar import PAGES
    for op in OPS.values():
        out |= {op.label, op.description}
        for p in op.params:
            out.add(p.label)
            out |= {t for _, t in p.options if re.search("[A-Za-z]{2}", t)}
    out |= {t for _, t, _ in PAGES} | set(COLUMNS) | {t for _, t in SHORTCUTS} | set(GROUPS.values())
    out |= {m[2] for m in MODES} | {w.name for w in TEMPLATES}
    return out


if __name__ == "__main__":
    for s in sorted(collect()):
        print(s)
