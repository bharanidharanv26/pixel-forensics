import cv2
import numpy as np


def refine(g, strength):
    band = cv2.GaussianBlur(g, (0, 0), 0.8) - cv2.GaussianBlur(g, (0, 0), 2)
    return g + np.clip(band, -8, 8) * strength / 100
