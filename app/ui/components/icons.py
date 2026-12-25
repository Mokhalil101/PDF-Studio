"""Lucide icons painted in the current theme colour."""
from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QIconEngine, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from app.core import theme_manager
from config.settings import RESOURCES


@lru_cache(maxsize=256)
def _source(name):
    path = RESOURCES / "icons" / f"{name}.svg"
    if not path.is_file():
        path = RESOURCES / "icons" / "file.svg"
    return path.read_text(encoding="utf-8")


class _Engine(QIconEngine):
    def __init__(self, name, role):
        super().__init__()
        self.name, self.role = name, role

    def paint(self, painter, rect, mode, state):
        role = self.role
        if state == QIcon.On and role == "text2":
            role = "primary"
        if mode == QIcon.Disabled:
            role = "border"
        svg = _source(self.name).replace("currentColor", theme_manager.colors[role])
        side = min(rect.width(), rect.height())
        target = QRectF(rect.x() + (rect.width() - side) / 2, rect.y() + (rect.height() - side) / 2, side, side)
        QSvgRenderer(QByteArray(svg.encode())).render(painter, target)

    def pixmap(self, size, mode, state):
        pm = QPixmap(size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        self.paint(p, pm.rect(), mode, state)
        p.end()
        return pm

    def clone(self):
        return _Engine(self.name, self.role)


def icon(name, role="text2") -> QIcon:
    return QIcon(_Engine(name, role))
