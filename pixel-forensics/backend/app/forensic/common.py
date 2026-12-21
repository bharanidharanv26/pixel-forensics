import cv2
import numpy as np
from skimage.metrics import structural_similarity


def result(method, limits, metrics=None, views=None, status="completed", series=None):
    return dict(
        status=status,
        methodology={"description": method},
        limitations=[limits],
        measurements={"values": metrics or {}, "series": series or []},
        views=views or {},
    )


def scale(x):
    lo, hi = np.percentile(x, [0.5, 99.5])
    return np.clip((x - lo) * 255 / max(1e-6, hi - lo), 0, 255).astype("uint8")


def heat(x):
    return cv2.applyColorMap(scale(x), cv2.COLORMAP_INFERNO)[:, :, ::-1]


def metrics(a, b):
    delta = a.astype(np.float32) - b
    mse = float(np.mean(delta**2))
    return {
        "MAE": float(np.abs(delta).mean()),
        "MSE": mse,
        "PSNR (dB)": float(10 * np.log10(255**2 / mse)) if mse else "∞",
        "SSIM": "Sample too narrow"
        if min(a.shape[:2]) < 3
        else float(
            structural_similarity(
                a,
                b,
                data_range=255,
                channel_axis=-1,
                win_size=min(7, 2 * ((min(a.shape[:2]) - 1) // 2) + 1),
            )
        ),
    }


def series(array):
    return [{"x": i, "y": float(v)} for i, v in enumerate(array)]
