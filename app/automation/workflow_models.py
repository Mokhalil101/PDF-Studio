"""Workflow definitions and their storage."""
import json
from dataclasses import dataclass, field

from app.engines.registry import OPS
from app.utils.validators import UserError

SECRET_KEYS = {"password", "new_password", "owner_password"}


@dataclass
class Workflow:
    name: str
    steps: list = field(default_factory=list)   # [{"op": id, "params": {...}}]
    id: int = 0

    def validate(self):
        if not self.name.strip():
            raise UserError("Give the workflow a name")
        if not self.steps:
            raise UserError("Add at least one step")
        for i, s in enumerate(self.steps):
            op = OPS.get(s.get("op"))
            if not op or not op.chain:
                raise UserError("The workflow contains an unsupported step")
            if op.id == "ocr" and s.get("params", {}).get("output", "searchable") != "searchable" and i != len(self.steps) - 1:
                raise UserError("OCR text output can only be the last step")
            if op.id == "protect" and i != len(self.steps) - 1:
                raise UserError("Password Protection must be the last step")


TEMPLATES = [
    Workflow("Scan cleanup", [{"op": "ocr", "params": {}}, {"op": "compress", "params": {"level": "balanced"}}]),
    Workflow("Prepare for sharing", [{"op": "metadata", "params": {}},
                                     {"op": "watermark", "params": {"text": "CONFIDENTIAL"}},
                                     {"op": "page_numbers", "params": {"format": "{n} / {total}"}}]),
    Workflow("OCR, compress, watermark, number", [{"op": "ocr", "params": {}}, {"op": "compress", "params": {}},
                                                  {"op": "watermark", "params": {"text": "COPY"}},
                                                  {"op": "page_numbers", "params": {}}]),
]


class WorkflowStore:
    def __init__(self, db):
        self.db = db

    def all(self):
        return [Workflow(r["name"], json.loads(r["steps"]), r["id"])
                for r in self.db.query("SELECT * FROM workflows ORDER BY name")]

    def save(self, wf):
        wf.validate()
        steps = json.dumps([{"op": s["op"], "params": {k: v for k, v in s.get("params", {}).items()
                                                      if k not in SECRET_KEYS}} for s in wf.steps])
        if wf.id:
            self.db.execute("UPDATE workflows SET name=?, steps=? WHERE id=?", (wf.name, steps, wf.id))
        else:
            wf.id = self.db.execute("INSERT INTO workflows(name,steps) VALUES(?,?)", (wf.name, steps))
        return wf

    def delete(self, wf_id):
        self.db.execute("DELETE FROM workflows WHERE id=?", (wf_id,))

    def duplicate(self, wf):
        return self.save(Workflow(wf.name + " (copy)", json.loads(json.dumps(wf.steps))))
