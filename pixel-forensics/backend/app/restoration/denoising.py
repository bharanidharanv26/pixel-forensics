import os
from functools import lru_cache

import cv2
import numpy as np


@lru_cache(maxsize=1)
def weights():
    import torch
    from huggingface_hub import hf_hub_download

    path = hf_hub_download("deepinv/dncnn", "dncnn_sigma2_color.pth")
    data = torch.load(
        path, map_location="cuda" if torch.cuda.is_available() else "cpu", weights_only=True
    )
    return [
        (data[key + ".weight"], data[key + ".bias"])
        for key in ["in_conv", *(f"conv_list.{i}" for i in range(18)), "out_conv"]
    ]


def neural(rgb):
    if os.getenv("ENABLE_NEURAL") != "1":
        raise ValueError("Neural denoising disabled")
    import torch

    layers = weights()
    out = np.empty_like(rgb)
    with torch.inference_mode():
        for y in range(0, len(rgb), 256):
            for x in range(0, rgb.shape[1], 256):
                top, left = max(0, y - 20), max(0, x - 20)
                tile = rgb[top : y + 276, left : x + 276]
                t = torch.from_numpy(tile).to(layers[0][0].device).permute(2, 0, 1)[None] / 255
                a = t
                for i, (w, b) in enumerate(layers):
                    a = torch.nn.functional.conv2d(a, w, b, padding=1)
                    if i < 19:
                        a = a.relu()
                clean = ((t + a)[0].permute(1, 2, 0) * 255).clamp(0, 255).round().byte().cpu().numpy()
                out[y : y + 256, x : x + 256] = clean[y - top : y - top + 256, x - left : x - left + 256]
    return out


def apply(rgb, s):
    if not s.noise:
        return rgb
    match s.filter:
        case "Gaussian":
            clean = cv2.GaussianBlur(rgb, (5, 5), 1.1)
        case "Median":
            clean = cv2.medianBlur(rgb, 3)
        case "Non-local means":
            clean = cv2.fastNlMeansDenoisingColored(rgb[:, :, ::-1], None, 9, 8, 7, 15)[:, :, ::-1]
        case "Wavelet":
            from skimage.restoration import denoise_wavelet

            clean = (
                (denoise_wavelet(rgb, channel_axis=-1, rescale_sigma=True) * 255)
                .clip(0, 255)
                .astype("uint8")
            )
        case "Neural":
            clean = neural(rgb)
        case _:
            clean = cv2.bilateralFilter(rgb, 7, 35, 3)
    t = s.noise / 100
    # Attenuate smoothing at edges and retain source chromatic differences.
    delta = clean.astype(np.float32) - rgb
    luma = cv2.cvtColor(delta, cv2.COLOR_RGB2GRAY)
    weight = t * (1 - s.detail / 100 * np.minimum(1, np.abs(luma) / 14))
    delta = delta * (1 - s.color / 100) + luma[:, :, None] * s.color / 100
    return (rgb + delta * weight[:, :, None]).round().clip(0, 255).astype("uint8")
