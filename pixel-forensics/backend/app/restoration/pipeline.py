import numpy as np

from app.schemas.inputs import Edit
from app.services.images import gray

from . import deblocking, denoising, edge_refinement, inpainting, lighting, texture


def automatic(values):
    """Choose gentle visual adjustments without using an origin prediction."""
    grain = values["Noise proxy"] > 5
    halos = values["Near-edge ripple"] > 35
    soft = values["Edge variance"] < 45
    light = values["Mean light"]
    return Edit(
        mode="Custom",
        noise=32 if grain else 16 if halos else 8,
        detail=85,
        color=100,
        deblock=30 if values["Block excess"] > 1 else 0,
        texture=0 if grain or halos else 6,
        edge=0 if grain or halos else 16 if soft else 6,
        shadows=6 if 12 < light < 65 else 0,
        highlights=-6 if 200 < light < 243 else 0,
    )


def apply(rgb, s, mask=None):
    # Blue = selected, red = protected. Any protection takes precedence.
    selected = protected = None
    if mask is not None:
        if mask.shape != rgb.shape:
            raise ValueError("Mask dimensions differ")
        protected = mask[:, :, 0] > 0
        selected = (mask[:, :, 2] > 0) & ~protected
    out = inpainting.fill(rgb, selected) if s.inpaint else rgb
    out = denoising.apply(deblocking.apply(out, s.deblock), s)
    g = gray(out)
    adjusted = lighting.adjust(texture.refine(g, s.texture), s)
    diff = edge_refinement.refine(adjusted, s.edge) - g
    out = (
        (out + diff[:, :, None] + np.array([s.warmth / 2, 0, -s.warmth / 2], np.float32))
        .round()
        .clip(0, 255)
        .astype("uint8")
    )
    if mask is not None:
        if (mask[:, :, 2] > 0).any():
            out[~selected] = rgb[~selected]
        out[protected] = rgb[protected]
    return out
