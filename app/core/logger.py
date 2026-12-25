"""Rotating file logger. Document contents, passwords and keys are never logged."""
import logging
from logging.handlers import RotatingFileHandler

from config.settings import data_dir

_configured = False


def get_logger(name: str = "pdfstudio") -> logging.Logger:
    global _configured
    if not _configured:
        root = logging.getLogger("pdfstudio")
        root.setLevel(logging.INFO)
        handler = RotatingFileHandler(data_dir() / "pdfstudio.log", maxBytes=1_000_000,
                                      backupCount=3, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        root.addHandler(handler)
        _configured = True
    return logging.getLogger("pdfstudio" if name == "pdfstudio" else f"pdfstudio.{name}")
