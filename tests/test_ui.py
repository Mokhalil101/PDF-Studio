"""Offscreen UI: every page in both languages and themes, Arabic completeness, real editor rendering."""
import sys
import time
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from app.core import language_manager, theme_manager
from app.core.application import AppContext
from app.engines.registry import OPS
from app.ui.main_window import MainWindow
from app.ui.sidebar import PAGES

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    theme_manager.load_fonts()
    return a


def spin(app, seconds=.4):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(.01)


def test_every_string_has_arabic():
    from collect_strings import collect
    language_manager.set_language("ar")
    ignore = {"ar", "ara", "en", "eng", "eng+ara", "anthropic", "openai", "cloud", "local", "none", "dark", "light",
              "system", "balanced", "strong", "error", "operation", "replace", "status", "utf-8", ".exe", "op",
              " is outside 1-", " to ", "% smaller)", "A4", "90", "180", "270"}
    # fragments of f-strings are covered by the "{}" templates
    templates = [k for k in language_manager._table if "{}" in k]
    missing = [s for s in collect() if s not in language_manager._table and s not in ignore
               and not any(s in t for t in templates)]
    language_manager.set_language("en")
    assert not missing, sorted(missing)


@pytest.mark.parametrize("lang,theme", [("en", "light"), ("ar", "dark")])
def test_pages_tools_and_direction(app, lang, theme):
    ctx = AppContext()
    ctx.settings.set("language", lang)
    ctx.settings.set("theme", theme)
    window = MainWindow(ctx)
    window.show()
    for key, _, _ in PAGES:
        window.show_page(key)
    for op in OPS:
        window.open_tool(op)
    spin(app)
    assert app.layoutDirection() == (Qt.RightToLeft if lang == "ar" else Qt.LeftToRight)
    assert theme_manager.colors["bg"] == ("#111827" if theme == "dark" else "#F5F7FB")
    window.close()


def test_editor_renders_after_language_switch(app, pdf):
    ctx = AppContext()
    ctx.settings.set("language", "en")
    window = MainWindow(ctx)
    window.show()
    window.open_in_editor(pdf)
    spin(app)
    for _ in range(2):
        window.toggle_language()
        spin(app)
        editor = window.show_page("editor")
        spin(app)
        assert editor.views[0].y() < 100 and not editor.views[0].pixmap().isNull()
    editor.search_box.setText("alpha")
    editor.search()
    assert editor.search_info.text() == "1 / 3"
    window.close()


def test_tool_runs_from_the_interface(app, pdf, tmp_path):
    ctx = AppContext()
    ctx.settings.set("language", "en")
    ctx.settings.set("output_dir", str(tmp_path / "ui-out"))
    window = MainWindow(ctx)
    window.show()
    panel = window.open_tool("rotate")
    panel.files.add([pdf])
    panel.start()
    end = time.time() + 60
    while ctx.jobs.active and time.time() < end:
        spin(app, .05)
    assert panel.panel.outputs.count() == 1
    assert ctx.history.recent()[0]["status"] == "success"
    window.close()
