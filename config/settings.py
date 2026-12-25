"""Static application constants and per-user paths."""
import os
import sys
from pathlib import Path

APP_NAME = "PDF Studio"
APP_VERSION = "1.0.0"
TAGLINE = "Every Document. Perfectly Managed."

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
RESOURCES = ROOT / "resources"


def data_dir() -> Path:
    base = os.environ.get("PDFSTUDIO_DATA")
    if not base:
        if os.name == "nt":
            base = Path(os.environ.get("APPDATA", Path.home())) / "PDFStudio"
        else:
            base = Path.home() / ".local" / "share" / "PDFStudio"
    p = Path(base)
    p.mkdir(parents=True, exist_ok=True)
    return p


DEFAULTS = {
    "theme": "system",
    "language": "en",
    "output_dir": "",
    "ocr_language": "eng+ara",
    "compression_level": "balanced",
    "tesseract_path": "",
    "libreoffice_path": "",
    "ai_mode": "none",                      # none | local | cloud
    "local_url": "http://127.0.0.1:11434",
    "local_model": "llama3.1",
    "local_embed_model": "",
    "cloud_kind": "openai",                 # openai (compatible) | anthropic
    "cloud_url": "",
    "cloud_model": "",
    "cloud_embed_model": "",
    "confirm_cloud_upload": True,
    "keep_history": True,
    "keep_chats": True,
    "check_updates": False,
    "update_url": "",
    "sidebar_collapsed": False,
    "favorites": ["merge", "compress", "ocr"],
}
