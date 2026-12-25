"""Preferences. Changes are saved when Apply is pressed."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QComboBox, QLineEdit, QVBoxLayout, QWidget

from app.ai.ai_provider import get_api_key, set_api_key
from app.core.language_manager import tr, tr_error
from app.engines.ocr_engine.ocr import languages
from app.utils.workers import Job
from app.ui.components.widgets import Card, PathField, button, label, row, scrollable
from config.settings import APP_VERSION

SHORTCUTS = [("Ctrl+O", "Open a PDF"), ("Ctrl+K", "Global search"), ("Ctrl+1 ... Ctrl+9", "Switch pages"),
             ("Ctrl+S", "Save a copy"), ("Ctrl+Z / Ctrl+Y", "Undo / Redo"), ("Ctrl+F", "Search in document")]


class SettingsPage(QWidget):
    def __init__(self, ctx, window):
        super().__init__()
        self.ctx, self.main = ctx, window
        self.fields = {}
        body = QWidget()
        box = QVBoxLayout(body)
        box.setContentsMargins(32, 24, 32, 32)
        box.setSpacing(16)

        c = self.card(box, "Appearance")
        self.combo(c, "theme", "Theme", (("light", "Light Mode"), ("dark", "Dark Mode"), ("system", "Follow Windows Theme")))
        self.combo(c, "language", "Language", (("en", "English"), ("ar", "العربية")))
        c = self.card(box, "Files and processing")
        self.path(c, "output_dir", "Default output folder", True)
        self.combo(c, "ocr_language", "OCR language", (("eng", "English"), ("ara", "Arabic"), ("eng+ara", "English and Arabic")))
        self.combo(c, "compression_level", "Compression level", (("light", "Light"), ("balanced", "Balanced"), ("strong", "Strong")))
        self.path(c, "tesseract_path", "Tesseract program (blank = automatic)", False, (".exe",))
        self.path(c, "libreoffice_path", "LibreOffice program (blank = automatic)", False, (".exe",))
        c.add(label(f"{tr('Installed OCR languages')}: {', '.join(languages(ctx.settings.get('tesseract_path'))) or tr('Not found')}", "muted", wrap=True))

        c = self.card(box, "AI provider")
        self.combo(c, "ai_mode", "Mode", (("none", "Off"), ("local", "Local model (Ollama)"), ("cloud", "Cloud API")))
        self.line(c, "local_url", "Local server address")
        self.line(c, "local_model", "Local chat model")
        self.line(c, "local_embed_model", "Local embedding model (optional)")
        self.combo(c, "cloud_kind", "Cloud API type", (("openai", "OpenAI compatible"), ("anthropic", "Anthropic")))
        self.line(c, "cloud_url", "Cloud address (blank = official)")
        self.line(c, "cloud_model", "Cloud model name")
        self.line(c, "cloud_embed_model", "Cloud embedding model (optional)")
        c.add(label(tr("API key (stored in the system credential vault)"), "muted"))
        self.key = c.add(QLineEdit())
        self.key.setEchoMode(QLineEdit.Password)
        self.key.setPlaceholderText(tr("Saved") if get_api_key() else "")
        c.add(row(button(tr("Remove key"), "key-round", slot=lambda: (set_api_key(""), self.key.setPlaceholderText(""))),
                  button(tr("Save and test connection"), "plug", slot=self.test), None))
        self.ai_status = c.add(label("", "muted", wrap=True))

        c = self.card(box, "Privacy")
        self.check(c, "keep_history", "Keep operation history")
        self.check(c, "keep_chats", "Keep conversations on this computer")
        self.check(c, "confirm_cloud_upload", "Ask before sending content to a cloud AI service")
        c = self.card(box, "Keyboard shortcuts")
        for keys, what in SHORTCUTS:
            c.add(row(label(tr(what)), None, label(keys, "muted")))
        c = self.card(box, "Updates")
        c.add(label(f"{tr('Version')} {APP_VERSION}"))
        self.check(c, "check_updates", "Check for updates at start")
        self.line(c, "update_url", "Update information address (https, JSON)")

        box.addLayout(row(button(tr("Apply"), "check", primary=True, slot=self.apply), None))
        box.addStretch(1)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scrollable(body))

    def card(self, box, title):
        c = Card(tr(title))
        box.addWidget(c)
        return c

    def combo(self, card, key, title, options):
        card.add(label(tr(title), "muted"))
        w = card.add(QComboBox())
        for value, text in options:
            w.addItem(tr(text), value)
        w.setCurrentIndex(max(0, w.findData(self.ctx.settings.get(key))))
        self.fields[key] = w.currentData

    def line(self, card, key, title):
        card.add(label(tr(title), "muted"))
        w = card.add(QLineEdit(self.ctx.settings.get(key)))
        w.setLayoutDirection(Qt.LeftToRight)
        self.fields[key] = lambda: w.text().strip()

    def path(self, card, key, title, folder, types=()):
        card.add(label(tr(title), "muted"))
        w = card.add(PathField(self.ctx.settings.get(key), folder, types or (".png",)))
        self.fields[key] = w.value

    def check(self, card, key, title):
        w = card.add(QCheckBox(tr(title)))
        w.setChecked(self.ctx.settings.get(key))
        self.fields[key] = w.isChecked

    def save(self):
        for key, getter in self.fields.items():
            self.ctx.settings.values[key] = getter()
        self.ctx.settings.save()
        self.ctx.state.pop("consent", None)
        if self.key.text():
            if not set_api_key(self.key.text()):
                self.ctx.jobs.notify(tr("No credential vault available; the key is kept for this session only"))
            self.key.clear()

    def apply(self):
        self.save()
        self.main.apply_preferences()

    def test(self):
        self.save()
        self.ai_status.setText(tr("Working") + "...")
        cfg = self.ctx.ai_config()
        cfg["api_key"] = get_api_key()
        job = Job("app.ai.ai_provider:status_job", dict(cfg=cfg))

        def event(kind, *data):
            if kind == "done":
                self.ai_status.setText(tr(data[2] or "Ready"))
            elif kind == "error":
                self.ai_status.setText(tr_error(data[0]))
        self.ctx.jobs.track(job, "AI connection test", [], event)
