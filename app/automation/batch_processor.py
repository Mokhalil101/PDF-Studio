"""Apply a workflow to many files, isolating errors per file."""
from pathlib import Path

from app.automation.workflow_engine import run_chain
from app.core.logger import get_logger
from app.utils.validators import UserError


def run_batch(steps, files, outdir, ctx):
    results = []
    for n, source in enumerate(files):
        try:
            out = run_chain(steps, source, outdir, ctx, n / len(files), 1 / len(files))
            results.append({"source": source, "output": out, "error": ""})
        except UserError as exc:
            results.append({"source": source, "output": "", "error": str(exc)})
        except Exception as exc:
            get_logger("batch").error("step failed: %s", type(exc).__name__)
            results.append({"source": source, "output": "", "error": f"Processing failed ({type(exc).__name__})"})
        ctx.progress((n + 1) / len(files), Path(source).name)
    return results


def batch_job(ctx, steps, files, outdir):
    return run_batch(steps, files, outdir, ctx)
