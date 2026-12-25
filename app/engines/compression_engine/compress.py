"""Size reduction: image resampling, font subsetting and object cleanup."""
import os

from app.engines.pdf_engine.common import open_pdf, save_pdf
from app.utils.file_utils import human_size

# dpi threshold, target dpi, JPEG quality
LEVELS = {"light": (220, 200, 85), "balanced": (160, 150, 75), "strong": (110, 96, 55)}


def compress(files, p, outdir, ctx, tag="compressed", images=True):
    doc = open_pdf(files[0], p.get("password", ""))
    before = os.path.getsize(files[0])
    threshold, target, quality = LEVELS.get(p.get("level", "balanced"), LEVELS["balanced"])
    if images:
        doc.rewrite_images(dpi_threshold=threshold, dpi_target=target, quality=quality,
                           lossy=True, lossless=True, bitonal=False, color=True, gray=True)
    ctx.progress(0.6)
    try:
        doc.subset_fonts()
    except Exception:
        pass  # some embedded fonts cannot be subset
    out = save_pdf(doc, outdir, files[0], tag, garbage=4, deflate_images=True,
                   deflate_fonts=True, use_objstms=1)
    after = os.path.getsize(out)
    if after >= before:
        os.remove(out)
        ctx.note(f"No smaller version was possible; the original ({human_size(before)}) is already compact")
        return []
    ctx.note(f"{human_size(before)} to {human_size(after)} ({(1 - after / before) * 100:.0f}% smaller)")
    return [out]


def optimize_images(files, p, outdir, ctx):
    return compress(files, p, outdir, ctx, "images-optimized")


def reduce_size(files, p, outdir, ctx):
    """Lossless: structure cleanup only, no image resampling."""
    return compress(files, p, outdir, ctx, "reduced", images=False)
