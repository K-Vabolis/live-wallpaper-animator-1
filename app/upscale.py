"""Makes small pictures 4x bigger with the Real-ESRGAN AI model. Runs on this PC, nothing is uploaded."""
import os
import numpy as np
from PIL import Image, ImageOps

from store import LIBRARY, digest

MODEL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "upscale_x4.onnx")


def needs_it(path, screen):
    """True for a still picture that would have to be stretched noticeably to fill the screen."""
    with Image.open(path) as im:
        if getattr(im, "is_animated", False):
            return False
        w, h = ImageOps.exif_transpose(im).size
    return max(screen[0] / w, screen[1] / h) > 1.2


def enhance(path, tile=128, edge=16):
    """Return the path of the enhanced copy, making it first if needed."""
    name = os.path.splitext(os.path.basename(path))[0] + "_enhanced4.png"
    target = os.path.join(LIBRARY, digest(path)[:10], name)
    if os.path.exists(target):
        return target
    import cv2
    with open(MODEL, "rb") as f:
        net = cv2.dnn.readNetFromONNX(np.frombuffer(f.read(), np.uint8))
    with Image.open(path) as im:
        src = np.asarray(ImageOps.exif_transpose(im).convert("RGB"), np.float32) / 255
    h, w = src.shape[:2]
    out = np.zeros((h * 4, w * 4, 3), np.uint8)
    for y in range(0, h, tile):  # in pieces, to keep memory use low
        for x in range(0, w, tile):
            top, left = max(0, y - edge), max(0, x - edge)
            piece = src[top:y + tile + edge, left:x + tile + edge]
            side = tile + 2 * edge  # the model takes one size only, so fill out the pieces at the borders
            piece = np.pad(piece, ((0, side - piece.shape[0]), (0, side - piece.shape[1]), (0, 0)), "edge")
            net.setInput(piece.transpose(2, 0, 1)[None].copy())
            big = (net.forward()[0].transpose(1, 2, 0).clip(0, 1) * 255).round().astype(np.uint8)
            ch, cw = min(tile, h - y) * 4, min(tile, w - x) * 4
            oy, ox = (y - top) * 4, (x - left) * 4
            out[y * 4:y * 4 + ch, x * 4:x * 4 + cw] = big[oy:oy + ch, ox:ox + cw]
    os.makedirs(os.path.dirname(target), exist_ok=True)
    Image.fromarray(out).save(target + ".part", "PNG")
    os.replace(target + ".part", target)
    return target
