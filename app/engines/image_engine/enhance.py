"""OpenCV preprocessing for OCR."""
import cv2
import numpy as np


def estimate_skew(gray) -> float:
    """Angle in degrees that straightens text lines (projection-profile search)."""
    scale = 800 / max(gray.shape)
    small = cv2.resize(gray, None, fx=scale, fy=scale) if scale < 1 else gray
    ink = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]
    h, w = ink.shape

    def score(angle):
        m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1)
        rows = cv2.warpAffine(ink, m, (w, h), flags=cv2.INTER_NEAREST).sum(axis=1, dtype=np.float64)
        return float(np.sum(np.diff(rows) ** 2))

    coarse = max(np.arange(-10, 10.1, 1.0), key=score)
    best = max(np.arange(coarse - 1, coarse + 1.05, 0.2), key=score)
    return float(best) if score(best) > score(0) * 1.02 else 0.0


def rotate_image(img, angle: float):
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1)
    return cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))


def enhance(img, deskew=True, denoise=False, contrast=False):
    """Return (processed grayscale image, applied skew angle)."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    if denoise:
        gray = cv2.fastNlMeansDenoising(gray, None, 10)
    if contrast:
        gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    angle = 0.0
    if deskew:
        angle = estimate_skew(gray)
        if abs(angle) >= 0.3:
            gray = rotate_image(gray, angle)
        else:
            angle = 0.0
    return gray, angle
