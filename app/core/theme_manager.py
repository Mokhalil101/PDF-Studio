"""Design tokens, stylesheet and fonts."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QPalette

from config.settings import RESOURCES

LIGHT = dict(primary="#2457D6", hover="#1947B7", primary_light="#EAF0FF", bg="#F5F7FB", sidebar="#FFFFFF",
             surface="#FFFFFF", surface2="#F3F6FA", text="#17243A", text2="#64748B", border="#E5EAF2",
             on_primary="#FFFFFF")
DARK = dict(primary="#6B91FF", hover="#85A5FF", primary_light="#243255", bg="#111827", sidebar="#151F30",
            surface="#1C2738", surface2="#223047", text="#F1F5F9", text2="#A0AEC0", border="#2C394D",
            on_primary="#0B1220")
SEMANTIC = dict(success="#16A36A", warning="#D99016", error="#DC4545", info="#2874D9")
colors = {**LIGHT, **SEMANTIC}


def load_fonts():
    for f in (RESOURCES / "fonts").glob("*.[ot]tf"):
        QFontDatabase.addApplicationFont(str(f))


def system_is_dark() -> bool:
    return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark


def apply(app, mode: str, lang: str):
    dark = mode == "dark" or (mode == "system" and system_is_dark())
    colors.update(DARK if dark else LIGHT)
    font = QFont()
    font.setFamilies(["IBM Plex Sans Arabic", "Inter"] if lang == "ar" else ["Inter", "IBM Plex Sans Arabic"])
    font.setPixelSize(14)
    app.setFont(font)
    pal = QPalette()
    for role, key in ((QPalette.Window, "bg"), (QPalette.Base, "surface"), (QPalette.AlternateBase, "surface2"),
                      (QPalette.Button, "surface"), (QPalette.Text, "text"), (QPalette.WindowText, "text"),
                      (QPalette.ButtonText, "text"), (QPalette.Highlight, "primary"),
                      (QPalette.HighlightedText, "on_primary"), (QPalette.PlaceholderText, "text2"),
                      (QPalette.ToolTipBase, "surface"), (QPalette.ToolTipText, "text"), (QPalette.Link, "primary")):
        pal.setColor(role, QColor(colors[key]))
    app.setPalette(pal)
    qss = (RESOURCES / "styles" / "app.qss").read_text(encoding="utf-8")
    for key in sorted(colors, key=len, reverse=True):
        qss = qss.replace("@" + key, colors[key])
    qss = qss.replace("@res", (RESOURCES / "images").as_posix())
    app.setStyleSheet(qss)
