"""Safe file helpers: never overwrite, find external tools."""
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path


def unique_path(directory, stem: str, suffix: str) -> str:
    """Return a path that does not exist yet (name, name (2), ...)."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    candidate = directory / f"{stem}{suffix}"
    n = 2
    while candidate.exists():
        candidate = directory / f"{stem} ({n}){suffix}"
        n += 1
    return str(candidate)


def sha256(path, chunk=1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while data := fh.read(chunk):
            h.update(data)
    return h.hexdigest()


def human_size(n) -> str:
    n = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def find_tool(name: str, override: str = "") -> str:
    """Locate tesseract or soffice: user setting, PATH, then common Windows folders."""
    if override and Path(override).is_file():
        return override
    found = shutil.which(name)
    if found:
        return found
    roots = [os.environ.get(k) for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
    rel = {"tesseract": ["Tesseract-OCR/tesseract.exe", "Programs/Tesseract-OCR/tesseract.exe"],
           "soffice": ["LibreOffice/program/soffice.exe"]}.get(name, [])
    for root in filter(None, roots):
        for r in rel:
            if (Path(root) / r).is_file():
                return str(Path(root) / r)
    return ""


def run_hidden(cmd, **kw):
    """subprocess.run without flashing a console window on Windows."""
    if os.name == "nt":
        kw.setdefault("creationflags", 0x08000000)
    kw.setdefault("stdin", subprocess.DEVNULL)
    return subprocess.run(cmd, capture_output=True, **kw)


def open_path(path: str):
    """Open a file or folder with the operating system."""
    if os.name == "nt":
        os.startfile(path)  # noqa: S606
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])
