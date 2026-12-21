import os
from functools import lru_cache

import cv2
import numpy as np

from .common import heat, metrics, result, series

MODEL = "google/ddpm-cifar10-32"
LIMITS = "Experimental 32×32 CIFAR-10 prior. Downsampling, domain shift and noise affect error. Reconstruction cannot authenticate the source."
METHOD = f"{MODEL} · 32×32 RGB scaled to [−1,1]. Fixed CPU seed 42, forward noise at t=200, deterministic DDIM steps 200 → 0 at stride 20."


@lru_cache(maxsize=1)
def load():
    import torch
    from diffusers import DDIMScheduler, UNet2DModel

    path = os.getenv("DDPM_PATH") or MODEL
    model = (
        UNet2DModel.from_pretrained(path, use_safetensors=True)
        .eval()
        .to("cuda" if torch.cuda.is_available() else "cpu")
    )
    return model, DDIMScheduler.from_pretrained(path, timestep_spacing="leading")


def analyze(rgb, enabled):
    if not enabled or os.getenv("ENABLE_DIFFUSION") != "1":
        why = "Not requested." if not enabled else "Diffusion is disabled on this worker."
        return result(METHOD, why + " " + LIMITS, status="skipped")
    import torch

    net, scheduler = load()
    a = cv2.resize(rgb, (32, 32), interpolation=cv2.INTER_AREA)
    with torch.inference_mode():
        x = torch.from_numpy(a).permute(2, 0, 1)[None].float().to(net.device) / 127.5 - 1
        noise = torch.randn(x.shape, generator=torch.Generator().manual_seed(42)).to(net.device)
        scheduler.set_timesteps(50, device=net.device)
        x = scheduler.add_noise(x, noise, torch.tensor([200], device=net.device))
        for t in scheduler.timesteps[-11:]:
            x = scheduler.step(net(x, t).sample, t, x, eta=0).prev_sample
        b = ((x[0].permute(1, 2, 0).cpu().numpy() + 1) * 127.5).round().clip(0, 255).astype("uint8")
    err = np.abs(a.astype(float) - b).mean(2)
    return result(
        METHOD,
        LIMITS,
        metrics(a, b),
        {"Reconstruction": b, "Difference": heat(err), "Model input": a},
        series=series(err.mean(0)),
    )
