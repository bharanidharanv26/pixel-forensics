import cv2
import numpy as np

from .common import heat, result, scale, series

MESSAGE = "Insufficient camera reference data for reliable PRNU analysis."


def residual(g):
    r = g - cv2.GaussianBlur(g, (5, 5), 1)
    return r - r.mean(0) - r.mean(1, keepdims=True) + r.mean()


def corr(x, y):
    x = x - x.mean()
    y = y - y.mean()
    return float(np.sum(x * y) / max(1e-9, np.linalg.norm(x) * np.linalg.norm(y)))


def analyze(g, refs):
    method = "Intensity-weighted residual fingerprint Σ(IR)/Σ(I²), compared with the query residual using normalized correlation. Tiles show local agreement."
    limits = "Exploratory only. Use many aligned, evenly lit images from the same device. Scene leakage, crop, denoising, saturation and compression bias this estimate."
    num = np.zeros_like(g)
    den = np.zeros_like(g)
    n = 0
    for a in refs:
        if (
            a.shape != g.shape
            or np.array_equal(a, g)
            or np.mean((a > 15) & (a < 241)) < 0.7
            or a.std() < 0.5
        ):
            continue
        num += residual(a) * a
        den += a * a
        n += 1
    if n < 3 or g.std() < 0.5:
        return result(method, MESSAGE + " " + limits, {"Usable references": n}, status="insufficient")
    k = num / (den + 1e-6)
    x = residual(g)
    y = k * g
    h, w = x.shape
    grid = np.array(
        [
            [corr(x[i : i + 64, j : j + 64], y[i : i + 64, j : j + 64]) for j in range(0, w, 64)]
            for i in range(0, h, 64)
        ]
    )
    return result(
        method,
        limits,
        {"NCC": corr(x, y), "Usable references": n},
        {
            "Correlation": heat(cv2.resize(grid, (w, h), interpolation=cv2.INTER_NEAREST)),
            "Fingerprint": scale(k),
        },
        series=series(grid.mean(1)),
    )
