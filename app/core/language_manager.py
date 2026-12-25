"""English source strings are the keys; Arabic comes from resources/translations/ar.json."""
import json
import re

from config.settings import RESOURCES

_table = {}
_lang = "en"
missing = set()      # untranslated strings seen at run time (used by tests)


def set_language(lang: str):
    global _lang, _table
    _lang = "ar" if lang == "ar" else "en"
    _table = {}
    if _lang == "ar":
        _table = json.loads((RESOURCES / "translations" / "ar.json").read_text(encoding="utf-8"))


def language() -> str:
    return _lang


def is_rtl() -> bool:
    return _lang == "ar"


def tr(text: str) -> str:
    if _lang == "ar" and text and text not in _table:
        missing.add(text)
    return _table.get(text, text)


def tr_error(text: str) -> str:
    """Translate an engine message, matching templates such as 'File not found: {}'."""
    if _lang == "en" or text in _table:
        return tr(text)
    for key, value in _table.items():
        if "{}" not in key:
            continue
        match = re.fullmatch("(.*?)".join(map(re.escape, key.split("{}"))), text, re.S)
        if match:
            parts = value.split("{}")
            return "".join(a + b for a, b in zip(parts, [*match.groups(), ""]))
    return text
