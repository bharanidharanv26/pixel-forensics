import cv2
import numpy as np

from .common import heat, result, scale, series


def analyze(g, sigma=1.2, kernel=7):
    r = g - cv2.GaussianBlur(g, (kernel, kernel), sigma)
    # Box-filter rounding can produce tiny negative values in flat regions.
    energy = np.sqrt(np.maximum(cv2.blur(r * r, (9, 9)), 0))
    hist = np.histogram(np.clip(r, -32, 32), bins=65, range=(-32.5, 32.5))[0]
    return result(
        f"Grayscale minus Gaussian blur (σ {sigma}, {kernel}×{kernel}). Heat shows local RMS energy. Histogram bins span −32 to +32, clipped at the ends.",
        "High-pass residuals include scene edges, textures and compression. They do not isolate sensor noise.",
        {"Mean": float(r.mean()), "Variance": float(r.var()), "Std deviation": float(r.std())},
        {"Residual": scale(r), "Heatmap": heat(energy), "Grayscale": g.astype("uint8")},
        series=series(hist),
    )
