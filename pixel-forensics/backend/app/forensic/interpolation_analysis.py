import cv2
import numpy as np

from .common import heat, result, series
from .prnu_analysis import corr


def analyze(g):
    h, w = g.shape
    x = g[:, :-1]
    y = g[:, 1:]

    def avg(a):
        return cv2.blur(a, (9, 9))

    mx, my = avg(x), avg(y)
    rho = (avg(x * y) - mx * my) / np.sqrt(
        np.maximum(0, avg(x * x) - mx**2) * np.maximum(0, avg(y * y) - my**2) + 1e-3
    )
    err = np.abs(cv2.Laplacian(g, cv2.CV_32F) / 4)
    phases = [float(err[:, s::8].mean()) for s in range(8)]
    crop = g[max(0, h // 2 - 32) : h // 2 + 32, max(0, w // 2 - 32) : w // 2 + 32]
    return result(
        "9×9 horizontal neighbor correlations, four-neighbor prediction errors and mean error by column phase modulo 8. Center pixels enlarged 8×.",
        "High correlation or phase variation can reflect ordinary interpolation, compression or regular texture. These measures are not generator-specific.",
        {
            "Horizontal NCC": corr(x, y),
            "Vertical NCC": corr(g[1:], g[:-1]),
            "Prediction MAE": float(err.mean()),
            "Phase spread": float(np.std(phases)),
        },
        {
            "Heatmap": heat(err),
            "Correlation": heat(rho.clip(-1, 1)),
            "Pixels": cv2.resize(crop.astype("uint8"), None, fx=8, fy=8, interpolation=0),
        },
        series=series(phases),
    )
