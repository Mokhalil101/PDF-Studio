"""JSON-backed persistent settings."""
import json
import os

from config.settings import DEFAULTS, data_dir


class SettingsManager:
    def __init__(self, path=None):
        self.path = path or data_dir() / "settings.json"
        self.values = dict(DEFAULTS)
        try:
            stored = json.loads(self.path.read_text(encoding="utf-8"))
            self.values.update({k: v for k, v in stored.items() if k in DEFAULTS})
        except (OSError, ValueError, AttributeError):
            pass

    def get(self, key):
        return self.values[key]

    def set(self, key, value):
        if key not in DEFAULTS:
            raise KeyError(key)
        self.values[key] = value
        self.save()

    def save(self):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.values, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    def output_dir(self):
        from pathlib import Path
        chosen = self.values["output_dir"]
        p = Path(chosen) if chosen else Path.home() / "Documents" / "PDF Studio"
        p.mkdir(parents=True, exist_ok=True)
        return str(p)
