import cv2
import numpy as np


def refine(g, strength):
    high = g - cv2.GaussianBlur(g, (5, 5), 1)
    boost = np.clip(high, -10, 10) * np.exp(-((high / 25) ** 2))
    return g + boost * strength / 100
