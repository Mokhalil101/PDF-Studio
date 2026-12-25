import os
import time

import pymupdf
import pytest

from app.automation.batch_processor import run_batch
from app.automation.workflow_models import TEMPLATES, Workflow, WorkflowStore
from app.database.database import Database
from app.engines import registry
from app.utils.validators import UserError
from app.utils.workers import operation_job
from conftest import make_pdf


def wait(job, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        for event in job.events():
            if event[0] in ("done", "error"):
                return event
        time.sleep(.02)
    raise AssertionError("job timed out")


def test_workflow_store_never_keeps_passwords():
    store = WorkflowStore(Database())
    wf = store.save(Workflow("w", [{"op": "protect", "params": {"new_password": "abc123", "allow_print": True}}]))
    assert "abc123" not in str(store.all()[0].steps)
    store.duplicate(wf)
    assert len(store.all()) == 2
    store.delete(wf.id)
    assert len(store.all()) == 1


def test_validation():
    for steps in ([], [{"op": "merge"}], [{"op": "protect"}, {"op": "rotate"}]):
        with pytest.raises(UserError):
            Workflow("x", steps).validate()
    for t in TEMPLATES:
        t.validate()


def test_batch_runs_chain_and_isolates_errors(tmp_path, pdf):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"junk")
    results = run_batch(TEMPLATES[1].steps, [pdf, str(bad)], str(tmp_path / "out"), registry.Context())
    assert results[0]["output"] and not results[0]["error"]
    assert results[1]["error"] and not results[1]["output"]
    with pymupdf.open(results[0]["output"]) as d:
        assert "CONFIDENTIAL" in d[0].get_text() and "1 / 3" in d[0].get_text()


def test_worker_process_success_error_cancel(tmp_path, pdf):
    out = tmp_path / "out"
    kind, value, *_ = wait(operation_job("rotate", [pdf], {}, str(out)))
    assert kind == "done" and os.path.isfile(value[0])
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"junk")
    assert wait(operation_job("rotate", [str(bad)], {}, str(out)))[0] == "error"
    large = make_pdf(tmp_path / "large.pdf", 800)
    job = operation_job("watermark", [large], {"text": "x"}, str(out))
    job.cancel()
    assert sorted(os.listdir(out)) == ["sample_rotated.pdf"]      # no partial files left behind
