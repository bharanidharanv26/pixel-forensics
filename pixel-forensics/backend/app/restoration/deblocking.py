import cv2
import numpy as np


def apply(rgb, strength):
    if not strength:
        return rgb
    out = rgb.copy()
    for view in (out, out.transpose(1, 0, 2)):
        # Only smooth low-amplitude transitions touching 8-pixel block boundaries.
        for i in (7, 8):
            band = view[:, i::8].astype(np.float32)
            if not band.size:
                continue
            left = view[:, i - 1 :: 8][:, : band.shape[1]].astype(np.float32)
            right = view[:, np.minimum(np.arange(i, view.shape[1], 8) + 1, view.shape[1] - 1)]
            d = (left + right) / 2 - band
            weight = np.exp(-np.mean(d * d, axis=2, keepdims=True) / 100)
            view[:, i::8] = np.round(band + d * weight * strength / 180).astype("uint8")
    return out


def inspect(rgb):
    g = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    dx = np.abs(np.diff(g, axis=1))
    dy = np.abs(np.diff(g, axis=0))
    excess = (dx[:, 7::8].mean() + dy[7::8].mean() - dx.mean() - dy.mean()) / 2
    lap = cv2.Laplacian(g, cv2.CV_32F)
    energy = cv2.blur(np.abs(lap), (15, 15))
    edge = cv2.Canny(g.astype("uint8"), 70, 140)
    near = (cv2.dilate(edge, np.ones((5, 5), np.uint8)) > 0) & (edge == 0)
    chroma = cv2.cvtColor(rgb, cv2.COLOR_RGB2YCrCb)[:, :, 1:].astype(np.float32)
    values = {
        "Noise proxy": np.median(np.abs(lap)) / 3.016,
        "Block excess": excess,
        "Texture variation": energy.std(),
        "Near-edge ripple": np.abs(lap[near]).mean() if near.any() else 0,
        "Chroma variation": np.abs(chroma - cv2.blur(chroma, (3, 3))).mean(),
        "Edge variance": lap.var(),
        "Mean light": g.mean(),
    }
    findings = []
    for test, msg in [
        (excess > 1, "Possible JPEG blocking"),
        (values["Noise proxy"] > 5, "Fine noise or grain"),
        (energy.std() > 22, "Uneven texture or detailed scene"),
        (lap.var() < 45, "Low edge definition"),
        (g.mean() < 65, "Dark exposure"),
        (g.mean() > 200, "Bright exposure"),
        (values["Near-edge ripple"] > 35, "Check edges for ringing"),
        (values["Chroma variation"] > 5, "Check color speckling"),
    ]:
        if test:
            findings.append(msg)
    return {"measurements": {k: round(float(v), 3) for k, v in values.items()}, "findings": findings}
