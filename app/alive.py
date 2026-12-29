"""Makes a still picture move from the inside: shapes sway, soft areas swirl, mist drifts past."""
import json, os
import cv2
import numpy as np
import pygame
from PIL import Image, ImageOps

from store import HOME, digest


def still_path(path):
    """Where the painted 'keep still' areas of a picture are saved."""
    return os.path.join(HOME, "still", digest(path)[:16] + ".png")


def arrows_path(path):
    return still_path(path)[:-4] + ".json"


def load_arrows(path):
    """[(x0, y0, x1, y1)] as fractions of the screen."""
    try:
        with open(arrows_path(path)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


class Alive:
    def __init__(self, path, size, fx=("Alive",)):
        self.fx = set(fx)
        self.w, self.h = w, h = size
        self.sw, self.sh = sw, sh = w // 6, h // 6  # movement is smooth, so work it out small
        self.x, self.y = np.meshgrid(np.linspace(0, w - 1, sw, dtype=np.float32),
                                     np.linspace(0, h - 1, sh, dtype=np.float32))
        self.free = np.ones((sh, sw), np.float32)
        if os.path.exists(still_path(path)):
            with Image.open(still_path(path)) as im:
                mask = np.asarray(ImageOps.fit(im.convert("L"), (sw, sh)), np.float32) / 255
            self.free = 1 - cv2.GaussianBlur(mask, (0, 0), 3)
        self.gx, self.gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
        # motion arrows: nearby pixels flow the way each arrow points; longer arrow = faster
        arrows = load_arrows(path)
        self.flow = None
        if arrows:
            total = np.zeros((sh, sw, 2), np.float32)
            weights = np.zeros((sh, sw), np.float32)
            strongest = np.zeros((sh, sw), np.float32)
            for x0, y0, x1, y1 in arrows:
                a = np.array([x0 * w, y0 * h], np.float32)
                v = np.array([x1 * w, y1 * h], np.float32) - a
                length = max(1.0, float(np.hypot(*v)))
                along = np.clip(((self.x - a[0]) * v[0] + (self.y - a[1]) * v[1]) / length ** 2, 0, 1)
                d2 = (self.x - a[0] - along * v[0]) ** 2 + (self.y - a[1] - along * v[1]) ** 2
                near = np.exp(-d2 / (2 * (h * 0.06) ** 2))
                total += near[..., None] * (v / length * min(length * 0.3, h * 0.08))
                weights += near
                strongest = np.maximum(strongest, near)
            self.flow = total * (strongest / np.maximum(weights, 1e-6) * self.free)[..., None]
        # seamless cloud pattern for the drifting mist
        rng = np.random.default_rng(1)
        cloud = sum(cv2.resize(np.tile(rng.random((n, n * 2)).astype(np.float32), (3, 3)), (sw * 3, sh * 3),
                               interpolation=cv2.INTER_CUBIC)[sh:sh * 2, sw:sw * 2] / n ** 0.5 for n in (3, 6, 12))
        self.cloud = np.clip((cloud - cloud.mean()) / cloud.std() * 0.5, 0, 1).astype(np.float32)
        self.cache = {}

    def prepare(self, surface):
        if surface not in self.cache:
            pic = np.frombuffer(pygame.image.tobytes(surface, "RGB"), np.uint8).reshape(self.h, self.w, 3)
            small = cv2.resize(pic, (self.sw, self.sh), interpolation=cv2.INTER_AREA)
            grey = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY).astype(np.float32)
            edges = np.abs(cv2.Laplacian(grey, cv2.CV_32F))
            shape = np.clip(cv2.GaussianBlur(edges, (0, 0), 6) / 25, 0, 1)  # 1 = detailed subject
            light = np.percentile(small.reshape(-1, 3), 85, axis=0)
            self.cache[surface] = pic, shape, light
        return self.cache[surface]

    def draw(self, surface, t):
        pic, shape, light = self.prepare(surface)
        x, y, h = self.x, self.y, self.h
        u = h / 100  # 1% of the screen height
        fx, high = self.fx, y / h
        soft = 1 - shape
        dx, dy = np.zeros_like(x), np.zeros_like(x)
        if "Alive" in fx:
            # a wave through shapes, and slow swirling in the soft areas
            dx += shape * 1.4 * u * np.sin(y / (9 * u) + t * 1.7 + x / (30 * u))
            dy += shape * 0.8 * u * np.sin(x / (11 * u) - t * 1.3)
            dx += soft * 2.2 * u * (np.sin(y / (13 * u) - t * 0.8) + np.sin((x + y) / (21 * u) + t * 0.5)) / 2
            dy += soft * 1.6 * u * np.cos(x / (17 * u) + t * 0.6)
        if "Wind" in fx:  # gusts that bend detail, most near the top
            gust = 0.6 + 0.4 * np.sin(t * 0.6)
            dx += shape * (1 - high) * 3 * u * gust * (np.sin(t * 2 + x / (25 * u)) + 0.4 * np.sin(t * 4.3 + y / (6 * u)))
        if "Breathe" in fx:  # the main subject slowly swells and settles
            weight = shape ** 2 + 1e-6
            cx, cy = (x * weight).sum() / weight.sum(), (y * weight).sum() / weight.sum()
            near = np.exp(-((x - cx) ** 2 + (y - cy) ** 2) / (2 * (h * 0.22) ** 2))
            swell = 0.035 * np.sin(t * 1.5) * near
            dx -= (x - cx) * swell
            dy -= (y - cy) * swell
        if "Flowing water" in fx:  # ripples across the bottom of the picture
            low = np.clip((high - 0.6) / 0.1, 0, 1)
            dx += low * 1.2 * u * np.sin(y / (1.8 * u) + t * 3)
            dy += low * 0.6 * u * np.sin(x / (6 * u) + t * 2)
        if "Drifting sky" in fx:  # soft areas up top slide from side to side
            sky = soft * np.clip((0.6 - high) / 0.2, 0, 1)
            dx += sky * 5 * u * np.sin(t * 0.45 + y / (30 * u))
        size = (self.w, self.h)
        mx = cv2.add(self.gx, cv2.resize((dx * self.free).astype(np.float32), size))
        my = cv2.add(self.gy, cv2.resize((dy * self.free).astype(np.float32), size))
        def warp(ax, ay):
            return cv2.remap(pic, *cv2.convertMaps(ax, ay, cv2.CV_16SC2), cv2.INTER_LINEAR,
                             borderMode=cv2.BORDER_REFLECT)

        if self.flow is None:
            out = warp(mx, my)
        else:  # two copies half a cycle apart, cross-faded, so the flow never visibly restarts
            fx, fy = cv2.resize(self.flow[..., 0], size), cv2.resize(self.flow[..., 1], size)
            p = (t / 3) % 1
            first, second = (warp(mx - fx * (q - 0.5), my - fy * (q - 0.5)) for q in (p, (p + 0.5) % 1))
            share = 1 - abs(2 * p - 1)
            out = cv2.addWeighted(first, share, second, 1 - share, 0)
        if "Alive" in fx:  # mist that keeps moving sideways, strongest low down and thin over the subject
            cloud = np.roll(self.cloud, int(t * self.sw / 45), axis=1)
            a = cloud * (1 - 0.7 * shape) * self.free * np.clip(y / h, 0.25, 1) * 0.3
            out = cv2.add(out, cv2.resize((a[..., None] * light).astype(np.uint8), size))
        if "Glow" in fx:  # bright parts pulse softly
            small = cv2.resize(out, (self.sw, self.sh), interpolation=cv2.INTER_AREA)
            bright = np.clip(small.astype(np.float32) - 170, 0, None)
            halo = cv2.GaussianBlur(bright, (0, 0), 4) * (1.4 * (1 + np.sin(t * 2)))
            out = cv2.add(out, cv2.resize(np.clip(halo, 0, 255).astype(np.uint8), size))
        return pygame.image.frombuffer(out, size, "RGB")
