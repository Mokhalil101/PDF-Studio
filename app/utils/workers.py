"""Background jobs in separate processes: MuPDF is not thread-safe, and processes can be cancelled."""
import importlib
import multiprocessing as mp
import queue
import shutil
import tempfile
import time

from app.utils.validators import UserError


def _child(func_path, kwargs, out):
    from app.core.logger import get_logger
    from app.engines.registry import Context
    ctx = Context(lambda *msg: out.put(msg))
    try:
        module, name = func_path.split(":")
        value = getattr(importlib.import_module(module), name)(ctx=ctx, **kwargs)
        out.put(("done", value, ctx.notes, "\n\n".join(ctx.texts)))
    except UserError as exc:
        out.put(("error", str(exc)))
    except MemoryError:
        out.put(("error", "Not enough memory to process this document"))
    except PermissionError:
        out.put(("error", "Permission denied. The file may be open in another program"))
    except Exception as exc:
        get_logger("worker").error("%s failed: %s", func_path, type(exc).__name__)
        out.put(("error", f"Processing failed ({type(exc).__name__}). The file may be damaged"))


class Job:
    """Poll from the UI thread. events() yields ('progress'|'done'|'error', ...)."""

    def __init__(self, func_path, kwargs, cleanup_dir=None):
        context = mp.get_context("spawn")
        self.queue = context.Queue()
        self.process = context.Process(target=_child, args=(func_path, kwargs, self.queue), daemon=True)
        self.cleanup_dir = cleanup_dir
        self.started = time.monotonic()
        self.finished = False
        self.process.start()

    def events(self):
        dead = not self.process.is_alive()
        while not self.finished:
            try:
                event = self.queue.get(timeout=0.2 if dead else 0)
            except queue.Empty:
                if dead:
                    self._finish()
                    yield ("error", "The worker process stopped unexpectedly")
                return
            if event[0] in ("done", "error"):
                self._finish()
            yield event

    def _finish(self):
        self.finished = True
        self.process.join(5)
        if self.cleanup_dir:
            shutil.rmtree(self.cleanup_dir, ignore_errors=True)

    def cancel(self):
        if not self.finished:
            self.process.kill()
            self._finish()

    @property
    def duration(self):
        return time.monotonic() - self.started


def operation(ctx, op_id, files, params, outdir, stage):
    """Job entry point: write into a staging folder, publish only complete results."""
    from pathlib import Path
    from app.engines import registry
    from app.utils.file_utils import unique_path
    produced = registry.run(op_id, files, params, stage, ctx)
    final = []
    for path in produced:
        p = Path(path)
        target = unique_path(outdir, p.stem, p.suffix)
        shutil.move(path, target)
        final.append(target)
    return final


def operation_job(op_id, files, params, outdir):
    from pathlib import Path
    Path(outdir).mkdir(parents=True, exist_ok=True)
    stage = tempfile.mkdtemp(prefix=".pdfstudio-", dir=outdir)
    return Job("app.utils.workers:operation",
               dict(op_id=op_id, files=files, params=params, outdir=outdir, stage=stage), stage)
