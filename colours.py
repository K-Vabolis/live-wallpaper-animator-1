"""Automatic colour matching: every wallpaper takes on the colours and tones of the biggest monitor's."""
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image

from media import is_video

STRENGTH = 0.95  # 0 = leave colours alone, 1 = full match


@lru_cache(maxsize=64)
def stats(path):
    """How the brightness is spread, plus the average and spread of the two colour channels."""
    if is_video(path):
        cap = cv2.VideoCapture(path)
        cap.set(cv2.CAP_PROP_POS_FRAMES, cap.get(cv2.CAP_PROP_FRAME_COUNT) // 2)  # first frames are often black
        ok, frame = cap.read()
        cap.release()
        if not ok:
            raise OSError("This video could not be read.")
        pic = cv2.cvtColor(cv2.resize(frame, (128, 128)), cv2.COLOR_BGR2RGB)
    else:
        with Image.open(path) as im:
            pic = np.asarray(im.convert("RGB").resize((128, 128)))
    lab = cv2.cvtColor(pic, cv2.COLOR_RGB2LAB)
    n = np.bincount(lab[..., 0].ravel(), minlength=256)
    tint = lab[..., 1:].reshape(-1, 2).astype(np.float32)
    return ((np.cumsum(n) - n / 2) / n.sum()).tolist(), tint.mean(0).tolist(), tint.std(0).tolist()


def target(paths):
    """paths: the reference first."""
    for path in paths:
        try:
            return stats(path)
        except OSError:
            pass
    return None


def table(path, goal):
    """A lookup table (brightness, colour, colour) that gives this wallpaper the reference's look."""
    (cdf, mean, spread), (gcdf, gmean, gspread) = stats(path), goal
    v = np.arange(256, dtype=np.float32)
    channels = [np.interp(cdf, gcdf, v)]
    for c in range(2):
        ratio = min(1.6, gspread[c] / max(spread[c], 1))
        channels.append((v - mean[c]) * ratio + gmean[c])
    mixed = v[:, None] + (np.stack(channels, axis=1) - v[:, None]) * STRENGTH
    return np.clip(mixed, 0, 255).round().astype(np.uint8).reshape(256, 1, 3)


def recolour(rgb, lut):
    lab = cv2.LUT(cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB), lut)
    return cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)
