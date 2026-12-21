import cv2
import numpy as np


def adjust(g, s):
    if s.local:
        local = cv2.createCLAHE(clipLimit=1.6, tileGridSize=(8, 8)).apply(g.clip(0, 255).astype("uint8"))
        g = g + (local - g) * s.local / 200
    t = np.clip(g / 255, 0, 1)
    return (
        (g - 127.5) * (1 + s.contrast / 100)
        + 127.5
        + s.brightness
        + s.shadows * (1 - t) ** 2
        + s.highlights * t * t
    )
