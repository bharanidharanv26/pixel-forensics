import numpy as np
from scipy.signal import find_peaks

from .common import heat, result, scale, series


def analyze(g):
    h, w = g.shape
    mag = np.log1p(np.abs(np.fft.fftshift(np.fft.fft2(g))))
    y, x = np.ogrid[:h, :w]
    radius = np.hypot((y - h // 2) / h, (x - w // 2) / w)
    bins = (radius * 200).astype(int)
    means = np.bincount(bins.ravel(), mag.ravel(), minlength=101) / np.maximum(
        1, np.bincount(bins.ravel(), minlength=101)
    )
    peaks, props = find_peaks(means[1:101], prominence=0.25)
    peak = float(peaks[props["prominences"].argmax()] + 1) / 200 if len(peaks) else "None resolved"
    return result(
        "Centered FFT2 with log(1 + magnitude). Radial mean in 0.005 cycle/pixel bins. Local peaks use ≥0.25 log-unit prominence; DC excluded from peak search.",
        "Natural repetition, resizing and JPEG encoding can all create spectral peaks. An anomaly alone cannot establish generation.",
        {
            "Mean log magnitude": float(mag.mean()),
            "Radial peaks": len(peaks),
            "Strongest (cycles/px)": peak,
        },
        {"Spectrum": scale(mag), "Heatmap": heat(mag)},
        series=series(means[:101]),
    )
