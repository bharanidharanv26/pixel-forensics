import numpy as np

from app.services.images import gray

from . import deblocking, denoising, edge_refinement, inpainting, lighting, texture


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
