from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QSize, Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QFrame, QPushButton, QVBoxLayout

from app.core.language_manager import is_rtl, tr
from app.ui.components.icons import icon
from app.ui.components.widgets import button, label, row

PAGES = [("home", "Home", "house"), ("tools", "PDF Tools", "wrench"), ("editor", "PDF Editor", "file-pen-line"),
         ("ocr", "OCR & Scanner", "scan-text"), ("ai", "AI Assistant", "sparkles"),
         ("converter", "Document Converter", "repeat"), ("library", "Document Library", "library"),
         ("automation", "Automation Center", "workflow"), ("protect", "Sign & Protect", "shield-check"),
         ("history", "History", "history"), ("settings", "Settings", "settings")]


class Sidebar(QFrame):
    navigate = Signal(str)

    def __init__(self, collapsed, on_collapse):
        super().__init__()
        self.setObjectName("sidebar")
        self.collapsed, self.on_collapse = collapsed, on_collapse
        box = QVBoxLayout(self)
        box.setContentsMargins(12, 14, 12, 14)
        box.setSpacing(4)
        self.brand = label("PDF Studio", "brand")
        box.addLayout(row(self.brand, None, button("", "panel-left", slot=self.toggle, tip=tr("Collapse sidebar"))))
        box.addSpacing(12)
        self.group = QButtonGroup(self)
        self.buttons = {}
        for key, title, ic in PAGES:
            b = QPushButton()
            b.setObjectName("nav")
            b.setProperty("rtl", is_rtl())
            b.setIcon(icon(ic))
            b.setIconSize(QSize(20, 20))
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(tr(title))
            b.setAccessibleName(tr(title))
            b.clicked.connect(lambda _=False, k=key: self.navigate.emit(k))
            self.group.addButton(b)
            self.buttons[key] = (b, title)
            box.addWidget(b)
        box.addStretch(1)
        self.anim = QPropertyAnimation(self, b"minimumWidth", self)
        self.anim.setDuration(160)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self.setMaximumWidth)
        self.setFixedWidth(68 if collapsed else 260)
        self._labels()

    def _labels(self):
        self.brand.setVisible(not self.collapsed)
        for b, title in self.buttons.values():
            b.setText("" if self.collapsed else "  " + tr(title).replace("&", "&&"))

    def toggle(self):
        self.collapsed = not self.collapsed
        self.anim.setStartValue(self.width())
        self.anim.setEndValue(68 if self.collapsed else 260)
        self._labels()
        self.anim.start()
        self.on_collapse(self.collapsed)

    def select(self, key):
        self.buttons[key][0].setChecked(True)
