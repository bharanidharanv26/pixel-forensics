import cv2
import numpy as np


def fill(rgb, selection):
    if selection is None or not selection.any() or selection.mean() > 0.1:
        raise ValueError("Select a small region up to 10% for local fill.")
    return cv2.inpaint(rgb, selection.astype(np.uint8) * 255, 3, cv2.INPAINT_TELEA)
