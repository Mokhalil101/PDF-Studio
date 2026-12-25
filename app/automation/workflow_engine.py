"""Run a chain of operations on one file."""
import shutil
import tempfile
from pathlib import Path

from app.engines import registry
from app.utils.file_utils import unique_path


def run_chain(steps, source, outdir, ctx=None, base=0.0, span=1.0):
    ctx = ctx or registry.Context()
    with tempfile.TemporaryDirectory(prefix="pdfstudio-wf-") as tmp:
        current = source
        for i, step in enumerate(steps):
            stage = Path(tmp) / str(i)
            stage.mkdir()
            sub = registry.Context(lambda kind, f, m, i=i: ctx.progress(base + span * (i + f) / len(steps), m))
            ctx.progress(base + span * i / len(steps), registry.OPS[step["op"]].label)
            out = registry.run(step["op"], [current], step.get("params", {}), str(stage), sub)
            if out:     # compression may produce nothing when it cannot shrink the file
                current = out[0]
        if current == source:
            suffix = Path(source).suffix
        else:
            suffix = Path(current).suffix
        target = unique_path(outdir, Path(source).stem + "_processed", suffix)
        shutil.copy2(current, target)
    return target
