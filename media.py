"""Opens pictures and videos, and resizes them as sharply as possible."""
import os
import pygame
from PIL import Image, ImageFilter, ImageOps

VIDEO_EXT = (".mp4", ".mkv", ".webm", ".mov", ".avi", ".wmv", ".m4v")


def is_video(path):
    return path.lower().endswith(VIDEO_EXT)


def fit(pic, size):
    """Fill the size, cropping the edges. Lightly sharpen pictures that had to be enlarged."""
    enlarged = max(size[0] / pic.width, size[1] / pic.height) > 1.05
    out = ImageOps.fit(pic, size, Image.LANCZOS)
    return out.filter(ImageFilter.UnsharpMask(radius=1.5, percent=60, threshold=2)) if enlarged else out


def surface(pic):
    return pygame.image.frombuffer(pic.tobytes(), pic.size, "RGB").copy()


class Video:
    """Decodes one frame at a time, so long videos don't fill the memory. No sound."""

    def __init__(self, path, size, lut=None, trim=0):
        self.trim = trim
        import cv2
        self.lut = lut
        from colours import recolour
        self.recolour = recolour
        self.cv2, self.path, self.size = cv2, path, size
        self.cap = cv2.VideoCapture(path)
        fps = self.cap.get(cv2.CAP_PROP_FPS)
        self.step = 1 / fps if 1 <= fps <= 240 else 1 / 30
        self.wait = 0.0
        ok, frame = self.cap.read()
        if not ok:
            raise OSError("This video could not be read.")
        self.image = self.convert(frame)

    def convert(self, frame):
        cv2 = self.cv2
        w, h = self.size
        frame = frame[:round(frame.shape[0] * (1 - self.trim))]  # drop the bottom strip
        fh, fw = frame.shape[:2]
        k = max(w / fw, h / fh)
        cw, ch = min(fw, round(w / k)), min(fh, round(h / k))
        left, top = (fw - cw) // 2, (fh - ch) // 2
        frame = frame[top:top + ch, left:left + cw]
        if (cw, ch) != (w, h):
            frame = cv2.resize(frame, (w, h), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
        frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        if self.lut is not None:
            frame = self.recolour(frame, self.lut)
        return pygame.image.frombuffer(frame.tobytes(), self.size, "RGB").copy()

    def next(self, dt):
        self.wait += dt
        due = int(self.wait / self.step)
        if due:
            self.wait -= due * self.step
            for _ in range(due - 1):  # skip frames we are too late to show
                self.cap.grab()
            ok, frame = self.cap.read()
            if not ok:  # end reached: start again
                self.cap.release()
                self.cap = self.cv2.VideoCapture(self.path)
                ok, frame = self.cap.read()
            if ok:
                self.image = self.convert(frame)
        return self.image
