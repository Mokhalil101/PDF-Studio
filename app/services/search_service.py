"""Text normalisation for Arabic-aware search."""
import re
import unicodedata

_MARKS = re.compile("[\u0610-\u061a\u064b-\u065f\u0670\u0640]")
_MAP = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي"})


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "").casefold()
    return _MARKS.sub("", text).translate(_MAP)


def tokens(text: str) -> list:
    out = []
    for w in re.findall(r"\w+", normalize(text)):
        if len(w) > 4 and w.startswith("ال"):
            w = w[2:]
        out.append(w)
    return out
